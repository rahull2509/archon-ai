from __future__ import annotations

import json
import time
from typing import Any

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from archon_api.core.auth import ClerkAuthProvider, OIDCAuthProvider, build_auth_provider
from archon_api.core.config import Settings
from archon_api.core.errors import ServiceUnavailableError, UnauthorizedError


def _make_rsa_keypair(kid: str) -> tuple[rsa.RSAPrivateKey, dict[str, Any]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk_dict: dict[str, Any] = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk_dict["kid"] = kid
    jwk_dict["use"] = "sig"
    jwk_dict["alg"] = "RS256"
    return private_key, jwk_dict


def _sign(private_key: rsa.RSAPrivateKey, kid: str, claims: dict[str, Any]) -> str:
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": kid})


async def test_clerk_provider_verifies_valid_token_and_azp() -> None:
    priv, pub_jwk = _make_rsa_keypair("kid-1")
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"keys": [pub_jwk]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = ClerkAuthProvider(
        issuer="https://clerk.archon.example",
        jwks_url="https://clerk.archon.example/.well-known/jwks.json",
        authorized_parties=["https://app.archon.ai"],
        http_client=client,
    )

    now = int(time.time())
    token = _sign(
        priv,
        "kid-1",
        {
            "sub": "user_2clerkSubject",
            "iss": "https://clerk.archon.example",
            "exp": now + 300,
            "iat": now,
            "azp": "https://app.archon.ai",
            "email": "architect@example.com",
        },
    )
    verified = await provider.verify_token(token)
    assert verified.provider == "clerk"
    assert verified.subject == "user_2clerkSubject"
    assert verified.email == "architect@example.com"
    # Second verification uses cached JWKS (still 1 HTTP call)
    await provider.verify_token(token)
    assert calls == 1

    # Wrong azp is rejected
    bad_azp = _sign(
        priv,
        "kid-1",
        {
            "sub": "user_2clerkSubject",
            "iss": "https://clerk.archon.example",
            "exp": now + 300,
            "azp": "https://evil.example",
        },
    )
    with pytest.raises(UnauthorizedError, match="authorized party"):
        await provider.verify_token(bad_azp)
    await client.aclose()


async def test_oidc_provider_handles_key_rotation_and_rejects_bad_tokens() -> None:
    priv1, jwk1 = _make_rsa_keypair("kid-1")
    priv2, jwk2 = _make_rsa_keypair("kid-2")
    rotated = False

    def handler(_request: httpx.Request) -> httpx.Response:
        keys = [jwk1, jwk2] if rotated else [jwk1]
        return httpx.Response(200, json={"keys": keys})

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = OIDCAuthProvider(
        provider_name="oidc",
        issuer="https://idp.example.com",
        jwks_url="https://idp.example.com/.well-known/jwks.json",
        audience="archon-api",
        http_client=client,
    )
    now = int(time.time())

    # Prime cache with kid-1
    t1 = _sign(
        priv1, "kid-1", {"sub": "u1", "iss": "https://idp.example.com", "aud": "archon-api", "exp": now + 60}
    )
    assert (await provider.verify_token(t1)).subject == "u1"

    # Rotate to kid-2: provider refreshes JWKS once and verifies
    rotated = True
    t2 = _sign(
        priv2, "kid-2", {"sub": "u2", "iss": "https://idp.example.com", "aud": "archon-api", "exp": now + 60}
    )
    assert (await provider.verify_token(t2)).subject == "u2"

    # Expired token rejected
    expired = _sign(
        priv2, "kid-2", {"sub": "u2", "iss": "https://idp.example.com", "aud": "archon-api", "exp": now - 10}
    )
    with pytest.raises(UnauthorizedError):
        await provider.verify_token(expired)

    # HS256 / symmetric alg rejected before key lookup
    hs_token = jwt.encode(
        {"sub": "u", "iss": "https://idp.example.com", "exp": now + 60},
        "secret",
        algorithm="HS256",
        headers={"kid": "kid-1"},
    )
    with pytest.raises(UnauthorizedError, match="Unsupported token algorithm"):
        await provider.verify_token(hs_token)

    with pytest.raises(UnauthorizedError, match="Missing bearer token"):
        await provider.verify_token("   ")
    await client.aclose()


async def test_jwks_outage_raises_service_unavailable() -> None:
    def failing(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(502)

    priv, _ = _make_rsa_keypair("kid-1")
    client = httpx.AsyncClient(transport=httpx.MockTransport(failing))
    provider = OIDCAuthProvider(
        provider_name="oidc",
        issuer="https://idp.example.com",
        jwks_url="https://idp.example.com/.well-known/jwks.json",
        http_client=client,
    )
    token = _sign(
        priv, "kid-1", {"sub": "u1", "iss": "https://idp.example.com", "exp": int(time.time()) + 60}
    )
    with pytest.raises(ServiceUnavailableError) as exc_info:
        await provider.verify_token(token)
    assert exc_info.value.code == "AUTH_PROVIDER_UNAVAILABLE"
    await client.aclose()


def test_build_auth_provider_factory(test_settings: Settings) -> None:
    assert build_auth_provider(test_settings) is None

    clerk_cfg = test_settings.model_copy(
        update={"auth_provider": "clerk", "oidc_issuer": "https://clerk.archon.example"}
    )
    assert isinstance(build_auth_provider(clerk_cfg), ClerkAuthProvider)

    oidc_cfg = test_settings.model_copy(
        update={"auth_provider": "oidc", "oidc_issuer": "https://idp.example.com"}
    )
    p = build_auth_provider(oidc_cfg)
    assert isinstance(p, OIDCAuthProvider)
    assert not isinstance(p, ClerkAuthProvider)
