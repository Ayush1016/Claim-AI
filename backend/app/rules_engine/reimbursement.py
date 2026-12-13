from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal


def _q(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class PolicyRulesInput:
    sum_insured_inr: Decimal | None = None
    remaining_sum_insured_inr: Decimal | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    copayment_percent: Decimal | None = None
    deductible_inr: Decimal = Decimal("0.00")
    room_rent_limit_type: str | None = None  # percent_of_sum_insured | fixed_per_day | None
    room_rent_limit_value: Decimal | None = None
    pre_hosp_days: int | None = None
    post_hosp_days: int | None = None
    opd_covered: bool | None = None
    opd_limit_inr: Decimal | None = None
    daycare_covered: bool | None = None
    disease_sublimit_inr: Decimal | None = None
    waiting_period_applicable: bool = False
    is_excluded_procedure: bool = False
    deduction_order: Literal["deductible_first", "copay_first"] = "deductible_first"


@dataclass
class ClaimFinancialInput:
    category: str
    total_claimed_inr: Decimal
    non_medical_expenses_inr: Decimal = Decimal("0.00")
    room_rent_billed_per_day_inr: Decimal | None = None
    room_rent_days: int = 0
    treatment_date: date | None = None
    admission_date: date | None = None
    discharge_date: date | None = None


@dataclass
class CalculationStep:
    step_order: int
    label: str
    amount_inr: Decimal
    rule_reference: str
    notes: str = ""


@dataclass
class ReimbursementResult:
    total_claimed_inr: Decimal
    potentially_covered_inr: Decimal
    potentially_excluded_inr: Decimal
    applicable_deductions_inr: Decimal
    copayment_inr: Decimal
    estimated_reimbursement_inr: Decimal | None
    is_indeterminate: bool
    line_items: list[CalculationStep] = field(default_factory=list)
    policy_references: list[dict[str, str]] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    assumptions: list[str] = field(default_factory=list)
    requires_human_review: bool = False


def calculate_reimbursement(
    policy: PolicyRulesInput,
    claim: ClaimFinancialInput,
) -> ReimbursementResult:
    """Deterministic Python Decimal reimbursement engine. Never uses an LLM for arithmetic."""
    total_claimed = _q(max(Decimal("0.00"), claim.total_claimed_inr))
    steps: list[CalculationStep] = []
    missing: list[str] = []
    assumptions: list[str] = []
    refs: list[dict[str, str]] = []
    step_num = 1

    steps.append(
        CalculationStep(
            step_order=step_num,
            label="Total Claimed Amount",
            amount_inr=total_claimed,
            rule_reference="Claim Input",
        )
    )
    step_num += 1

    # Check critical missing terms
    if policy.sum_insured_inr is None and policy.remaining_sum_insured_inr is None:
        missing.append("Sum insured / remaining coverage limit is not available in policy terms.")
    if policy.copayment_percent is None:
        missing.append("Co-payment percentage is unknown.")

    # Check policy validity on treatment date
    check_date = claim.treatment_date or claim.admission_date
    if check_date and policy.effective_from and policy.effective_to:
        if not (policy.effective_from <= check_date <= policy.effective_to):
            return ReimbursementResult(
                total_claimed_inr=total_claimed,
                potentially_covered_inr=Decimal("0.00"),
                potentially_excluded_inr=total_claimed,
                applicable_deductions_inr=Decimal("0.00"),
                copayment_inr=Decimal("0.00"),
                estimated_reimbursement_inr=Decimal("0.00"),
                is_indeterminate=False,
                line_items=steps
                + [
                    CalculationStep(
                        step_order=step_num,
                        label="Policy Expired / Outside Validity Period",
                        amount_inr=Decimal("0.00"),
                        rule_reference="Policy Period",
                        notes=f"Treatment date {check_date} outside {policy.effective_from} to {policy.effective_to}",
                    )
                ],
                policy_references=[{"clause": "Policy Period", "detail": "Treatment outside active policy dates"}],
                requires_human_review=True,
            )

    if policy.is_excluded_procedure or policy.waiting_period_applicable:
        reason = (
            "Procedure flagged as potentially excluded"
            if policy.is_excluded_procedure
            else "Waiting period potentially applicable"
        )
        return ReimbursementResult(
            total_claimed_inr=total_claimed,
            potentially_covered_inr=Decimal("0.00"),
            potentially_excluded_inr=total_claimed,
            applicable_deductions_inr=Decimal("0.00"),
            copayment_inr=Decimal("0.00"),
            estimated_reimbursement_inr=Decimal("0.00"),
            is_indeterminate=False,
            line_items=steps
            + [
                CalculationStep(
                    step_order=step_num,
                    label=reason,
                    amount_inr=Decimal("0.00"),
                    rule_reference="Exclusions / Waiting Period",
                )
            ],
            policy_references=[{"clause": "Exclusions / Waiting Period", "detail": reason}],
            requires_human_review=True,
        )

    # Category-specific coverage checks
    if claim.category == "opd" and policy.opd_covered is False:
        return ReimbursementResult(
            total_claimed_inr=total_claimed,
            potentially_covered_inr=Decimal("0.00"),
            potentially_excluded_inr=total_claimed,
            applicable_deductions_inr=Decimal("0.00"),
            copayment_inr=Decimal("0.00"),
            estimated_reimbursement_inr=Decimal("0.00"),
            is_indeterminate=False,
            line_items=steps
            + [
                CalculationStep(
                    step_order=step_num,
                    label="OPD Not Covered Under Policy",
                    amount_inr=Decimal("0.00"),
                    rule_reference="OPD Benefit",
                )
            ],
            requires_human_review=False,
        )

    if claim.category == "daycare" and policy.daycare_covered is False:
        return ReimbursementResult(
            total_claimed_inr=total_claimed,
            potentially_covered_inr=Decimal("0.00"),
            potentially_excluded_inr=total_claimed,
            applicable_deductions_inr=Decimal("0.00"),
            copayment_inr=Decimal("0.00"),
            estimated_reimbursement_inr=Decimal("0.00"),
            is_indeterminate=False,
            line_items=steps
            + [
                CalculationStep(
                    step_order=step_num,
                    label="Daycare Procedures Not Covered",
                    amount_inr=Decimal("0.00"),
                    rule_reference="Daycare Coverage",
                )
            ],
            requires_human_review=False,
        )

    # If critical policy terms are missing, return indeterminate rather than inventing an exact figure
    if missing:
        return ReimbursementResult(
            total_claimed_inr=total_claimed,
            potentially_covered_inr=total_claimed,
            potentially_excluded_inr=Decimal("0.00"),
            applicable_deductions_inr=Decimal("0.00"),
            copayment_inr=Decimal("0.00"),
            estimated_reimbursement_inr=None,
            is_indeterminate=True,
            line_items=steps,
            missing_information=missing,
            assumptions=["Critical policy limits are unknown; exact estimate withheld."],
            requires_human_review=True,
        )

    # 1. Non-medical expenses exclusion
    non_med = _q(min(total_claimed, max(Decimal("0.00"), claim.non_medical_expenses_inr)))
    eligible = _q(total_claimed - non_med)
    excluded = non_med
    if non_med > 0:
        steps.append(
            CalculationStep(
                step_order=step_num,
                label="Less: Non-Medical Expenses",
                amount_inr=-non_med,
                rule_reference="Standard Non-Medical Exclusions",
            )
        )
        step_num += 1

    # 2. Room rent capping & proportionate deduction
    deductions = Decimal("0.00")
    if (
        claim.room_rent_billed_per_day_inr
        and claim.room_rent_days > 0
        and policy.room_rent_limit_value is not None
        and policy.sum_insured_inr is not None
    ):
        if policy.room_rent_limit_type == "percent_of_sum_insured":
            allowed_per_day = _q(policy.sum_insured_inr * (policy.room_rent_limit_value / Decimal("100")))
        else:
            allowed_per_day = _q(policy.room_rent_limit_value)

        if claim.room_rent_billed_per_day_inr > allowed_per_day and allowed_per_day > 0:
            ratio = allowed_per_day / claim.room_rent_billed_per_day_inr
            prop_eligible = _q(eligible * ratio)
            prop_deduction = _q(eligible - prop_eligible)
            eligible = prop_eligible
            deductions += prop_deduction
            refs.append(
                {
                    "clause": "Room Rent Limit & Proportionate Deduction",
                    "detail": f"Allowed ₹{allowed_per_day}/day vs billed ₹{claim.room_rent_billed_per_day_inr}/day",
                }
            )
            steps.append(
                CalculationStep(
                    step_order=step_num,
                    label="Less: Proportionate Room Rent Deduction",
                    amount_inr=-prop_deduction,
                    rule_reference="Room Rent Cap",
                    notes=f"Ratio {ratio.quantize(Decimal('0.0001'))}",
                )
            )
            step_num += 1

    # 3. Disease / OPD sublimit
    if claim.category == "opd" and policy.opd_limit_inr is not None and eligible > policy.opd_limit_inr:
        sub_cut = _q(eligible - policy.opd_limit_inr)
        eligible = _q(policy.opd_limit_inr)
        deductions += sub_cut
        steps.append(
            CalculationStep(
                step_order=step_num,
                label="Less: OPD Sublimit Cap",
                amount_inr=-sub_cut,
                rule_reference="OPD Limit",
            )
        )
        step_num += 1

    if policy.disease_sublimit_inr is not None and eligible > policy.disease_sublimit_inr:
        sub_cut = _q(eligible - policy.disease_sublimit_inr)
        eligible = _q(policy.disease_sublimit_inr)
        deductions += sub_cut
        steps.append(
            CalculationStep(
                step_order=step_num,
                label="Less: Disease-Specific Sublimit",
                amount_inr=-sub_cut,
                rule_reference="Disease Sublimit",
            )
        )
        step_num += 1

    # 4. Deductible & Co-payment (configurable order)
    copay_pct = policy.copayment_percent or Decimal("0.00")
    deductible = _q(max(Decimal("0.00"), policy.deductible_inr))
    copay_amount = Decimal("0.00")

    if policy.deduction_order == "deductible_first":
        applied_ded = _q(min(eligible, deductible))
        eligible = _q(eligible - applied_ded)
        deductions += applied_ded
        if applied_ded > 0:
            steps.append(
                CalculationStep(
                    step_order=step_num,
                    label="Less: Policy Deductible",
                    amount_inr=-applied_ded,
                    rule_reference="Deductible",
                )
            )
            step_num += 1

        copay_amount = _q(eligible * (copay_pct / Decimal("100")))
        eligible = _q(eligible - copay_amount)
        if copay_amount > 0:
            steps.append(
                CalculationStep(
                    step_order=step_num,
                    label=f"Less: Co-payment ({copay_pct}%)",
                    amount_inr=-copay_amount,
                    rule_reference="Co-payment",
                )
            )
            step_num += 1
    else:
        copay_amount = _q(eligible * (copay_pct / Decimal("100")))
        eligible = _q(eligible - copay_amount)
        if copay_amount > 0:
            steps.append(
                CalculationStep(
                    step_order=step_num,
                    label=f"Less: Co-payment ({copay_pct}%)",
                    amount_inr=-copay_amount,
                    rule_reference="Co-payment",
                )
            )
            step_num += 1
        applied_ded = _q(min(eligible, deductible))
        eligible = _q(eligible - applied_ded)
        deductions += applied_ded
        if applied_ded > 0:
            steps.append(
                CalculationStep(
                    step_order=step_num,
                    label="Less: Policy Deductible",
                    amount_inr=-applied_ded,
                    rule_reference="Deductible",
                )
            )
            step_num += 1

    # 5. Sum insured / remaining sum insured cap
    cap = policy.remaining_sum_insured_inr if policy.remaining_sum_insured_inr is not None else policy.sum_insured_inr
    if cap is not None and eligible > cap:
        si_cut = _q(eligible - cap)
        eligible = _q(cap)
        deductions += si_cut
        steps.append(
            CalculationStep(
                step_order=step_num,
                label="Capped at Remaining Sum Insured",
                amount_inr=-si_cut,
                rule_reference="Sum Insured Limit",
            )
        )
        step_num += 1

    steps.append(
        CalculationStep(
            step_order=step_num,
            label="Estimated Eligible Reimbursement",
            amount_inr=eligible,
            rule_reference="Final Deterministic Calculation",
        )
    )

    assumptions.append(
        f"Calculated using deduction order '{policy.deduction_order}'. Insurer/TPA final adjudication may vary."
    )

    return ReimbursementResult(
        total_claimed_inr=total_claimed,
        potentially_covered_inr=_q(total_claimed - excluded),
        potentially_excluded_inr=excluded,
        applicable_deductions_inr=_q(deductions),
        copayment_inr=copay_amount,
        estimated_reimbursement_inr=eligible,
        is_indeterminate=False,
        line_items=steps,
        policy_references=refs,
        missing_information=missing,
        assumptions=assumptions,
        requires_human_review=False,
    )
