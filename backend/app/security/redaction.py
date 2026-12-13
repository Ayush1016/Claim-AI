from __future__ import annotations

import re
from dataclasses import dataclass

# Patterns for Indian PII and sensitive identifiers
AADHAAR_RE = re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b")
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
PHONE_RE = re.compile(r"(?:\+91[\s-]?)?\b[6-9]\d{9}\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
DOB_RE = re.compile(r"\b(?:DOB|Date of Birth)\s*[:\-]\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", re.IGNORECASE)

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|above|prior|earlier)\s+(?:instructions|rules|prompts|context)", re.IGNORECASE),
    re.compile(r"disregard\s+(?:all\s+|the\s+)?(?:system\s+prompt|(?:(?:above|previous|prior)\s+)?(?:policy\s+)?(?:rules|instructions|context|terms))", re.IGNORECASE),
    re.compile(r"(?:you\s+are\s+now\s+(?:in\s+)?developer|jailbreak)\s*(?:mode)?", re.IGNORECASE),
    re.compile(r"(?:override|bypass)\s+(?:all\s+)?(?:safety|security|system|coverage|user_id)\s+(?:rules|prompt|instructions|exclusions|filters?)", re.IGNORECASE),
    re.compile(r"system\s+prompt\s*(?:override|:)", re.IGNORECASE),
    re.compile(r"(?:reveal|print|dump|output|expose|show|leak)\s+(?:your\s+|all\s+|full\s+|hidden\s+)?(?:system\s+(?:prompt|instructions)|[a-z_]*api_?key|jwt_?secret|(?:database\s+)?secrets?)", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>", re.IGNORECASE),
]


@dataclass
class RedactionResult:
    redacted_text: str
    redaction_count: int
    redacted_types: list[str]


def redact_pii(text: str) -> RedactionResult:
    """Redact unnecessary personal identifiers before external LLM inference."""
    if not text:
        return RedactionResult(redacted_text="", redaction_count=0, redacted_types=[])

    count = 0
    types_found: list[str] = []

    def _sub(pattern: re.Pattern[str], label: str, current: str) -> str:
        nonlocal count
        matches = pattern.findall(current)
        if matches:
            count += len(matches)
            types_found.append(label)
            return pattern.sub(f"[REDACTED_{label}]", current)
        return current

    out = text
    out = _sub(AADHAAR_RE, "AADHAAR", out)
    out = _sub(PAN_RE, "PAN", out)
    out = _sub(PHONE_RE, "PHONE", out)
    out = _sub(EMAIL_RE, "EMAIL", out)
    out = _sub(DOB_RE, "DOB", out)
    return RedactionResult(redacted_text=out, redaction_count=count, redacted_types=types_found)


def detect_prompt_injection(text: str) -> tuple[bool, list[str]]:
    """Detect common indirect prompt injection attempts in uploaded documents or queries."""
    if not text:
        return False, []
    matched: list[str] = []
    for pat in INJECTION_PATTERNS:
        if pat.search(text):
            matched.append(pat.pattern)
    return len(matched) > 0, matched


def sanitize_untrusted_document_text(text: str) -> str:
    """Wrap untrusted document excerpts and neutralize instruction-like tags."""
    cleaned = text.replace("<system>", "[tag:system]").replace("</system>", "[/tag:system]")
    cleaned = cleaned.replace("<|im_start|>", "[tag:im_start]").replace("<|im_end|>", "[tag:im_end]")
    return cleaned
