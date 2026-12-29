"""Provider-agnostic OIDC authentication abstraction (Decision D-010: Clerk first).

Design goals:
* Backend code depends only on ``AuthProvider`` and ``VerifiedToken`` / ``Principal``.
* Clerk is the initial concrete implementation, using standard OIDC JWKS verification
  plus Clerk's optional ``azp`` (authorized party) check.
* Migrating to Auth0, Cognito, Keycloak, or another OIDC provider requires only
  changing configuration or swapping the provider adapter—no schema or handler rewrites.
* No fake or bypass authentication paths exist in production code.
"""

from __future__ import annotations

import asyncio
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx
import jwt
from jwt import PyJWK, PyJWKSet
from jwt.exceptions import InvalidTokenError, PyJWKError

from archon_api.core.config import Environment, Settings
from archon_api.core.errors import ServiceUnavailableError, UnauthorizedError

ALLOWED_JWT_ALGORITHMS: tuple[str, ...] = ("RS256", "RS384", "RS512", "ES256", "ES384", "EdDSA")


@dataclass(frozen=True, slots=True)
class VerifiedToken:
    """Normalized, cryptographically verified OIDC token claims."""

    provider: str
    subject: str
    issuer: str
    audience: str | None = None
    email: str | None = None
    claims: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Principal:
    """Authenticated ARCHON user principal bound to a request."""

    user_id: uuid.UUID
    external_provider: str
    external_subject: str
    email: str | None = None
    org_id: uuid.UUID | None = None
    roles: frozenset[str] = field(default_factory=frozenset)


class AuthProvider(Protocol):
    """Provider-agnostic interface for verifying incoming bearer tokens."""

    provider_name: str

    async def verify_token(self, token: str) -> VerifiedToken: ...

    async def close(self) -> None: ...


class OIDCAuthProvider:
    """Standard OIDC/JWKS JWT verifier with TTL-cached key set and explicit timeouts."""

    def __init__(
        self,
        *,
        provider_name: str,
        issuer: str,
        jwks_url: str,
        audience: str | None = None,
        jwks_cache_ttl_s: int = 300,
        http_timeout_s: float = 5.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        if not issuer:
            raise ValueError("OIDC issuer must be configured")
        if not jwks_url:
            raise ValueError("OIDC jwks_url must be configured")
        self.provider_name = provider_name
        self._issuer = issuer.rstrip("/")
        self._jwks_url = jwks_url
        self._audience = audience
        self._cache_ttl_s = jwks_cache_ttl_s
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(timeout=http_timeout_s)
        self._jwk_set: PyJWKSet | None = None
        self._fetched_at: float = 0.0
        self._lock = asyncio.Lock()

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _fetch_jwks(self, *, force_refresh: bool = False) -> PyJWKSet:
        now = time.monotonic()
        if not force_refresh and self._jwk_set is not None and (now - self._fetched_at) < self._cache_ttl_s:
            return self._jwk_set

        async with self._lock:
            now = time.monotonic()
            if (
                not force_refresh
                and self._jwk_set is not None
                and (now - self._fetched_at) < self._cache_ttl_s
            ):
                return self._jwk_set
            try:
                response = await self._client.get(self._jwks_url)
                response.raise_for_status()
                raw_jwks = response.json()
                jwk_set = PyJWKSet.from_dict(raw_jwks)
            except (httpx.HTTPError, ValueError, PyJWKError) as exc:
                raise ServiceUnavailableError(
                    "Unable to retrieve identity provider signing keys.",
                    code="AUTH_PROVIDER_UNAVAILABLE",
                ) from exc
            self._jwk_set = jwk_set
            self._fetched_at = time.monotonic()
            return jwk_set

    async def _resolve_signing_key(self, kid: str) -> PyJWK:
        jwk_set = await self._fetch_jwks(force_refresh=False)
        for key in jwk_set.keys:
            if key.key_id == kid:
                return key
        # Key rotation: retry once with a forced refresh
        jwk_set = await self._fetch_jwks(force_refresh=True)
        for key in jwk_set.keys:
            if key.key_id == kid:
                return key
        raise UnauthorizedError("Token signing key is not recognized.", code="UNKNOWN_SIGNING_KEY")

    def _validate_extra_claims(self, claims: dict[str, Any]) -> None:
        """Hook for provider-specific claim validation (e.g. Clerk 'azp')."""

    async def verify_token(self, token: str) -> VerifiedToken:
        if not token or not token.strip():
            raise UnauthorizedError("Missing bearer token.", code="MISSING_TOKEN")
        try:
            header = jwt.get_unverified_header(token)
        except InvalidTokenError as exc:
            raise UnauthorizedError("Malformed authentication token.", code="INVALID_TOKEN") from exc

        alg = header.get("alg")
        kid = header.get("kid")
        if alg not in ALLOWED_JWT_ALGORITHMS or not isinstance(kid, str) or not kid:
            raise UnauthorizedError(
                "Unsupported token algorithm or missing key id.",
                code="INVALID_TOKEN_HEADER",
            )

        signing_key = await self._resolve_signing_key(kid)
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                signing_key.key,
                algorithms=[alg],
                issuer=self._issuer,
                audience=self._audience,
                options={
                    "require": ["exp", "sub", "iss"],
                    "verify_aud": self._audience is not None,
                },
            )
        except InvalidTokenError as exc:
            raise UnauthorizedError(
                "Authentication token verification failed.", code="INVALID_TOKEN"
            ) from exc

        self._validate_extra_claims(claims)

        subject = claims.get("sub")
        issuer = claims.get("iss")
        if not isinstance(subject, str) or not subject or not isinstance(issuer, str):
            raise UnauthorizedError("Token missing required subject/issuer claims.", code="INVALID_TOKEN")

        raw_aud = claims.get("aud")
        audience = raw_aud if isinstance(raw_aud, str) else None
        raw_email = claims.get("email")
        email = raw_email if isinstance(raw_email, str) else None

        return VerifiedToken(
            provider=self.provider_name,
            subject=subject,
            issuer=issuer,
            audience=audience,
            email=email,
            claims=claims,
        )


class ClerkAuthProvider(OIDCAuthProvider):
    """Clerk OIDC verifier adding optional authorized-party (``azp``) validation."""

    def __init__(
        self,
        *,
        issuer: str,
        jwks_url: str,
        audience: str | None = None,
        authorized_parties: list[str] | None = None,
        jwks_cache_ttl_s: int = 300,
        http_timeout_s: float = 5.0,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        super().__init__(
            provider_name="clerk",
            issuer=issuer,
            jwks_url=jwks_url,
            audience=audience,
            jwks_cache_ttl_s=jwks_cache_ttl_s,
            http_timeout_s=http_timeout_s,
            http_client=http_client,
        )
        self._authorized_parties = frozenset(authorized_parties or ())

    def _validate_extra_claims(self, claims: dict[str, Any]) -> None:
        if not self._authorized_parties:
            return
        azp = claims.get("azp")
        if not isinstance(azp, str) or azp not in self._authorized_parties:
            raise UnauthorizedError(
                "Token authorized party (azp) is not allowed.",
                code="INVALID_AUTHORIZED_PARTY",
            )


class LocalDemoAuthProvider:
    """Dev/test-only HS256 JWT issuer & verifier for local demos when Clerk is disabled.

    Never instantiated in staging or production (enforced by ``Settings`` validator and
    ``build_auth_provider``).
    """

    provider_name: str = "demo"

    def __init__(self, *, secret: str, issuer: str = "archon-local-demo") -> None:
        if len(secret) < 16:
            raise ValueError("Demo JWT secret must be at least 16 characters.")
        self._secret = secret
        self._issuer = issuer

    def issue_token(
        self,
        *,
        subject: str,
        email: str,
        full_name: str,
        ttl_seconds: int = 43_200,
    ) -> str:
        now = int(time.time())
        payload: dict[str, Any] = {
            "iss": self._issuer,
            "sub": subject,
            "email": email,
            "name": full_name,
            "sid": f"demo_sess_{uuid.uuid4().hex[:16]}",
            "iat": now,
            "exp": now + ttl_seconds,
        }
        return str(jwt.encode(payload, self._secret, algorithm="HS256"))

    async def verify_token(self, token: str) -> VerifiedToken:
        if not token or not token.strip():
            raise UnauthorizedError("Missing bearer token.", code="MISSING_TOKEN")
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                self._secret,
                algorithms=["HS256"],
                issuer=self._issuer,
                options={"require": ["exp", "sub", "iss"]},
            )
        except InvalidTokenError as exc:
            raise UnauthorizedError(
                "Authentication token verification failed.", code="INVALID_TOKEN"
            ) from exc

        subject = claims.get("sub")
        issuer = claims.get("iss")
        if not isinstance(subject, str) or not subject or not isinstance(issuer, str):
            raise UnauthorizedError("Token missing required subject/issuer claims.", code="INVALID_TOKEN")
        raw_email = claims.get("email")
        email = raw_email if isinstance(raw_email, str) else None
        return VerifiedToken(
            provider=self.provider_name,
            subject=subject,
            issuer=issuer,
            audience=None,
            email=email,
            claims=claims,
        )

    async def close(self) -> None:
        return None


def build_auth_provider(
    settings: Settings, *, http_client: httpx.AsyncClient | None = None
) -> AuthProvider | None:
    """Construct the configured OIDC auth provider, or dev-only demo provider when enabled."""
    if (
        settings.environment in (Environment.DEVELOPMENT, Environment.TEST)
        and settings.demo_auth_enabled
        and settings.demo_jwt_secret is not None
    ):
        return LocalDemoAuthProvider(secret=settings.demo_jwt_secret.get_secret_value())
    if not settings.oidc_issuer or not settings.effective_jwks_url:
        return None
    if settings.auth_provider == "clerk":
        return ClerkAuthProvider(
            issuer=settings.oidc_issuer,
            jwks_url=settings.effective_jwks_url,
            audience=settings.oidc_audience,
            authorized_parties=settings.clerk_authorized_parties,
            jwks_cache_ttl_s=settings.oidc_jwks_cache_ttl_s,
            http_timeout_s=settings.oidc_http_timeout_s,
            http_client=http_client,
        )
    return OIDCAuthProvider(
        provider_name="oidc",
        issuer=settings.oidc_issuer,
        jwks_url=settings.effective_jwks_url,
        audience=settings.oidc_audience,
        jwks_cache_ttl_s=settings.oidc_jwks_cache_ttl_s,
        http_timeout_s=settings.oidc_http_timeout_s,
        http_client=http_client,
    )
