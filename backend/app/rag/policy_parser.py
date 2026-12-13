from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.services.ocr_pipeline import DocumentParseResult


@dataclass
class ExtractedClause:
    clause_type: str
    title: str
    clause_text: str
    page_number: int
    source_excerpt: str
    confidence: float


@dataclass
class ParsedPolicyData:
    insurer_name: str | None = None
    policy_number: str | None = None
    plan_name: str | None = None
    policy_type: str = "individual"
    effective_from: date | None = None
    effective_to: date | None = None
    sum_insured_inr: Decimal | None = None
    premium_inr: Decimal | None = None
    copayment_percent: Decimal | None = None
    deductible_inr: Decimal | None = None
    room_rent_limit_type: str | None = None
    room_rent_limit_value: Decimal | None = None
    icu_limit_value: Decimal | None = None
    pre_hosp_days: int | None = None
    post_hosp_days: int | None = None
    opd_covered: bool | None = None
    opd_limit_inr: Decimal | None = None
    daycare_covered: bool | None = None
    ambulance_limit_inr: Decimal | None = None
    restoration_benefit: str | None = None
    no_claim_bonus_percent: Decimal | None = None
    claim_submission_deadline_days: int | None = None
    normalized_terms: dict[str, Any] = field(default_factory=dict)
    clauses: list[ExtractedClause] = field(default_factory=list)
    extraction_confidence: float = 0.0


def _parse_date(val: str) -> date | None:
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y"):
        try:
            return datetime.strptime(val.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _parse_decimal(val: str) -> Decimal | None:
    try:
        cleaned = val.replace(",", "").strip()
        return Decimal(cleaned)
    except Exception:
        return None


def parse_policy_document(parse_result: DocumentParseResult) -> ParsedPolicyData:
    """Extract normalized Indian health insurance terms and page-cited clauses without inventing missing terms."""
    full_text = "\n".join(p.raw_text for p in parse_result.pages)
    result = ParsedPolicyData()
    hits = 0

    def _search(pat: str) -> re.Match[str] | None:
        return re.search(pat, full_text, re.IGNORECASE | re.MULTILINE)

    if m := _search(r"(?:Insurer|Insurance Company|Company Name)\s*[:\-]\s*([^\n]{3,80})"):
        result.insurer_name = m.group(1).strip()
        hits += 1
    if m := _search(r"Policy\s*(?:No\.?|Number)\s*[:\-]\s*([A-Z0-9/-]{4,40})"):
        result.policy_number = m.group(1).strip()
        hits += 1
    if m := _search(r"(?:Plan\s*Name|Product\s*Name)\s*[:\-]\s*([^\n]{3,80})"):
        result.plan_name = m.group(1).strip()
        hits += 1
    if "family floater" in full_text.lower():
        result.policy_type = "family_floater"

    if m := _search(r"(?:Policy\s*Period|Valid\s*From)\s*[:\-]?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})\s*(?:to|till|-)\s*(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4})"):
        result.effective_from = _parse_date(m.group(1))
        result.effective_to = _parse_date(m.group(2))
        hits += 1

    if m := _search(r"Sum\s*Insured\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)"):
        result.sum_insured_inr = _parse_decimal(m.group(1))
        hits += 1
    if m := _search(r"(?:Annual\s*Premium|Total\s*Premium|Premium)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)"):
        result.premium_inr = _parse_decimal(m.group(1))
    if m := _search(r"Co-?payment\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*%"):
        result.copayment_percent = _parse_decimal(m.group(1))
        hits += 1
    if m := _search(r"Deductible\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)"):
        result.deductible_inr = _parse_decimal(m.group(1))
        hits += 1

    if m := _search(r"Room\s*Rent\s*Limit\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*%\s*of\s*Sum\s*Insured"):
        result.room_rent_limit_type = "percent_of_sum_insured"
        result.room_rent_limit_value = _parse_decimal(m.group(1))
        hits += 1
    elif m := _search(r"Room\s*Rent\s*Limit\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)\s*(?:per\s*day|/day)?"):
        result.room_rent_limit_type = "fixed_per_day"
        result.room_rent_limit_value = _parse_decimal(m.group(1))
        hits += 1

    if m := _search(r"ICU\s*(?:Charges|Limit)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)"):
        result.icu_limit_value = _parse_decimal(m.group(1))
    if m := _search(r"Pre-?hospitali[sz]ation\s*[:\-]?\s*(\d{1,3})\s*days"):
        result.pre_hosp_days = int(m.group(1))
        hits += 1
    if m := _search(r"Post-?hospitali[sz]ation\s*[:\-]?\s*(\d{1,3})\s*days"):
        result.post_hosp_days = int(m.group(1))
        hits += 1
    if m := _search(r"OPD\s*(?:Coverage|Benefit)\s*[:\-]?\s*(Covered|Included|Yes|Not Covered|Excluded|No)(?:\s*up\s*to\s*(?:INR|Rs\.?|₹)?\s*([\d,]+))?"):
        ans = m.group(1).lower()
        result.opd_covered = ans in {"covered", "included", "yes"}
        if m.group(2):
            result.opd_limit_inr = _parse_decimal(m.group(2))
        hits += 1
    if m := _search(r"Day\s*care\s*(?:Procedures|Coverage)\s*[:\-]?\s*(Covered|Included|Yes|Not Covered|No)"):
        result.daycare_covered = m.group(1).lower() in {"covered", "included", "yes"}
        hits += 1
    if m := _search(r"Ambulance\s*(?:Cover|Limit|Charges)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+)"):
        result.ambulance_limit_inr = _parse_decimal(m.group(1))
    if m := _search(r"No\s*Claim\s*Bonus\s*[:\-]?\s*(\d+(?:\.\d+)?)\s*%"):
        result.no_claim_bonus_percent = _parse_decimal(m.group(1))
    if m := _search(r"(?:Claim\s*Submission\s*Deadline|Intimation\s*within)\s*[:\-]?\s*(\d{1,3})\s*days"):
        result.claim_submission_deadline_days = int(m.group(1))

    # Extract clauses with page-level provenance
    clause_keywords = {
        "exclusion": ["permanent exclusion", "excluded", "not covered"],
        "waiting_period": ["waiting period", "pre-existing disease", "ped", "initial waiting"],
        "sublimit": ["sub-limit", "sublimit", "cataract", "knee replacement", "maternity"],
        "coverage": ["covered expenses", "hospitalization", "daycare", "pre-hospitalization", "post-hospitalization"],
    }
    for page in parse_result.pages:
        for line in page.raw_text.splitlines():
            clean = line.strip()
            if len(clean) < 15:
                continue
            low = clean.lower()
            for c_type, kws in clause_keywords.items():
                if any(kw in low for kw in kws):
                    result.clauses.append(
                        ExtractedClause(
                            clause_type=c_type,
                            title=clean[:90],
                            clause_text=clean,
                            page_number=page.page_number,
                            source_excerpt=clean[:240],
                            confidence=0.85,
                        )
                    )
                    break

    # Record explicit unknown status for missing critical terms
    missing_terms = []
    if result.sum_insured_inr is None:
        missing_terms.append("sum_insured_inr")
    if result.copayment_percent is None:
        missing_terms.append("copayment_percent")
    if result.room_rent_limit_value is None:
        missing_terms.append("room_rent_limit")

    result.normalized_terms = {
        "missing_critical_terms": missing_terms,
        "status": "complete" if not missing_terms else "partial_unknown",
    }
    result.extraction_confidence = round(min(0.98, 0.35 + 0.08 * hits), 3)
    return result
