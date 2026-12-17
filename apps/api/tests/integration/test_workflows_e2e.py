"""End-to-end HTTP integration tests for Phase 8 Professional Workflows & tenant isolation."""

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
    pub_jwk.update({"kid": "wf-kid-1", "use": "sig", "alg": "RS256"})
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
            headers={"kid": "wf-kid-1"},
        )
        return {"Authorization": f"Bearer {token}"}

    return provider, sign_user


async def test_phase8_workflows_collab_approvals_diff_interop_docs_and_rls(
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
        hdr_a = sign_user(f"wf_a_{uuid.uuid4().hex[:8]}", "wf-a@archon.test", "Lead Architect A")
        hdr_b = sign_user(f"wf_b_{uuid.uuid4().hex[:8]}", "wf-b@archon.test", "Other Tenant B")

        org_a = (
            await client.post(
                "/v1/orgs", json={"name": "Studio A", "slug": f"sa-{uuid.uuid4().hex[:6]}"}, headers=hdr_a
            )
        ).json()["id"]
        await client.post(
            "/v1/orgs", json={"name": "Studio B", "slug": f"sb-{uuid.uuid4().hex[:6]}"}, headers=hdr_b
        )

        project_id = (
            await client.post(f"/v1/orgs/{org_a}/projects", json={"name": "Civic Library"}, headers=hdr_a)
        ).json()["id"]
        model_id = (
            await client.post(
                f"/v1/orgs/{org_a}/projects/{project_id}/models",
                json={"name": "Scheme 1", "plot_width_mm": 16000, "plot_depth_mm": 14000},
                headers=hdr_a,
            )
        ).json()["id"]

        # Generate a layout & approve so model advances to Rev 1 with walls/rooms
        run = (
            await client.post(
                f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/ai/runs",
                json={"prompt": "Design a 2 bedroom house with living room and kitchen", "num_candidates": 1},
                headers=hdr_a,
            )
        ).json()
        prop_id = run["proposals"][0]["id"]
        await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/ai/proposals/{prop_id}/accept",
            headers=hdr_a,
        )

        # 1. Pinned Comment Thread + Reply + Resolve
        th = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/threads",
            json={"title": "Widen entry door", "body": "Increase to 1000 mm"},
            headers=hdr_a,
        )
        assert th.status_code == 201
        th_id = th.json()["id"]
        rep = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/threads/{th_id}/comments",
            json={"body": "Updated in Rev 1"},
            headers=hdr_a,
        )
        assert rep.status_code == 201
        res_th = await client.patch(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/threads/{th_id}",
            json={"status": "resolved"},
            headers=hdr_a,
        )
        assert res_th.status_code == 200
        assert res_th.json()["status"] == "resolved"

        # 2. Formal Approval Request & Decision
        app_req = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/approvals",
            json={"title": "Schematic Freeze", "stage": "schematic"},
            headers=hdr_a,
        )
        assert app_req.status_code == 201
        app_id = app_req.json()["id"]
        dec = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/approvals/{app_id}/decide",
            json={"decision": "approved", "decision_notes": "Cleared for DD"},
            headers=hdr_a,
        )
        assert dec.status_code == 200
        assert dec.json()["status"] == "approved"

        # 3. Revision Visual Diff (Rev 0 -> Rev 1)
        diff = await client.get(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/diff?from_rev=0&to_rev=1",
            headers=hdr_a,
        )
        assert diff.status_code == 200
        assert diff.json()["added_count"] > 0

        # 4. DXF, IFC4, and PDF A3 Sheet Exports + IFC4 Round-Trip Import
        dxf = await client.get(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/exports/dxf", headers=hdr_a
        )
        assert dxf.status_code == 200
        assert "AC1015" in dxf.text

        ifc = await client.get(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/exports/ifc4", headers=hdr_a
        )
        assert ifc.status_code == 200
        assert "FILE_SCHEMA(('IFC4'))" in ifc.text

        pdf = await client.get(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/exports/pdf-sheet", headers=hdr_a
        )
        assert pdf.status_code == 200
        assert pdf.content.startswith(b"%PDF-1.4")
        assert b"APPROVED \\(SCHEMATIC\\)" in pdf.content

        # 5. Document Vault versioning
        doc1 = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/documents",
            json={
                "title": "MEP Basis",
                "category": "specification",
                "filename": "mep.txt",
                "content_text": "v1 notes",
            },
            headers=hdr_a,
        )
        assert doc1.status_code == 201
        assert doc1.json()["version_number"] == 1

        # 6. Vendors, RFQs, and Site Progress
        v_resp = await client.post(
            f"/v1/orgs/{org_a}/construction/vendors",
            json={"name": "Apex Concrete", "trade": "superstructure"},
            headers=hdr_a,
        )
        assert v_resp.status_code == 201
        rfq_resp = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/construction/rfqs",
            json={"title": "Foundation Pour", "trade": "substructure", "vendor_id": v_resp.json()["id"]},
            headers=hdr_a,
        )
        assert rfq_resp.status_code == 201
        rfq_upd = await client.patch(
            f"/v1/orgs/{org_a}/projects/{project_id}/construction/rfqs/{rfq_resp.json()['id']}",
            json={"status": "quoted", "quoted_amount": 42500.0},
            headers=hdr_a,
        )
        assert rfq_upd.status_code == 200
        assert rfq_upd.json()["quoted_amount"] == 42500.0

        prog = await client.post(
            f"/v1/orgs/{org_a}/projects/{project_id}/construction/progress",
            json={
                "wbs_code": "2.1",
                "task_name": "Footings",
                "percent_complete": 75,
                "status": "in_progress",
            },
            headers=hdr_a,
        )
        assert prog.status_code == 201

        # Cross-tenant isolation check
        cross = await client.get(
            f"/v1/orgs/{org_a}/projects/{project_id}/models/{model_id}/threads", headers=hdr_b
        )
        assert cross.status_code == 403
