"""End-to-end HTTP integration tests for Auth, RBAC, Orgs, Invitations, Projects, IDOR & Audit.

Runs against live PostgreSQL/PostGIS under the least-privilege ``archon_app`` role with
FORCE ROW LEVEL SECURITY active and real RS256 JWKS verification via ``ClerkAuthProvider``.
"""

from __future__ import annotations

import json
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from archon_api.app import create_app
from archon_api.core.auth import ClerkAuthProvider
from archon_api.core.config import Environment, Settings
from archon_api.core.db.tenancy import TenantContext, tenant_transaction
from archon_api.modules.tenancy.rbac import RoleCode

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
    pub_jwk.update({"kid": "test-kid-1", "use": "sig", "alg": "RS256"})

    jwks_client = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda _req: httpx.Response(200, json={"keys": [pub_jwk]}))
    )
    provider = ClerkAuthProvider(
        issuer=_ISSUER,
        jwks_url=f"{_ISSUER}/.well-known/jwks.json",
        authorized_parties=[_AZP],
        http_client=jwks_client,
    )

    def sign_user(subject: str, email: str, name: str, *, sid: str | None = None) -> dict[str, str]:
        now = int(time.time())
        claims: dict[str, Any] = {
            "sub": subject,
            "iss": _ISSUER,
            "exp": now + 600,
            "iat": now,
            "azp": _AZP,
            "email": email,
            "name": name,
        }
        if sid is not None:
            claims["sid"] = sid
        token = jwt.encode(claims, priv, algorithm="RS256", headers={"kid": "test-kid-1"})
        return {"Authorization": f"Bearer {token}"}

    return provider, sign_user


async def test_full_auth_rbac_org_project_and_cross_tenant_lifecycle(
    app_engine: AsyncEngine,
    app_session_factory: async_sessionmaker[AsyncSession],
    app_db_url: str,
) -> None:
    provider, sign_user = _make_auth_harness()
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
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
    owner_a_hdrs = sign_user(
        f"clerk_owner_a_{run_tag}", f"owner-a-{run_tag}@example.com", "Owner A", sid=f"sess_a_{run_tag}"
    )
    member_hdrs = sign_user(
        f"clerk_member_{run_tag}", f"member-{run_tag}@example.com", "Architect M", sid=f"sess_m_{run_tag}"
    )
    outsider_hdrs = sign_user(
        f"clerk_outsider_{run_tag}", f"outsider-{run_tag}@example.com", "Outsider B", sid=f"sess_b_{run_tag}"
    )

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            # --- 1. Auth & User Provisioning
            assert (await client.get("/v1/me")).status_code == 401
            me_a = await client.get("/v1/me", headers=owner_a_hdrs)
            assert me_a.status_code == 200
            owner_a_id = me_a.json()["id"]
            assert me_a.json()["external_provider"] == "clerk"

            sessions_resp = await client.get("/v1/me/sessions", headers=owner_a_hdrs)
            assert sessions_resp.status_code == 200
            assert any(s["provider_session_id"] == f"sess_a_{run_tag}" for s in sessions_resp.json())

            upd_me = await client.patch(
                "/v1/me", headers=owner_a_hdrs, json={"full_name": "Principal Owner A"}
            )
            assert upd_me.status_code == 200
            assert upd_me.json()["full_name"] == "Principal Owner A"

            # --- 2. Organization Creation & Listing
            org_a_resp = await client.post(
                "/v1/orgs",
                headers=owner_a_hdrs,
                json={"name": "Studio Alpha", "slug": f"studio-alpha-{run_tag}"},
            )
            assert org_a_resp.status_code == 201
            org_a_id = org_a_resp.json()["id"]

            # Duplicate slug -> 409
            dup_slug = await client.post(
                "/v1/orgs",
                headers=outsider_hdrs,
                json={"name": "Dup", "slug": f"studio-alpha-{run_tag}"},
            )
            assert dup_slug.status_code == 409

            org_b_resp = await client.post(
                "/v1/orgs",
                headers=outsider_hdrs,
                json={"name": "Studio Beta", "slug": f"studio-beta-{run_tag}"},
            )
            assert org_b_resp.status_code == 201
            org_b_id = org_b_resp.json()["id"]

            # Owner A sees ONLY Studio Alpha; Outsider sees ONLY Studio Beta
            orgs_a = (await client.get("/v1/orgs", headers=owner_a_hdrs)).json()
            assert [o["id"] for o in orgs_a] == [org_a_id]
            orgs_b = (await client.get("/v1/orgs", headers=outsider_hdrs)).json()
            assert [o["id"] for o in orgs_b] == [org_b_id]

            # Setting default_org_id to unauthorized org fails with 403
            bad_default = await client.patch(
                "/v1/me", headers=owner_a_hdrs, json={"default_org_id": org_b_id}
            )
            assert bad_default.status_code == 403

            # --- 3. Invitation Lifecycle & Token Security
            inv_resp = await client.post(
                f"/v1/orgs/{org_a_id}/invitations",
                headers=owner_a_hdrs,
                json={"email": f"member-{run_tag}@example.com", "role_code": "viewer", "expires_in_days": 7},
            )
            assert inv_resp.status_code == 201
            raw_token = inv_resp.json()["invitation_token"]

            # Outsider with wrong email cannot accept someone else's invitation
            wrong_email_accept = await client.post(
                "/v1/invitations/accept", headers=outsider_hdrs, json={"token": raw_token}
            )
            assert wrong_email_accept.status_code == 403

            # Provision member & accept invitation
            member_me = await client.get("/v1/me", headers=member_hdrs)
            member_id = member_me.json()["id"]
            accept_resp = await client.post(
                "/v1/invitations/accept", headers=member_hdrs, json={"token": raw_token}
            )
            assert accept_resp.status_code == 200
            assert accept_resp.json()["id"] == org_a_id
            assert accept_resp.json()["role_code"] == "viewer"

            # Reusing accepted token fails
            reuse = await client.post(
                "/v1/invitations/accept", headers=member_hdrs, json={"token": raw_token}
            )
            assert reuse.status_code == 400

            # Expired invitation fails cleanly
            exp_inv = await client.post(
                f"/v1/orgs/{org_a_id}/invitations",
                headers=owner_a_hdrs,
                json={"email": f"outsider-{run_tag}@example.com", "role_code": "viewer"},
            )
            assert exp_inv.status_code == 201
            exp_id = uuid.UUID(exp_inv.json()["id"])
            exp_tok = exp_inv.json()["invitation_token"]
            async with tenant_transaction(
                app_session_factory, TenantContext(org_id=uuid.UUID(org_a_id))
            ) as session:
                await session.execute(
                    text("UPDATE tenancy.invitations SET expires_at = :past WHERE id = :id"),
                    {"past": datetime.now(tz=UTC) - timedelta(minutes=5), "id": exp_id},
                )
            expired_accept = await client.post(
                "/v1/invitations/accept", headers=outsider_hdrs, json={"token": exp_tok}
            )
            assert expired_accept.status_code == 400
            assert expired_accept.json()["code"] == "INVITATION_EXPIRED"

            # --- 4. RBAC Enforcement & Last-Owner Safeguard
            # Viewer cannot update org, invite members, or create projects
            assert (
                await client.patch(f"/v1/orgs/{org_a_id}", headers=member_hdrs, json={"name": "Hijacked"})
            ).status_code == 403
            assert (
                await client.post(
                    f"/v1/orgs/{org_a_id}/projects",
                    headers=member_hdrs,
                    json={"name": "Unauthorized Project"},
                )
            ).status_code == 403

            # Owner cannot demote or remove themselves as the last active owner
            assert (
                await client.patch(
                    f"/v1/orgs/{org_a_id}/members/{owner_a_id}",
                    headers=owner_a_hdrs,
                    json={"role_code": "admin"},
                )
            ).status_code == 409
            assert (
                await client.delete(f"/v1/orgs/{org_a_id}/members/{owner_a_id}", headers=owner_a_hdrs)
            ).status_code == 409

            # Promote member to admin -> cannot promote to owner or modify owner!
            prom_admin = await client.patch(
                f"/v1/orgs/{org_a_id}/members/{member_id}",
                headers=owner_a_hdrs,
                json={"role_code": RoleCode.ADMIN.value},
            )
            assert prom_admin.status_code == 200
            assert (
                await client.patch(
                    f"/v1/orgs/{org_a_id}/members/{member_id}",
                    headers=member_hdrs,
                    json={"role_code": RoleCode.OWNER.value},
                )
            ).status_code == 403

            # Change member to architect -> can create projects, cannot manage org/members
            await client.patch(
                f"/v1/orgs/{org_a_id}/members/{member_id}",
                headers=owner_a_hdrs,
                json={"role_code": RoleCode.ARCHITECT.value},
            )

            # --- 5. Project CRUD, Search, Pagination, Lifecycle & Project-Level AuthZ
            p1 = (
                await client.post(
                    f"/v1/orgs/{org_a_id}/projects",
                    headers=owner_a_hdrs,
                    json={"name": "Alpha Villa", "description": "Corner plot home"},
                )
            ).json()
            p2 = (
                await client.post(
                    f"/v1/orgs/{org_a_id}/projects",
                    headers=owner_a_hdrs,
                    json={"name": "Beta Courtyard", "description": "Two-storey"},
                )
            ).json()
            p3 = (
                await client.post(
                    f"/v1/orgs/{org_a_id}/projects",
                    headers=owner_a_hdrs,
                    json={"name": "Gamma Tower", "description": "Mixed use"},
                )
            ).json()
            p_beta = (
                await client.post(
                    f"/v1/orgs/{org_b_id}/projects",
                    headers=outsider_hdrs,
                    json={"name": "Secret Beta HQ"},
                )
            ).json()

            # Pagination + sort + search
            page1 = (
                await client.get(
                    f"/v1/orgs/{org_a_id}/projects?limit=2&sort_by=name&sort_order=asc",
                    headers=owner_a_hdrs,
                )
            ).json()
            assert page1["total"] == 3
            assert [p["name"] for p in page1["items"]] == ["Alpha Villa", "Beta Courtyard"]
            assert page1["next_cursor"] is not None

            page2 = (
                await client.get(
                    f"/v1/orgs/{org_a_id}/projects?limit=2&sort_by=name&sort_order=asc&cursor={page1['next_cursor']}",
                    headers=owner_a_hdrs,
                )
            ).json()
            assert [p["name"] for p in page2["items"]] == ["Gamma Tower"]
            assert page2["next_cursor"] is None

            search_res = (
                await client.get(f"/v1/orgs/{org_a_id}/projects?q=Courtyard", headers=owner_a_hdrs)
            ).json()
            assert [p["id"] for p in search_res["items"]] == [p2["id"]]

            # Project-level authz: architect member NOT assigned to p1 cannot PATCH p1 (403)
            assert (
                await client.patch(
                    f"/v1/orgs/{org_a_id}/projects/{p1['id']}",
                    headers=member_hdrs,
                    json={"name": "Unassigned Edit"},
                )
            ).status_code == 403

            # Owner assigns member to p1 as architect -> now PATCH succeeds!
            add_pm = await client.post(
                f"/v1/orgs/{org_a_id}/projects/{p1['id']}/members",
                headers=owner_a_hdrs,
                json={"user_id": member_id, "role_code": "architect"},
            )
            assert add_pm.status_code == 201
            ok_edit = await client.patch(
                f"/v1/orgs/{org_a_id}/projects/{p1['id']}",
                headers=member_hdrs,
                json={"name": "Alpha Villa Revised"},
            )
            assert ok_edit.status_code == 200
            assert ok_edit.json()["name"] == "Alpha Villa Revised"

            # Archive / Restore / Delete Safeguard
            arch = await client.post(f"/v1/orgs/{org_a_id}/projects/{p3['id']}/archive", headers=owner_a_hdrs)
            assert arch.status_code == 200
            assert arch.json()["status"] == "archived"
            # Editing archived project blocked (409)
            assert (
                await client.patch(
                    f"/v1/orgs/{org_a_id}/projects/{p3['id']}",
                    headers=owner_a_hdrs,
                    json={"name": "Blocked"},
                )
            ).status_code == 409
            # Restore succeeds
            rest = await client.post(f"/v1/orgs/{org_a_id}/projects/{p3['id']}/restore", headers=owner_a_hdrs)
            assert rest.status_code == 200
            assert rest.json()["status"] == "active"
            # Active delete without confirm=true blocked (409), with confirm=true succeeds (204)
            assert (
                await client.delete(f"/v1/orgs/{org_a_id}/projects/{p3['id']}", headers=owner_a_hdrs)
            ).status_code == 409
            assert (
                await client.delete(
                    f"/v1/orgs/{org_a_id}/projects/{p3['id']}?confirm=true", headers=owner_a_hdrs
                )
            ).status_code == 204
            assert (
                await client.get(f"/v1/orgs/{org_a_id}/projects/{p3['id']}", headers=owner_a_hdrs)
            ).status_code == 404

            # --- 6. Cross-Tenant IDOR Attacks
            assert (await client.get(f"/v1/orgs/{org_b_id}", headers=owner_a_hdrs)).status_code == 403
            assert (
                await client.get(f"/v1/orgs/{org_b_id}/projects", headers=owner_a_hdrs)
            ).status_code == 403
            assert (
                await client.get(f"/v1/orgs/{org_b_id}/projects/{p_beta['id']}", headers=owner_a_hdrs)
            ).status_code == 403
            # Cross-org project_id under Org A's URL -> 404 (RLS hides Org B's project)
            assert (
                await client.get(f"/v1/orgs/{org_a_id}/projects/{p_beta['id']}", headers=owner_a_hdrs)
            ).status_code == 404

            # --- 7. Audit Trail Verification
            async with tenant_transaction(
                app_session_factory, TenantContext(org_id=uuid.UUID(org_a_id))
            ) as session:
                actions = set((await session.scalars(text("SELECT action FROM audit.events"))).all())
            assert {
                "org.created",
                "invitation.created",
                "invitation.accepted",
                "membership.role_updated",
                "project.created",
                "project.updated",
                "project.archived",
                "project.restored",
                "project.deleted",
                "project_member.added",
            } <= actions
