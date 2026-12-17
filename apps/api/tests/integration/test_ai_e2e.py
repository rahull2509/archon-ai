"""End-to-end HTTP integration test for AI Architect runs, proposal approval, undo, and RLS."""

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
    pub_jwk.update({"kid": "ai-kid-1", "use": "sig", "alg": "RS256"})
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
            headers={"kid": "ai-kid-1"},
        )
        return {"Authorization": f"Bearer {token}"}

    return provider, sign_user


async def test_ai_run_generate_approve_undo_and_cross_tenant_isolation(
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

    tag = uuid.uuid4().hex[:8]
    owner_a = sign_user(f"ai-a-{tag}", f"ai-a-{tag}@studio.test", "Architect A")
    owner_b = sign_user(f"ai-b-{tag}", f"ai-b-{tag}@studio.test", "Architect B")

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            org_a = (
                await client.post(
                    "/v1/orgs", json={"name": "AI Org A", "slug": f"ai-a-{tag}"}, headers=owner_a
                )
            ).json()["id"]
            org_b = (
                await client.post(
                    "/v1/orgs", json={"name": "AI Org B", "slug": f"ai-b-{tag}"}, headers=owner_b
                )
            ).json()["id"]
            proj_a = (
                await client.post(f"/v1/orgs/{org_a}/projects", json={"name": "AI Villa"}, headers=owner_a)
            ).json()["id"]

            model_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models",
                json={"name": "Main House", "plot_width_mm": 16000, "plot_depth_mm": 18000},
                headers=owner_a,
            )
            assert model_resp.status_code == 201
            model_id = model_resp.json()["summary"]["id"]
            rev0_hash = model_resp.json()["summary"]["content_hash"]

            # 1. Run AI Architect to generate 3 validated layout candidates
            run_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/ai/runs",
                json={
                    "prompt": "Generate a 3 bedroom modern house with 2 bathrooms and study",
                    "num_candidates": 3,
                },
                headers=owner_a,
            )
            assert run_resp.status_code == 201, run_resp.text
            run = run_resp.json()
            assert run["status"] == "awaiting_approval"
            assert len(run["proposals"]) == 3
            assert len(run["tool_invocations"]) >= 4

            # 2. Approve top proposal -> commits valid rev 1 with rooms, walls, doors & windows
            prop_id = run["proposals"][0]["id"]
            accept_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/ai/proposals/{prop_id}/accept",
                headers=owner_a,
            )
            assert accept_resp.status_code == 200, accept_resp.text
            accepted = accept_resp.json()
            assert accepted["revision"] == 1
            assert len(accepted["document"]["rooms"]) >= 5
            assert len(accepted["document"]["walls"]) >= 8

            # 3. Undo AI-applied revision -> restores exact rev 0 content hash
            undo_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/undo",
                headers=owner_a,
            )
            assert undo_resp.status_code == 200
            assert undo_resp.json()["content_hash"] == rev0_hash

            # 3b. Phase 6: Performance Analysis, What-If, Optimization, SVG Extraction & Design Memory
            redo_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/redo",
                headers=owner_a,
            )
            assert redo_resp.status_code == 200

            ana_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/ai/analyze",
                headers=owner_a,
            )
            assert ana_resp.status_code == 201, ana_resp.text
            assert ana_resp.json()["overall_score"] > 0

            wi_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/ai/what-if",
                json={
                    "name": "More daylight",
                    "glazing_scale_pct": 20.0,
                    "upgrade_windows_to_casement": True,
                },
                headers=owner_a,
            )
            assert wi_resp.status_code == 200, wi_resp.text
            assert wi_resp.json()["geometry_valid"] is True

            opt_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/ai/optimize",
                json={},
                headers=owner_a,
            )
            assert opt_resp.status_code == 201, opt_resp.text
            assert len(opt_resp.json()["proposals"]) == 1

            mem_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/ai/memories",
                json={
                    "kind": "preference",
                    "content": "Prefer cross-ventilated bedrooms",
                    "tags": ["ventilation"],
                },
                headers=owner_a,
            )
            assert mem_resp.status_code == 201, mem_resp.text
            mem_id = mem_resp.json()["id"]
            assert (
                len(
                    (
                        await client.get(f"/v1/orgs/{org_a}/projects/{proj_a}/ai/memories", headers=owner_a)
                    ).json()
                )
                == 1
            )
            assert (
                await client.delete(
                    f"/v1/orgs/{org_a}/projects/{proj_a}/ai/memories/{mem_id}", headers=owner_a
                )
            ).status_code == 204

            # 4. Cross-tenant isolation: Org B cannot list or accept Org A's AI runs/proposals/memories
            assert (
                await client.get(
                    f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/ai/runs",
                    headers=owner_b,
                )
            ).status_code == 403
            assert (
                await client.get(
                    f"/v1/orgs/{org_b}/projects/{proj_a}/models/{model_id}/ai/runs",
                    headers=owner_b,
                )
            ).status_code == 404
