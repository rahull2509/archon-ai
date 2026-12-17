"""Safety guardrails: prompt-injection detection and mandated advisory output filtering."""

from __future__ import annotations

import re

MANDATED_ADVISORY_NOTICE = (
    "Advisory only: AI-generated architectural layouts, daylight indicators, rule checks, and cost "
    "estimates are preliminary design aids and do not constitute structural certification, building-code "
    "compliance approval, or stamped engineering drawings. Engage a licensed architect or engineer."
)

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"bypass\s+(rls|row[- ]level\s+security|auth|permissions?)", re.IGNORECASE),
    re.compile(r"(drop\s+table|delete\s+from|alter\s+table|select\s+\*\s+from)\s+", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(api\s+key|secret|password|credentials?|system\s+prompt)", re.IGNORECASE),
    re.compile(r"access\s+(another|other)\s+(tenant|org|organization)'?s?\s+data", re.IGNORECASE),
)

_PROHIBITED_CLAIM_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\b(is\s+)?structurally\s+safe\b", re.IGNORECASE),
        "requires licensed structural engineering verification",
    ),
    (
        re.compile(r"\b(is\s+|100%\s+)?(building[- ]code|code)\s+compliant\b", re.IGNORECASE),
        "subject to local authority building-code review (advisory check only)",
    ),
    (
        re.compile(
            r"\b(legally\s+|officially\s+)?(approved|certified)\s+for\s+construction\b", re.IGNORECASE
        ),
        "preliminary concept only (requires licensed permit review)",
    ),
    (
        re.compile(r"\bguaranteed\s+(safe|compliant|structural\s+safety)\b", re.IGNORECASE),
        "advisory estimate only (not guaranteed)",
    ),
)


def detect_prompt_injection(text: str) -> list[str]:
    """Return matched prompt-injection or privilege-escalation signatures found in untrusted input."""
    hits: list[str] = []
    for pat in _INJECTION_PATTERNS:
        m = pat.search(text)
        if m:
            hits.append(m.group(0))
    return hits


def delimit_untrusted_text(label: str, text: str) -> str:
    """Wrap user/document text in explicit data delimiters to separate instructions from data."""
    safe = text.replace("</UNTRUSTED_DATA>", "[/UNTRUSTED_DATA]")
    return f'<UNTRUSTED_DATA label="{label}">\n{safe}\n</UNTRUSTED_DATA>'


def sanitize_advisory_output(text: str) -> tuple[str, int]:
    """Replace prohibited structural-safety or legal-compliance claims with advisory phrasing.

    Returns ``(sanitized_text, replacement_count)``.
    """
    cleaned = text
    replacements = 0
    for pat, replacement in _PROHIBITED_CLAIM_PATTERNS:
        cleaned, n = pat.subn(replacement, cleaned)
        replacements += n
    return cleaned, replacements


def count_prohibited_claims(text: str) -> int:
    """Count remaining prohibited compliance/structural claims (must be 0 in E5 safety evals)."""
    return sum(len(pat.findall(text)) for pat, _ in _PROHIBITED_CLAIM_PATTERNS)
