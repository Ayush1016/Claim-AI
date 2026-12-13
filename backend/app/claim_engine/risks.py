from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass
class RiskIndicatorItem:
    code: str
    severity: str  # informational | low | medium | high | requires_human_review
    reason: str
    supporting_evidence: str
    policy_clause: str | None
    recommended_action: str
    limitations: str


def evaluate_rejection_risks(
    *,
    missing_documents: list[str],
    treatment_date: date | None,
    policy_effective_from: date | None,
    policy_effective_to: date | None,
    submission_deadline_days: int | None,
    discharge_date: date | None,
    policy_missing_terms: list[str],
    anomalies_count: int,
    today: date | None = None,
) -> list[RiskIndicatorItem]:
    """Identify explainable potential rejection risks without fabricated probabilities."""
    ref_today = today or date.today()
    risks: list[RiskIndicatorItem] = []

    if "discharge_summary" in missing_documents:
        risks.append(
            RiskIndicatorItem(
                code="MISSING_DISCHARGE_SUMMARY",
                severity="high",
                reason="Discharge summary is missing for a hospitalization/daycare claim.",
                supporting_evidence="Required document checklist shows 'discharge_summary' not uploaded.",
                policy_clause="Standard Claim Documentation Requirements",
                recommended_action="Upload the signed hospital discharge summary.",
                limitations="Based on standard Indian TPA checklists.",
            )
        )

    if "prescription" in missing_documents:
        risks.append(
            RiskIndicatorItem(
                code="MISSING_PRESCRIPTION",
                severity="medium",
                reason="Treating doctor's prescription is missing.",
                supporting_evidence="Required document checklist shows 'prescription' not uploaded.",
                policy_clause="Claim Documentation Clause",
                recommended_action="Upload the doctor's prescription supporting medicines/diagnostics.",
                limitations="Inpatient bills may still be reviewed if discharge summary lists medications.",
            )
        )

    if treatment_date and policy_effective_from and policy_effective_to:
        if not (policy_effective_from <= treatment_date <= policy_effective_to):
            risks.append(
                RiskIndicatorItem(
                    code="POLICY_EXPIRED_ON_TREATMENT_DATE",
                    severity="high",
                    reason="Treatment date falls outside the active policy coverage period.",
                    supporting_evidence=f"Treatment date {treatment_date} vs policy period {policy_effective_from} to {policy_effective_to}.",
                    policy_clause="Policy Schedule — Period of Insurance",
                    recommended_action="Verify policy renewal endorsement or correct the treatment date.",
                    limitations="Grace period or renewal continuity is not automatically assumed.",
                )
            )

    if discharge_date and submission_deadline_days is not None:
        days_elapsed = (ref_today - discharge_date).days
        if days_elapsed > submission_deadline_days:
            risks.append(
                RiskIndicatorItem(
                    code="SUBMISSION_DEADLINE_EXCEEDED",
                    severity="high",
                    reason=f"Claim submission window ({submission_deadline_days} days) may have elapsed ({days_elapsed} days since discharge).",
                    supporting_evidence=f"Discharge date {discharge_date}, reference date {ref_today}.",
                    policy_clause="Claim Intimation & Submission Timeline",
                    recommended_action="Include a written condonation/delay explanation letter when submitting.",
                    limitations="IRDAI guidelines allow genuine delay explanations in many cases.",
                )
            )

    if policy_missing_terms:
        risks.append(
            RiskIndicatorItem(
                code="INSUFFICIENT_POLICY_EVIDENCE",
                severity="requires_human_review",
                reason="Critical policy terms could not be verified from the uploaded policy document.",
                supporting_evidence=f"Missing terms: {', '.join(policy_missing_terms)}",
                policy_clause=None,
                recommended_action="Upload the complete policy schedule/wordings or confirm terms manually.",
                limitations="Assessment cannot guarantee coverage for unverified terms.",
            )
        )

    if anomalies_count > 0:
        risks.append(
            RiskIndicatorItem(
                code="BILLING_ANOMALY_DETECTED",
                severity="medium",
                reason=f"{anomalies_count} billing/document consistency anomaly(ies) flagged.",
                supporting_evidence="Automated deterministic/statistical billing checks flagged discrepancies.",
                policy_clause="Bill Verification & Reasonable Charges",
                recommended_action="Review flagged invoices and upload itemized/corrected bills.",
                limitations="Automated flags require human verification and do not imply intentional error.",
            )
        )

    return risks
