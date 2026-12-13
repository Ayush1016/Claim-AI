from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import GUID, JSONDict, TimestampMixin, UUIDMixin


class ClaimStatus(StrEnum):
    DRAFT = "DRAFT"
    DOCUMENTS_UPLOADED = "DOCUMENTS_UPLOADED"
    DOCUMENTS_PROCESSING = "DOCUMENTS_PROCESSING"
    DOCUMENTS_VALIDATED = "DOCUMENTS_VALIDATED"
    POLICY_ANALYZED = "POLICY_ANALYZED"
    ASSESSMENT_COMPLETED = "ASSESSMENT_COMPLETED"
    HUMAN_REVIEW_REQUIRED = "HUMAN_REVIEW_REQUIRED"
    READY_FOR_SUBMISSION = "READY_FOR_SUBMISSION"
    SUBMITTED_BY_USER = "SUBMITTED_BY_USER"
    EXTERNAL_STATUS_UPDATED = "EXTERNAL_STATUS_UPDATED"
    CLOSED = "CLOSED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class ClaimCategory(StrEnum):
    CASHLESS_HOSPITALIZATION = "cashless_hospitalization"
    HOSPITALIZATION_REIMBURSEMENT = "hospitalization_reimbursement"
    PRE_HOSPITALIZATION = "pre_hospitalization"
    POST_HOSPITALIZATION = "post_hospitalization"
    OPD = "opd"
    DIAGNOSTIC = "diagnostic"
    DAYCARE = "daycare"
    PHARMACY = "pharmacy"


class Claim(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "claims"

    user_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("insurance_policies.id", ondelete="SET NULL"), nullable=True, index=True
    )
    claim_reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(
        String(48), default=ClaimStatus.DRAFT.value, nullable=False, index=True
    )
    patient_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    hospital_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    diagnosis_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    treatment_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    admission_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    discharge_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    claimed_amount_inr: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), default=Decimal("0.00"), nullable=False
    )
    estimated_reimbursement_inr: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    readiness_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    external_status: Mapped[str | None] = mapped_column(String(120), nullable=True)
    submission_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONDict(), default=dict, nullable=False)

    claim_documents: Mapped[list[ClaimDocument]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    assessments: Mapped[list[ClaimAssessment]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    calculations: Mapped[list[ReimbursementCalculation]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    validation_results: Mapped[list[ValidationResult]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    risk_indicators: Mapped[list[RiskIndicator]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    anomaly_findings: Mapped[list[AnomalyFinding]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    review_tasks: Mapped[list[ReviewTask]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    appeals: Mapped[list[Appeal]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )


class ClaimDocument(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "claim_documents"

    claim_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_role: Mapped[str] = mapped_column(String(64), default="supporting", nullable=False)

    claim: Mapped[Claim] = relationship(back_populates="claim_documents")


class ClaimAssessment(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "claim_assessments"

    claim_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    eligibility_status: Mapped[str] = mapped_column(String(48), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    applicable_clauses: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONDict(), default=list, nullable=False
    )
    missing_information: Mapped[list[str]] = mapped_column(JSONDict(), default=list, nullable=False)
    uncertainties: Mapped[list[str]] = mapped_column(JSONDict(), default=list, nullable=False)
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    workflow_trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    claim: Mapped[Claim] = relationship(back_populates="assessments")
    versions: Mapped[list[ClaimAssessmentVersion]] = relationship(
        back_populates="assessment", cascade="all, delete-orphan"
    )


class ClaimAssessmentVersion(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "claim_assessment_versions"

    assessment_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("claim_assessments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSONDict(), default=dict, nullable=False)

    assessment: Mapped[ClaimAssessment] = relationship(back_populates="versions")


class ReimbursementCalculation(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "reimbursement_calculations"

    claim_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    total_claimed_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    potentially_covered_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    potentially_excluded_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    applicable_deductions_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    copayment_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    estimated_reimbursement_inr: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    is_indeterminate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    assumptions: Mapped[list[str]] = mapped_column(JSONDict(), default=list, nullable=False)
    missing_information: Mapped[list[str]] = mapped_column(JSONDict(), default=list, nullable=False)
    policy_references: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONDict(), default=list, nullable=False
    )

    claim: Mapped[Claim] = relationship(back_populates="calculations")
    line_items: Mapped[list[ReimbursementLineItem]] = relationship(
        back_populates="calculation", cascade="all, delete-orphan"
    )


class ReimbursementLineItem(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "reimbursement_line_items"

    calculation_id: Mapped[str] = mapped_column(
        GUID(),
        ForeignKey("reimbursement_calculations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    amount_inr: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    rule_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    calculation: Mapped[ReimbursementCalculation] = relationship(back_populates="line_items")


class ValidationResult(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "validation_results"

    claim_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    check_name: Mapped[str] = mapped_column(String(120), nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), default="info", nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSONDict(), default=dict, nullable=False)

    claim: Mapped[Claim] = relationship(back_populates="validation_results")


class RiskIndicator(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "risk_indicators"

    claim_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence: Mapped[str] = mapped_column(Text, nullable=False)
    policy_clause: Mapped[str | None] = mapped_column(Text, nullable=True)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    limitations: Mapped[str | None] = mapped_column(Text, nullable=True)

    claim: Mapped[Claim] = relationship(back_populates="risk_indicators")


class AnomalyFinding(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "anomaly_findings"

    claim_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    detector_type: Mapped[str] = mapped_column(String(32), nullable=False)  # deterministic | ml
    anomaly_type: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[Decimal | None] = mapped_column(Numeric(6, 4), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSONDict(), default=dict, nullable=False)

    claim: Mapped[Claim] = relationship(back_populates="anomaly_findings")


class ReviewTask(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "review_tasks"

    claim_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    assigned_reviewer_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(16), default="normal", nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)

    claim: Mapped[Claim] = relationship(back_populates="review_tasks")
    decisions: Mapped[list[ReviewDecision]] = relationship(
        back_populates="review_task", cascade="all, delete-orphan"
    )


class ReviewDecision(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "review_decisions"

    review_task_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("review_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reviewer_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    outcome: Mapped[str] = mapped_column(String(48), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    requested_documents: Mapped[list[str]] = mapped_column(JSONDict(), default=list, nullable=False)

    review_task: Mapped[ReviewTask] = relationship(back_populates="decisions")


class Appeal(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "appeals"

    claim_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("claims.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rejection_document_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    stated_rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    rejected_amount_inr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    appeal_letter_text: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_checklist: Mapped[list[str]] = mapped_column(JSONDict(), default=list, nullable=False)
    policy_clauses: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONDict(), default=list, nullable=False
    )
    appeal_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    claim: Mapped[Claim] = relationship(back_populates="appeals")
