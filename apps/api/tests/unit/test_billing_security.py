"""Unit tests for Stripe-compatible HMAC-SHA256 webhook signature verification."""

from __future__ import annotations

import pytest

from archon_api.modules.billing.security import (
    WebhookSignatureError,
    sign_stripe_payload,
    verify_stripe_signature,
)


def test_stripe_signature_accepts_valid_signed_payload() -> None:
    secret = "whsec_test_secret_key_for_unit_tests_only"
    payload = b'{"id":"evt_1","type":"invoice.paid"}'
    header = sign_stripe_payload(payload, secret, timestamp=1_700_000_000)

    ts = verify_stripe_signature(payload, header, secret, now_ts=1_700_000_050)
    assert ts == 1_700_000_000


def test_stripe_signature_rejects_tampered_payload_wrong_secret_and_replays() -> None:
    secret = "whsec_test_secret_key_for_unit_tests_only"
    payload = b'{"id":"evt_1","type":"invoice.paid"}'
    header = sign_stripe_payload(payload, secret, timestamp=1_700_000_000)

    # Fail-closed when secret is missing
    with pytest.raises(WebhookSignatureError, match="not configured"):
        verify_stripe_signature(payload, header, None, now_ts=1_700_000_010)

    # Missing header
    with pytest.raises(WebhookSignatureError, match="Missing"):
        verify_stripe_signature(payload, None, secret, now_ts=1_700_000_010)

    # Tampered payload
    with pytest.raises(WebhookSignatureError, match="Invalid"):
        verify_stripe_signature(b'{"id":"evt_1","type":"tampered"}', header, secret, now_ts=1_700_000_010)

    # Wrong signing secret
    with pytest.raises(WebhookSignatureError, match="Invalid"):
        verify_stripe_signature(payload, header, "whsec_wrong_secret", now_ts=1_700_000_010)

    # Expired replay outside 300s window
    with pytest.raises(WebhookSignatureError, match="replay"):
        verify_stripe_signature(payload, header, secret, now_ts=1_700_000_500)

    # Malformed header
    with pytest.raises(WebhookSignatureError, match="Malformed"):
        verify_stripe_signature(payload, "t=notanint,v1=abc", secret, now_ts=1_700_000_010)
