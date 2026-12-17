"""End-to-end HTTP integration tests for Phase 7 Construction Engine and tenant isolation."""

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

pytestmark = pytest.mark.integration

_ISSUER = "https://clerk.archon.test"
_AZP = "https://app.archon.test"


class _FakeRedis:
    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        return None


def _make_auth_harness() -> tuple[ClerkAuthProvider, Any]:
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_jwk: dict[str, Any] = json.loads(RSAAlgorithm.to_jwk(priv.public_key()))
    pub_jwk.update({"kid": "con-kid-1", "use": "sig", "alg": "RS256"})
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
            headers={"kid": "con-kid-1"},
        )
        return {"Authorization": f"Bearer {token}"}

    return provider, sign_user


async def test_construction_boq_pricebooks_ve_schedule_and_rls(
    app_engine: AsyncEngine,
    app_db_url: str,
) -> None:
    provider, sign_user = _make_auth_harness()
    settings = Settings(
        _env_file=None,
        environment=Environment.TEST,
        database_url=SecretStr(app_db_url),
        redis_url=SecretStr("redis://127.0.0.1:6379/0"),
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
        hdr_a = sign_user(f"con_a_{uuid.uuid4().hex[:8]}", "con-a@archon.test", "Estimator A")
        hdr_b = sign_user(f"con_b_{uuid.uuid4().hex[:8]}", "con-b@archon.test", "Estimator B")

        org_a = (
            await client.post(
                "/v1/orgs", json={"name": "BuildCo A", "slug": f"ba-{uuid.uuid4().hex[:6]}"}, headers=hdr_a
            )
        ).json()["id"]
        org_b = (
            await client.post(
                "/v1/orgs", json={"name": "BuildCo B", "slug": f"bb-{uuid.uuid4().hex[:6]}"}, headers=hdr_b
            )
        ).json()["id"]

        project_id = (
            await client.post(
                f"/v1/orgs/{org_a}/projects",
                json={"name": "Phase 7 Villa"},
                headers=hdr_a,
            )
        ).json()["id"]
        model_resp = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models",
            json={"name": "Option 1", "plot_width_mm": 16000, "plot_depth_mm": 14000},
            headers=hdr_a,
        )
        assert model_resp.status_code == 201
        model_id = model_resp.json()["id"]

        # Create a 10m x 8m building via AI generate + approve so BOQ has walls, rooms, openings
        run_resp = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/ai/runs",
            json={
                "prompt": "Design a 2 bedroom house with living room, kitchen, and bathroom",
                "num_candidates": 1,
            },
            headers=hdr_a,
        )
        assert run_resp.status_code == 201
        prop_id = run_resp.json()["proposals"][0]["id"]
        acc_resp = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/ai/proposals/{prop_id}/accept",
            headers=hdr_a,
        )
        assert acc_resp.status_code == 200

        # 1. Material database query
        mats = await client.get(f"/v1/orgs/{org_a}/construction/materials?category=concrete", headers=hdr_a)
        assert mats.status_code == 200
        assert len(mats.json()) >= 3

        # 2. Create custom regional price book & verify tenant isolation
        pb_create = await client.post(
            f"/v1/orgs/{org_a}/construction/price-books",
            json={
                "code": "TX-AUS",
                "name": "Austin Metro 2026",
                "region_code": "US-TX",
                "base_region_code": "US-NAT",
                "currency": "USD",
                "material_multiplier": 0.92,
                "labor_multiplier": 0.88,
            },
            headers=hdr_a,
        )
        assert pb_create.status_code == 201
        pb_id = pb_create.json()["id"]

        # Org B must NOT see Org A's custom price book
        books_b = (await client.get(f"/v1/orgs/{org_b}/construction/price-books", headers=hdr_b)).json()
        assert all(b["id"] != pb_id for b in books_b)

        # 3. Generate BOQ & cost estimate using custom price book
        est_resp = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/construction/estimate",
            json={"price_book_id": pb_id, "overhead_pct": 10.0, "contingency_pct": 8.0},
            headers=hdr_a,
        )
        assert est_resp.status_code == 201
        est_body = est_resp.json()
        assert est_body["price_book_code"] == "TX-AUS"
        assert est_body["estimated_mid"] > 0
        assert len(est_body["report"]["lines"]) >= 8

        # 4. Download RFC-4180 CSV BOQ export
        csv_resp = await client.get(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/construction/estimates/{est_body['id']}/export.csv",
            headers=hdr_a,
        )
        assert csv_resp.status_code == 200
        assert "text/csv" in csv_resp.headers["content-type"]
        assert "Estimated Mid Total" in csv_resp.text

        # 5. Budget optimization (value engineering)
        ve_resp = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/construction/budget-optimize",
            json={"target_budget": est_body["estimated_mid"] * 0.85, "price_book_id": pb_id},
            headers=hdr_a,
        )
        assert ve_resp.status_code == 200
        assert ve_resp.json()["advisory_only"] is True
        assert ve_resp.json()["total_identified_savings"] > 0

        # 6. CPM Construction Schedule generation & persistence
        sch_resp = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/construction/schedule",
            json={"start_date": "2026-03-02", "region_code": "US-NAT"},
            headers=hdr_a,
        )
        assert sch_resp.status_code == 201
        assert sch_resp.json()["total_working_days"] >= 20
        assert len(sch_resp.json()["schedule"]["critical_path_task_ids"]) >= 4

        # Cross-tenant access to Org A's estimates must be blocked (403)
        cross = await client.get(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/construction/estimates",
            headers=hdr_b,
        )
        assert cross.status_code == 403

        # Cleanup custom price book
        del_pb = await client.delete(f"/v1/orgs/{org_a}/construction/price-books/{pb_id}", headers=hdr_a)
        assert del_pb.status_code == 204
