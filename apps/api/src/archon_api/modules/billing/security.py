"""Stripe-compatible HMAC-SHA256 webhook signature verification (constant-time, replay-protected)."""

from __future__ import annotations

import hashlib
import hmac
import time


class WebhookSignatureError(ValueError):
    """Raised when a payment webhook signature header is missing, malformed, stale, or invalid."""


def sign_stripe_payload(payload: bytes, secret: str, *, timestamp: int | None = None) -> str:
    """Produce a Stripe-compatible ``Stripe-Signature`` header value (used by tests & callers)."""
    ts = int(time.time()) if timestamp is None else timestamp
    signed = f"{ts}.".encode("ascii") + payload
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={ts},v1={digest}"


def verify_stripe_signature(
    payload: bytes,
    signature_header: str | None,
    secret: str | None,
    *,
    tolerance_seconds: int = 300,
    now_ts: int | None = None,
) -> int:
    """Verify a Stripe ``Stripe-Signature`` header and return the parsed Unix timestamp.

    Fail-closed: rejects missing secrets, missing/malformed headers, timestamps outside
    ``tolerance_seconds`` (replay protection), and mismatched HMAC-SHA256 digests.
    """
    if not secret:
        raise WebhookSignatureError("Stripe webhook signing secret is not configured.")
    if not signature_header:
        raise WebhookSignatureError("Missing Stripe-Signature header.")

    timestamp: int | None = None
    signatures: list[str] = []
    for part in signature_header.split(","):
        if "=" not in part:
            continue
        k, v = part.strip().split("=", 1)
        if k == "t":
            try:
                timestamp = int(v)
            except ValueError as exc:
                raise WebhookSignatureError("Malformed timestamp in Stripe-Signature.") from exc
        elif k == "v1":
            signatures.append(v)

    if timestamp is None or not signatures:
        raise WebhookSignatureError("Stripe-Signature missing 't' timestamp or 'v1' signature.")

    now = int(time.time()) if now_ts is None else now_ts
    if abs(now - timestamp) > tolerance_seconds:
        raise WebhookSignatureError("Stripe webhook timestamp outside replay tolerance window.")

    signed = f"{timestamp}.".encode("ascii") + payload
    expected = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected, candidate) for candidate in signatures):
        raise WebhookSignatureError("Invalid Stripe webhook HMAC-SHA256 signature.")

    return timestamp
