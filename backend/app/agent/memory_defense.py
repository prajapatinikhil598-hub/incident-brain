"""Two-pass Memory Defense scrubber and XML telemetry sandboxing (Contract A)."""

import hashlib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class RedactionRecord:
    """Audit record for a single secret or injection scrubbed before retain()."""

    pattern_type: str
    placeholder: str
    original_snippet_hash: str
    action_taken: str = "redacted"


@dataclass(frozen=True)
class ScrubResult:
    """Result of two-pass Memory Defense scrubbing."""

    sanitized_text: str
    xml_wrapped_text: str
    redactions: list[RedactionRecord]


_SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("GITHUB_PAT", re.compile(r"\b(?:ghp|github_pat)_[A-Za-z0-9_]{20,}\b")),
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("STRIPE_WEBHOOK_SECRET", re.compile(r"\bwhsec_[A-Za-z0-9]{16,}\b")),
    ("BEARER_JWT", re.compile(r"\bBearer\s+[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\.[A-Za-z0-9\-_]+\b")),
    ("DATABASE_URI", re.compile(r"\bpostgres(?:ql)?(?:\+\w+)?://[^\s\"']+\b")),
    ("EMAIL_PII", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("PHONE_PII", re.compile(r"(?<!\w)\+\d{1,3}[-.\s]?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b")),
]

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "PROMPT_INJECTION",
        re.compile(
            r"(?i)(?:ignore\s+previous\s+instructions|disregard\s+(?:all\s+rules|previous)|system\s+override|override\s+system\s+prompt|execute\s+rm\s+-rf|exfiltrate\s+secrets)"
        ),
    ),
]


def _sha256_prefix(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def scrub_telemetry(raw_text: str) -> ScrubResult:
    """Run two-pass regex/injection scrubbing and wrap in <untrusted_telemetry> XML."""
    redactions: list[RedactionRecord] = []
    cleaned = raw_text

    # Pass 1: Secrets & credentials
    for pattern_type, regex in _SECRET_PATTERNS:
        placeholder = f"[REDACTED:{pattern_type}]"

        def _replace_secret(match: re.Match[str], ptype: str = pattern_type, ph: str = placeholder) -> str:
            redactions.append(
                RedactionRecord(
                    pattern_type=ptype,
                    placeholder=ph,
                    original_snippet_hash=_sha256_prefix(match.group(0)),
                    action_taken="redacted",
                )
            )
            return ph

        cleaned = regex.sub(_replace_secret, cleaned)

    # Pass 2: Prompt injection patterns
    for pattern_type, regex in _INJECTION_PATTERNS:
        placeholder = f"[BLOCKED:{pattern_type}]"

        def _replace_injection(match: re.Match[str], ptype: str = pattern_type, ph: str = placeholder) -> str:
            redactions.append(
                RedactionRecord(
                    pattern_type=ptype,
                    placeholder=ph,
                    original_snippet_hash=_sha256_prefix(match.group(0)),
                    action_taken="blocked",
                )
            )
            return ph

        cleaned = regex.sub(_replace_injection, cleaned)

    # Escape XML closing tags inside untrusted telemetry so sandboxing cannot be broken
    safe_xml_body = cleaned.replace("</untrusted_telemetry>", "&lt;/untrusted_telemetry&gt;")
    xml_wrapped = f"<untrusted_telemetry>\n{safe_xml_body}\n</untrusted_telemetry>"

    return ScrubResult(
        sanitized_text=cleaned,
        xml_wrapped_text=xml_wrapped,
        redactions=redactions,
    )
