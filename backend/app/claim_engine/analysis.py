from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from difflib import SequenceMatcher
from typing import Any

import numpy as np
from sklearn.ensemble import IsolationForest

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


@dataclass
class RiskIndicatorItem:
    code: str
    severity: str
    reason: str
    supporting_evidence: str
    policy_clause: str | None
    recommended_action: str
    limitations: str


@dataclass
class InvoiceRecord:
    document_id: str
    file_hash: str
    invoice_number: str | None = None
    patient_name: str | None = None
    invoice_date: date | None = None
    admission_date: date | None = None
    discharge_date: date | None = None
    subtotal_inr: Decimal | None = None
    tax_inr: Decimal | None = None
    discount_inr: Decimal | None = None
    total_amount_inr: Decimal | None = None
    line_items: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class AnomalyFindingItem:
    document_id: str | None
    detector_type: str
    anomaly_type: str
    severity: str
    description: str
    score: float | None = None
    details: dict[str, Any] = field(default_factory=dict)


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
    """Deterministic explainable readiness score (0-100) with weights (35/20/20/15/10)."""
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
    """Identify explainable potential rejection risks."""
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


def run_deterministic_anomaly_checks(records: list[InvoiceRecord]) -> list[AnomalyFindingItem]:
    """Run deterministic billing and consistency checks."""
    findings: list[AnomalyFindingItem] = []
    seen_hashes: dict[str, str] = {}
    seen_invoices: dict[str, str] = {}
    patient_names: set[str] = set()

    for rec in records:
        if rec.file_hash in seen_hashes:
            findings.append(
                AnomalyFindingItem(
                    document_id=rec.document_id,
                    detector_type="deterministic",
                    anomaly_type="duplicate_file_hash",
                    severity="high",
                    description="Uploaded file has an identical SHA-256 hash to another document in this claim.",
                    details={"duplicate_of": seen_hashes[rec.file_hash]},
                )
            )
        else:
            seen_hashes[rec.file_hash] = rec.document_id

        if rec.invoice_number:
            inv_norm = rec.invoice_number.strip().upper()
            if inv_norm in seen_invoices:
                findings.append(
                    AnomalyFindingItem(
                        document_id=rec.document_id,
                        detector_type="deterministic",
                        anomaly_type="duplicate_invoice_number",
                        severity="high",
                        description=f"Duplicate invoice number '{inv_norm}' detected.",
                        details={"duplicate_of": seen_invoices[inv_norm]},
                    )
                )
            else:
                seen_invoices[inv_norm] = rec.document_id

        if rec.total_amount_inr is not None and rec.total_amount_inr < 0:
            findings.append(
                AnomalyFindingItem(
                    document_id=rec.document_id,
                    detector_type="deterministic",
                    anomaly_type="negative_amount",
                    severity="high",
                    description=f"Negative total amount ({rec.total_amount_inr}) detected.",
                )
            )

        if (
            rec.subtotal_inr is not None
            and rec.total_amount_inr is not None
            and rec.tax_inr is not None
        ):
            disc = rec.discount_inr or Decimal("0.00")
            expected = rec.subtotal_inr + rec.tax_inr - disc
            if abs(expected - rec.total_amount_inr) > Decimal("2.00"):
                findings.append(
                    AnomalyFindingItem(
                        document_id=rec.document_id,
                        detector_type="deterministic",
                        anomaly_type="invoice_total_mismatch",
                        severity="medium",
                        description=(
                            f"Invoice total ({rec.total_amount_inr}) differs from "
                            f"subtotal + tax - discount ({expected})."
                        ),
                    )
                )

        if rec.admission_date and rec.discharge_date and rec.discharge_date < rec.admission_date:
            findings.append(
                AnomalyFindingItem(
                    document_id=rec.document_id,
                    detector_type="deterministic",
                    anomaly_type="invalid_admission_discharge_dates",
                    severity="high",
                    description="Discharge date precedes admission date.",
                )
            )

        if rec.patient_name:
            patient_names.add(rec.patient_name.strip().lower())

        seen_lines: set[tuple[str, str]] = set()
        for li in rec.line_items:
            desc = str(li.get("description", "")).strip().lower()
            amt = str(li.get("amount_str", "")).strip()
            if desc and amt and (desc, amt) in seen_lines:
                findings.append(
                    AnomalyFindingItem(
                        document_id=rec.document_id,
                        detector_type="deterministic",
                        anomaly_type="repeated_line_item",
                        severity="medium",
                        description=f"Repeated line item '{desc}' with identical amount {amt} on invoice.",
                    )
                )
            seen_lines.add((desc, amt))

    if len(patient_names) > 1:
        findings.append(
            AnomalyFindingItem(
                document_id=None,
                detector_type="deterministic",
                anomaly_type="patient_name_inconsistency",
                severity="medium",
                description=f"Multiple distinct patient names found across claim documents: {sorted(patient_names)}",
            )
        )

    return findings


def run_ml_anomaly_checks(
    records: list[InvoiceRecord],
    reference_amounts: list[float] | None = None,
) -> list[AnomalyFindingItem]:
    """ML-assisted outlier & fuzzy duplicate detection using Isolation Forest + SequenceMatcher."""
    findings: list[AnomalyFindingItem] = []

    inv_list = [(r.document_id, r.invoice_number.strip().upper()) for r in records if r.invoice_number]
    for i in range(len(inv_list)):
        for j in range(i + 1, len(inv_list)):
            id1, n1 = inv_list[i]
            id2, n2 = inv_list[j]
            if n1 != n2:
                sim = SequenceMatcher(None, n1, n2).ratio()
                if sim >= 0.88:
                    findings.append(
                        AnomalyFindingItem(
                            document_id=id2,
                            detector_type="ml",
                            anomaly_type="fuzzy_duplicate_invoice",
                            severity="low",
                            score=round(sim, 4),
                            description=f"Invoice number '{n2}' is highly similar ({sim:.2f}) to '{n1}'.",
                            details={"matched_document_id": id1},
                        )
                    )

    amounts = [float(r.total_amount_inr) for r in records if r.total_amount_inr is not None]
    pool = (reference_amounts or []) + amounts
    if len(pool) >= 10 and amounts:
        X_train = np.array(pool, dtype=float).reshape(-1, 1)
        clf = IsolationForest(contamination=0.05, random_state=42)
        clf.fit(X_train)
        for rec in records:
            if rec.total_amount_inr is None:
                continue
            val = np.array([[float(rec.total_amount_inr)]], dtype=float)
            pred = int(clf.predict(val)[0])
            score = float(clf.decision_function(val)[0])
            if pred == -1:
                findings.append(
                    AnomalyFindingItem(
                        document_id=rec.document_id,
                        detector_type="ml",
                        anomaly_type="statistical_amount_outlier",
                        severity="low",
                        score=round(abs(score), 4),
                        description=f"Billed amount ₹{rec.total_amount_inr} flagged as a statistical outlier for human review.",
                    )
                )

    return findings
