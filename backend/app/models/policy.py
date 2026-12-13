from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, Date, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import GUID, JSONDict, TimestampMixin, UUIDMixin


class InsurancePolicy(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "insurance_policies"

    user_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    insurer_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    policy_number: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    plan_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    policy_type: Mapped[str] = mapped_column(
        String(32), default="individual", nullable=False
    )  # individual | family_floater
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    current_version_id: Mapped[str | None] = mapped_column(GUID(), nullable=True)

    versions: Mapped[list[PolicyVersion]] = relationship(
        back_populates="policy", cascade="all, delete-orphan"
    )
    members: Mapped[list[PolicyMember]] = relationship(
        back_populates="policy", cascade="all, delete-orphan"
    )


class PolicyVersion(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "policy_versions"

    policy_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("insurance_policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[str | None] = mapped_column(
        GUID(), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    effective_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    sum_insured_inr: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    remaining_sum_insured_inr: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    premium_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    copayment_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    deductible_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    room_rent_limit_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    room_rent_limit_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    icu_limit_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    pre_hosp_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    post_hosp_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opd_covered: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    opd_limit_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    daycare_covered: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    ambulance_limit_inr: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    restoration_benefit: Mapped[str | None] = mapped_column(String(255), nullable=True)
    no_claim_bonus_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    claim_submission_deadline_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    normalized_terms: Mapped[dict[str, Any]] = mapped_column(
        JSONDict(), default=dict, nullable=False
    )
    extraction_confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)

    policy: Mapped[InsurancePolicy] = relationship(back_populates="versions")
    clauses: Mapped[list[PolicyClause]] = relationship(
        back_populates="policy_version", cascade="all, delete-orphan"
    )
    rules: Mapped[list[PolicyRule]] = relationship(
        back_populates="policy_version", cascade="all, delete-orphan"
    )


class PolicyMember(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "policy_members"

    policy_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("insurance_policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    member_name: Mapped[str] = mapped_column(String(255), nullable=False)
    relationship_to_holder: Mapped[str] = mapped_column(String(64), nullable=False)
    age: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pre_existing_conditions: Mapped[list[str]] = mapped_column(
        JSONDict(), default=list, nullable=False
    )

    policy: Mapped[InsurancePolicy] = relationship(back_populates="members")


class PolicyClause(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "policy_clauses"

    policy_version_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    clause_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    clause_text: Mapped[str] = mapped_column(Text, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(4, 3), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONDict(), default=dict, nullable=False)

    policy_version: Mapped[PolicyVersion] = relationship(back_populates="clauses")


class PolicyRule(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "policy_rules"

    policy_version_id: Mapped[str] = mapped_column(
        GUID(), ForeignKey("policy_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_key: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    rule_category: Mapped[str] = mapped_column(String(64), nullable=False)
    rule_value: Mapped[dict[str, Any]] = mapped_column(JSONDict(), default=dict, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    policy_version: Mapped[PolicyVersion] = relationship(back_populates="rules")
