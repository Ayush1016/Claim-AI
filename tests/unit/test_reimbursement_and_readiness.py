from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.anomaly_detection.detector import InvoiceRecord, run_deterministic_anomaly_checks
from app.claim_engine.readiness import compute_claim_readiness
from app.claim_engine.risks import evaluate_rejection_risks
from app.rules_engine.reimbursement import (
    ClaimFinancialInput,
    PolicyRulesInput,
    calculate_reimbursement,
)


@pytest.mark.unit
def test_reimbursement_deductible_and_copay() -> None:
    pol = PolicyRulesInput(
        sum_insured_inr=Decimal("500000"),
        copayment_percent=Decimal("10"),
        deductible_inr=Decimal("5000"),
        deduction_order="deductible_first",
    )
    clm = ClaimFinancialInput(
        category="hospitalization_reimbursement",
        total_claimed_inr=Decimal("55000"),
        non_medical_expenses_inr=Decimal("0"),
    )
    res = calculate_reimbursement(pol, clm)
    assert res.is_indeterminate is False
    # 55000 - 5000 = 50000; 10% copay = 5000; net = 45000
    assert res.copayment_inr == Decimal("5000.00")
    assert res.estimated_reimbursement_inr == Decimal("45000.00")


@pytest.mark.unit
def test_reimbursement_proportionate_room_rent_deduction() -> None:
    pol = PolicyRulesInput(
        sum_insured_inr=Decimal("500000"),
        copayment_percent=Decimal("0"),
        room_rent_limit_type="percent_of_sum_insured",
        room_rent_limit_value=Decimal("1"),  # 5000/day allowed
    )
    clm = ClaimFinancialInput(
        category="hospitalization_reimbursement",
        total_claimed_inr=Decimal("100000"),
        room_rent_billed_per_day_inr=Decimal("10000"),  # double the limit -> 50% ratio
        room_rent_days=2,
    )
    res = calculate_reimbursement(pol, clm)
    assert res.estimated_reimbursement_inr == Decimal("50000.00")


@pytest.mark.unit
def test_reimbursement_indeterminate_when_terms_missing() -> None:
    pol = PolicyRulesInput(sum_insured_inr=None, copayment_percent=None)
    clm = ClaimFinancialInput(category="opd", total_claimed_inr=Decimal("3000"))
    res = calculate_reimbursement(pol, clm)
    assert res.is_indeterminate is True
    assert res.estimated_reimbursement_inr is None
    assert res.requires_human_review is True


@pytest.mark.unit
def test_reimbursement_expired_policy_and_opd_excluded() -> None:
    pol = PolicyRulesInput(
        sum_insured_inr=Decimal("300000"),
        copayment_percent=Decimal("0"),
        effective_from=date(2025, 1, 1),
        effective_to=date(2025, 12, 31),
    )
    clm = ClaimFinancialInput(
        category="hospitalization_reimbursement",
        total_claimed_inr=Decimal("20000"),
        treatment_date=date(2026, 2, 1),
    )
    res = calculate_reimbursement(pol, clm)
    assert res.estimated_reimbursement_inr == Decimal("0.00")
    assert res.requires_human_review is True


@pytest.mark.unit
def test_readiness_and_risk_indicators() -> None:
    readiness = compute_claim_readiness(
        category="hospitalization_reimbursement",
        uploaded_doc_types=["hospital_bill", "prescription"],
        consistency_checks_passed=1,
        consistency_checks_total=1,
        policy_missing_terms=[],
        has_policy_attached=True,
        financial_anomalies_count=0,
        unverified_fields_count=0,
    )
    assert 0 <= readiness.overall_score <= 100
    assert "discharge_summary" in readiness.missing_documents

    risks = evaluate_rejection_risks(
        missing_documents=readiness.missing_documents,
        treatment_date=date(2026, 5, 1),
        policy_effective_from=date(2026, 1, 1),
        policy_effective_to=date(2026, 12, 31),
        submission_deadline_days=15,
        discharge_date=date(2026, 1, 10),
        policy_missing_terms=[],
        anomalies_count=1,
        today=date(2026, 2, 15),
    )
    codes = {r.code for r in risks}
    assert "MISSING_DISCHARGE_SUMMARY" in codes
    assert "SUBMISSION_DEADLINE_EXCEEDED" in codes
    assert "BILLING_ANOMALY_DETECTED" in codes


@pytest.mark.unit
def test_deterministic_anomaly_checks() -> None:
    recs = [
        InvoiceRecord(
            document_id="d1",
            file_hash="abc",
            invoice_number="INV-1",
            patient_name="Asha",
            subtotal_inr=Decimal("1000"),
            tax_inr=Decimal("50"),
            total_amount_inr=Decimal("1500"),  # mismatch
        ),
        InvoiceRecord(
            document_id="d2",
            file_hash="abc",  # duplicate hash
            invoice_number="INV-1",  # duplicate invoice
            patient_name="Rohan",  # name mismatch
            total_amount_inr=Decimal("-100"),  # negative
        ),
    ]
    findings = run_deterministic_anomaly_checks(recs)
    types = {f.anomaly_type for f in findings}
    assert "duplicate_file_hash" in types
    assert "duplicate_invoice_number" in types
    assert "invoice_total_mismatch" in types
    assert "negative_amount" in types
    assert "patient_name_inconsistency" in types
