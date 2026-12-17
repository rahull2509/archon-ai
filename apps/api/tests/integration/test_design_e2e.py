"""End-to-end HTTP integration tests for Design Models, CAD Commands, Revisions & RLS."""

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
    pub_jwk.update({"kid": "design-kid-1", "use": "sig", "alg": "RS256"})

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
            headers={"kid": "design-kid-1"},
        )
        return {"Authorization": f"Bearer {token}"}

    return provider, sign_user


async def test_design_model_cad_commands_undo_redo_conflict_and_rls(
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

    run_tag = uuid.uuid4().hex[:8]
    owner_a = sign_user(f"sub-a-{run_tag}", f"a-{run_tag}@studio.test", "Architect A")
    owner_b = sign_user(f"sub-b-{run_tag}", f"b-{run_tag}@studio.test", "Architect B")

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Create Org A + Project A
            org_a_resp = await client.post(
                "/v1/orgs",
                json={"name": "Studio A", "slug": f"design-a-{run_tag}"},
                headers=owner_a,
            )
            assert org_a_resp.status_code == 201, org_a_resp.text
            org_a = org_a_resp.json()["id"]

            proj_a_resp = await client.post(
                f"/v1/orgs/{org_a}/projects",
                json={"name": "Villa Alpha"},
                headers=owner_a,
            )
            assert proj_a_resp.status_code == 201, proj_a_resp.text
            proj_a = proj_a_resp.json()["id"]

            # 2. Create Org B for cross-tenant checks
            org_b_resp = await client.post(
                "/v1/orgs",
                json={"name": "Studio B", "slug": f"design-b-{run_tag}"},
                headers=owner_b,
            )
            assert org_b_resp.status_code == 201, org_b_resp.text
            org_b = org_b_resp.json()["id"]

            # 3. Create Design Model (rev 0)
            created_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models",
                json={"name": "Ground Plan", "plot_width_mm": 15000, "plot_depth_mm": 15000},
                headers=owner_a,
            )
            assert created_resp.status_code == 201, created_resp.text
            created: dict[str, Any] = created_resp.json()
            model_id = created["summary"]["id"]
            level_id = next(iter(created["document"]["levels"]))
            rev0_hash = created["summary"]["content_hash"]
            assert created["can_undo"] is False

            # 4. Draw 4x4m rectangle room walls (rev 1)
            cmd1_id = f"cmd-{uuid.uuid4().hex}"
            r1_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/commands",
                json={
                    "command_id": cmd1_id,
                    "type": "create_wall_rectangle",
                    "base_revision": 0,
                    "payload": {
                        "level_id": level_id,
                        "start": {"x": 2000, "y": 2000},
                        "end": {"x": 6000, "y": 6000},
                        "kind": "exterior",
                        "thickness_mm": 200,
                    },
                },
                headers=owner_a,
            )
            assert r1_resp.status_code == 200, r1_resp.text
            r1 = r1_resp.json()
            assert r1["revision"] == 1
            assert len(r1["document"]["walls"]) == 4
            assert r1["can_undo"] is True

            # 5. Idempotency: re-submitting same command_id returns rev 1 without duplicating
            r1_dup = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/commands",
                json={
                    "command_id": cmd1_id,
                    "type": "create_wall_rectangle",
                    "base_revision": 0,
                    "payload": {
                        "level_id": level_id,
                        "start": {"x": 2000, "y": 2000},
                        "end": {"x": 6000, "y": 6000},
                    },
                },
                headers=owner_a,
            )
            assert r1_dup.status_code == 200
            assert r1_dup.json()["revision"] == 1

            # 6. Optimistic concurrency conflict (stale base_revision=0 with new command_id) -> 409
            conflict_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/commands",
                json={
                    "command_id": f"cmd-{uuid.uuid4().hex}",
                    "type": "create_room",
                    "base_revision": 0,
                    "payload": {
                        "level_id": level_id,
                        "name": "Living",
                        "function": "living",
                        "boundary_mode": "walls",
                        "anchor": {"x": 4000, "y": 4000},
                    },
                },
                headers=owner_a,
            )
            assert conflict_resp.status_code == 409

            # 7. Create room inside the rectangle (rev 2) -> derived net area ~ 3.8 * 3.8 = 14.44 m^2
            r2_resp = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/commands",
                json={
                    "command_id": f"cmd-{uuid.uuid4().hex}",
                    "type": "create_room",
                    "base_revision": 1,
                    "payload": {
                        "level_id": level_id,
                        "name": "Living",
                        "function": "living",
                        "boundary_mode": "walls",
                        "anchor": {"x": 4000, "y": 4000},
                    },
                },
                headers=owner_a,
            )
            assert r2_resp.status_code == 200, r2_resp.text
            r2 = r2_resp.json()
            assert r2["revision"] == 2
            room_id = next(iter(r2["document"]["rooms"]))
            assert abs(r2["derived"]["rooms"][room_id]["area_m2"] - 14.44) < 0.05

            # 8. Undo rev 2 -> rev 3, then Undo rev 1 -> rev 4 restoring exact rev0_hash
            u1 = (
                await client.post(
                    f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/undo",
                    headers=owner_a,
                )
            ).json()
            assert u1["revision"] == 3
            assert u1["content_hash"] == r1["content_hash"]
            assert u1["can_redo"] is True

            u2 = (
                await client.post(
                    f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/undo",
                    headers=owner_a,
                )
            ).json()
            assert u2["revision"] == 4
            assert u2["content_hash"] == rev0_hash

            # 9. Redo restores rev 1 content_hash
            redo = (
                await client.post(
                    f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/redo",
                    headers=owner_a,
                )
            ).json()
            assert redo["revision"] == 5
            assert redo["content_hash"] == r1["content_hash"]

            # 10. Save Named Version & list revisions
            nv = await client.post(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/named-versions",
                json={"label": "Schematic v1"},
                headers=owner_a,
            )
            assert nv.status_code == 201
            revs = (
                await client.get(
                    f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}/revisions",
                    headers=owner_a,
                )
            ).json()
            assert len(revs) == 6

            # 11. Cross-tenant isolation: Org B cannot access Org A's design model
            cross_a = await client.get(
                f"/v1/orgs/{org_a}/projects/{proj_a}/models/{model_id}",
                headers=owner_b,
            )
            assert cross_a.status_code == 403
            cross_b = await client.get(
                f"/v1/orgs/{org_b}/projects/{proj_a}/models/{model_id}",
                headers=owner_b,
            )
            assert cross_b.status_code == 404
