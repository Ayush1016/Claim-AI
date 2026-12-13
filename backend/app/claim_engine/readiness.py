from __future__ import annotations

from dataclasses import dataclass, field

REQUIRED_DOCS_BY_CATEGORY: dict[str, list[str]] = {
    "hospitalization_reimbursement": [
        "discharge_summary",
        "hospital_bill",
        "payment_receipt",
        "prescription",
        "claim_form",
    ],
    "cashless_hospitalization": ["discharge_summary", "hospital_bill", "claim_form"],
    "pre_hospitalization": ["prescription", "diagnostic_report", "medical_invoice"],
    "post_hospitalization": ["discharge_summary", "prescription", "pharmacy_bill"],
    "opd": ["prescription", "medical_invoice"],
    "diagnostic": ["prescription", "diagnostic_report", "medical_invoice"],
    "daycare": ["discharge_summary", "hospital_bill", "payment_receipt"],
    "pharmacy": ["prescription", "pharmacy_bill"],
}


@dataclass
class ReadinessBreakdown:
    document_completeness: int
    document_consistency: int
    policy_completeness: int
    financial_validation: int
    user_confirmations: int


@dataclass
class ReadinessResult:
    overall_score: int
    breakdown: ReadinessBreakdown
    missing_documents: list[str] = field(default_factory=list)
    inconsistent_fields: list[str] = field(default_factory=list)
    unverified_information: list[str] = field(default_factory=list)
    recommended_actions: list[str] = field(default_factory=list)
    disclaimer: str = (
        "Readiness score measures documentation and validation completeness (0-100). "
        "It is NOT a probability of insurer claim approval."
    )


def compute_claim_readiness(
    *,
    category: str,
    uploaded_doc_types: list[str],
    consistency_checks_passed: int,
    consistency_checks_total: int,
    policy_missing_terms: list[str],
    has_policy_attached: bool,
    financial_anomalies_count: int,
    unverified_fields_count: int,
) -> ReadinessResult:
    """Deterministic explainable readiness score (0-100) with configurable weights (35/20/20/15/10)."""
    required = REQUIRED_DOCS_BY_CATEGORY.get(category, ["hospital_bill", "prescription"])
    present_set = set(uploaded_doc_types)
    missing_docs = [d for d in required if d not in present_set]
    doc_ratio = (len(required) - len(missing_docs)) / max(1, len(required))
    doc_score = round(doc_ratio * 35)

    if consistency_checks_total > 0:
        cons_score = round((consistency_checks_passed / consistency_checks_total) * 20)
    else:
        cons_score = 20 if present_set else 0

    if not has_policy_attached:
        pol_score = 0
    else:
        pol_penalty = min(20, len(policy_missing_terms) * 5)
        pol_score = max(0, 20 - pol_penalty)

    fin_score = max(0, 15 - financial_anomalies_count * 5) if present_set else 0
    conf_score = max(0, 10 - unverified_fields_count * 2) if present_set else 0

    total = max(0, min(100, doc_score + cons_score + pol_score + fin_score + conf_score))

    actions: list[str] = []
    for m in missing_docs:
        actions.append(f"Upload required document: {m.replace('_', ' ')}")
    if not has_policy_attached:
        actions.append("Associate an active insurance policy with this claim.")
    if unverified_fields_count > 0:
        actions.append(f"Review and verify {unverified_fields_count} low-confidence extracted field(s).")
    if financial_anomalies_count > 0:
        actions.append(f"Resolve {financial_anomalies_count} flagged billing anomaly/anomalies.")

    unverified_info = list(policy_missing_terms)
    if unverified_fields_count > 0:
        unverified_info.append(f"{unverified_fields_count} extracted document field(s) need confirmation")

    return ReadinessResult(
        overall_score=total,
        breakdown=ReadinessBreakdown(
            document_completeness=doc_score,
            document_consistency=cons_score,
            policy_completeness=pol_score,
            financial_validation=fin_score,
            user_confirmations=conf_score,
        ),
        missing_documents=missing_docs,
        inconsistent_fields=[],
        unverified_information=unverified_info,
        recommended_actions=actions,
    )
