"""End-to-end HTTP integration tests for Phase 9 Commercial SaaS & tenant isolation."""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncEngine

from archon_api.app import create_app
from archon_api.core.auth import ClerkAuthProvider
from archon_api.core.config import Environment, Settings
from archon_api.modules.billing.security import sign_stripe_payload

pytestmark = pytest.mark.integration

_ISSUER = "https://clerk.archon.test"
_AZP = "https://app.archon.test"
_WEBHOOK_SECRET = "whsec_integration_test_signing_secret_0001"


class _FakeRedis:
    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        return None


def _make_auth_harness() -> tuple[ClerkAuthProvider, Any]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk: dict[str, Any] = json.loads(RSAAlgorithm.to_jwk(priv.public_key()))
    pub_jwk.update({"kid": "saas-kid-1", "use": "sig", "alg": "RS256"})
    jwks_client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={"keys": [pub_jwk]}))
    )
    provider = ClerkAuthProvider(
        issuer=_ISSUER,
        jwks_url=f"{_ISSUER}/.well-known/jwks.json",
        authorized_parties=[_AZP],
        http_client=jwks_client,
    )

    def sign_user(subject: str, email: str, name: str) -> dict[str, str]:
        now = int(time.time())
        token = jwt.encode(
            {
                "sub": subject,
                "iss": _ISSUER,
                "exp": now + 600,
                "iat": now,
                "azp": _AZP,
                "email": email,
                "name": name,
            },
            priv,
            algorithm="RS256",
            headers={"kid": "saas-kid-1"},
        )
        return {"Authorization": f"Bearer {token}"}

    return provider, sign_user


async def test_phase9_billing_usage_webhooks_notifications_admin_enterprise_and_rls(
    app_engine: AsyncEngine,
    app_db_url: str,
) -> None:
    provider, sign_user = _make_auth_harness()
    settings = Settings(
        _env_file=None,
        environment=Environment.TEST,
        database_url=SecretStr(app_db_url),
        redis_url=SecretStr("redis://127.0.0.1:6379/0"),
        stripe_webhook_secret=SecretStr(_WEBHOOK_SECRET),
    )
    app = create_app(
        settings=settings,
        db_engine=app_engine,
        redis_client=_FakeRedis(),  # type: ignore[arg-type]
        auth_provider=provider,
    )

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        hdr_a = sign_user(f"saas_a_{uuid.uuid4().hex[:8]}", "saas-a@archon.test", "Owner A")
        hdr_b = sign_user(f"saas_b_{uuid.uuid4().hex[:8]}", "saas-b@archon.test", "Owner B")

        org_a = (
            await client.post(
                "/v1/orgs", json={"name": "Firm A", "slug": f"fa-{uuid.uuid4().hex[:6]}"}, headers=hdr_a
            )
        ).json()["id"]
        await client.post(
            "/v1/orgs", json={"name": "Firm B", "slug": f"fb-{uuid.uuid4().hex[:6]}"}, headers=hdr_b
        )

        # 1. Plan catalog
        plans = await client.get("/v1/billing/plans")
        assert plans.status_code == 200
        assert {p["code"] for p in plans.json()} >= {"free", "pro", "studio", "enterprise"}

        # 2. Default subscription -> upgrade to Pro -> invoice + notification created
        sub0 = await client.get(f"/v1/orgs/{org_a}/billing/subscription", headers=hdr_a)
        assert sub0.status_code == 200
        assert sub0.json()["plan_code"] == "free"

        sub1 = await client.post(
            f"/v1/orgs/{org_a}/billing/subscription",
            json={"plan_code": "pro", "billing_interval": "monthly"},
            headers=hdr_a,
        )
        assert sub1.status_code == 200
        assert sub1.json()["plan_code"] == "pro"

        invs = await client.get(f"/v1/orgs/{org_a}/billing/invoices", headers=hdr_a)
        assert invs.status_code == 200
        assert len(invs.json()) >= 1
        assert invs.json()[0]["amount_paid_cents"] == 4900

        # 3. Usage metering
        usage = await client.post(
            f"/v1/orgs/{org_a}/billing/usage",
            json={"metric": "ai_run", "quantity": 5},
            headers=hdr_a,
        )
        assert usage.status_code == 200
        ai_meter = next(m for m in usage.json()["meters"] if m["metric"] == "ai_runs")
        assert ai_meter["used"] == 5

        # 4. Stripe webhook signature verification + idempotent deduplication
        bad_wh = await client.post(
            "/v1/webhooks/stripe",
            content=b'{"id":"evt_bad","type":"invoice.paid"}',
            headers={"Stripe-Signature": "t=1,v1=invalid", "Content-Type": "application/json"},
        )
        assert bad_wh.status_code == 400

        wh_payload = json.dumps(
            {
                "id": f"evt_{uuid.uuid4().hex[:8]}",
                "type": "customer.subscription.updated",
                "data": {
                    "object": {
                        "id": "sub_stripe_123",
                        "status": "active",
                        "metadata": {"org_id": org_a, "plan_code": "studio"},
                    }
                },
            }
        ).encode("utf-8")
        sig = sign_stripe_payload(wh_payload, _WEBHOOK_SECRET)
        ok_wh = await client.post(
            "/v1/webhooks/stripe",
            content=wh_payload,
            headers={"Stripe-Signature": sig, "Content-Type": "application/json"},
        )
        assert ok_wh.status_code == 200
        assert ok_wh.json()["duplicate"] is False

        dup_wh = await client.post(
            "/v1/webhooks/stripe",
            content=wh_payload,
            headers={"Stripe-Signature": sig, "Content-Type": "application/json"},
        )
        assert dup_wh.status_code == 200
        assert dup_wh.json()["duplicate"] is True

        sub2 = await client.get(f"/v1/orgs/{org_a}/billing/subscription", headers=hdr_a)
        assert sub2.json()["plan_code"] == "studio"

        # 5. Notifications read & read-all
        notifs = await client.get(f"/v1/orgs/{org_a}/notifications", headers=hdr_a)
        assert notifs.status_code == 200
        assert len(notifs.json()) >= 1
        mark = await client.post(f"/v1/orgs/{org_a}/notifications/read-all", headers=hdr_a)
        assert mark.status_code == 200

        # 6. Admin Overview, Enterprise SSO/Residency & Audit CSV Export
        admin = await client.get(f"/v1/orgs/{org_a}/admin/overview", headers=hdr_a)
        assert admin.status_code == 200
        assert admin.json()["plan_code"] == "studio"
        assert admin.json()["active_members"] >= 1

        ent = await client.patch(
            f"/v1/orgs/{org_a}/enterprise",
            json={
                "sso_enabled": True,
                "sso_provider": "saml",
                "sso_domain": "firma.example.com",
                "data_residency_region": "eu-central",
                "enforce_mfa": True,
            },
            headers=hdr_a,
        )
        assert ent.status_code == 200
        assert ent.json()["data_residency_region"] == "eu-central"
        assert ent.json()["enforce_mfa"] is True

        audit_csv = await client.get(f"/v1/orgs/{org_a}/audit/export.csv", headers=hdr_a)
        assert audit_csv.status_code == 200
        assert "billing.subscription.updated" in audit_csv.text

        # Cross-tenant isolation check (Org B -> Org A admin/enterprise -> 403)
        cross = await client.get(f"/v1/orgs/{org_a}/admin/overview", headers=hdr_b)
        assert cross.status_code == 403
