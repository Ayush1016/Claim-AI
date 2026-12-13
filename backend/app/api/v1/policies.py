from __future__ import annotations

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import assert_owner_or_privileged, get_current_user, record_audit_log
from app.core.database import get_db
from app.models.document import DocumentChunk
from app.models.policy import InsurancePolicy, PolicyClause, PolicyVersion
from app.models.user import User
from app.rag.policy_parser import parse_policy_document
from app.services.document_service import ingest_and_process_document

router = APIRouter(prefix="/policies", tags=["Policies"])


class PolicyCompareRequest(BaseModel):
    policy_ids: list[str]


def _serialize_version(v: PolicyVersion | None) -> dict | None:
    if not v:
        return None
    return {
        "id": v.id,
        "version_number": v.version_number,
        "effective_from": v.effective_from,
        "effective_to": v.effective_to,
        "sum_insured_inr": float(v.sum_insured_inr) if v.sum_insured_inr is not None else None,
        "remaining_sum_insured_inr": (
            float(v.remaining_sum_insured_inr) if v.remaining_sum_insured_inr is not None else None
        ),
        "premium_inr": float(v.premium_inr) if v.premium_inr is not None else None,
        "copayment_percent": (
            float(v.copayment_percent) if v.copayment_percent is not None else None
        ),
        "deductible_inr": float(v.deductible_inr) if v.deductible_inr is not None else None,
        "room_rent_limit_type": v.room_rent_limit_type,
        "room_rent_limit_value": (
            float(v.room_rent_limit_value) if v.room_rent_limit_value is not None else None
        ),
        "icu_limit_value": float(v.icu_limit_value) if v.icu_limit_value is not None else None,
        "pre_hosp_days": v.pre_hosp_days,
        "post_hosp_days": v.post_hosp_days,
        "opd_covered": v.opd_covered,
        "opd_limit_inr": float(v.opd_limit_inr) if v.opd_limit_inr is not None else None,
        "daycare_covered": v.daycare_covered,
        "ambulance_limit_inr": (
            float(v.ambulance_limit_inr) if v.ambulance_limit_inr is not None else None
        ),
        "no_claim_bonus_percent": (
            float(v.no_claim_bonus_percent) if v.no_claim_bonus_percent is not None else None
        ),
        "claim_submission_deadline_days": v.claim_submission_deadline_days,
        "normalized_terms": v.normalized_terms,
        "extraction_confidence": (
            float(v.extraction_confidence) if v.extraction_confidence is not None else None
        ),
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_policy(
    file: UploadFile = File(...),
    insurer_name: str | None = Form(default=None),
    policy_number: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = await file.read()
    version_id = str(uuid.uuid4())
    try:
        doc, parse_res, _ = ingest_and_process_document(
            db,
            user_id=current_user.id,
            filename=file.filename or "policy.pdf",
            data=data,
            policy_version_id=None,
            document_type_override="policy_schedule",
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    parsed = parse_policy_document(parse_res)

    pol = InsurancePolicy(
        user_id=current_user.id,
        insurer_name=insurer_name or parsed.insurer_name or "Unknown Insurer",
        policy_number=policy_number or parsed.policy_number or f"POL-{doc.id[:8].upper()}",
        plan_name=parsed.plan_name,
        policy_type=parsed.policy_type,
        current_version_id=version_id,
    )
    db.add(pol)
    db.flush()

    ver = PolicyVersion(
        id=version_id,
        policy_id=pol.id,
        document_id=doc.id,
        version_number=1,
        effective_from=parsed.effective_from,
        effective_to=parsed.effective_to,
        sum_insured_inr=parsed.sum_insured_inr,
        remaining_sum_insured_inr=parsed.sum_insured_inr,
        premium_inr=parsed.premium_inr,
        copayment_percent=parsed.copayment_percent,
        deductible_inr=parsed.deductible_inr,
        room_rent_limit_type=parsed.room_rent_limit_type,
        room_rent_limit_value=parsed.room_rent_limit_value,
        icu_limit_value=parsed.icu_limit_value,
        pre_hosp_days=parsed.pre_hosp_days,
        post_hosp_days=parsed.post_hosp_days,
        opd_covered=parsed.opd_covered,
        opd_limit_inr=parsed.opd_limit_inr,
        daycare_covered=parsed.daycare_covered,
        ambulance_limit_inr=parsed.ambulance_limit_inr,
        no_claim_bonus_percent=parsed.no_claim_bonus_percent,
        claim_submission_deadline_days=parsed.claim_submission_deadline_days,
        normalized_terms=parsed.normalized_terms,
        extraction_confidence=Decimal(str(parsed.extraction_confidence)),
    )
    db.add(ver)
    db.flush()

    # Link document chunks to this policy_version_id
    db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).update(
        {"policy_version_id": ver.id}
    )

    for cl in parsed.clauses:
        db.add(
            PolicyClause(
                policy_version_id=ver.id,
                clause_type=cl.clause_type,
                title=cl.title,
                clause_text=cl.clause_text,
                page_number=cl.page_number,
                source_excerpt=cl.source_excerpt,
                confidence=Decimal(str(cl.confidence)),
            )
        )

    db.commit()
    record_audit_log(
        db,
        user_id=current_user.id,
        action="policy.upload",
        resource_type="insurance_policy",
        resource_id=pol.id,
    )
    return {
        "id": pol.id,
        "insurer_name": pol.insurer_name,
        "policy_number": pol.policy_number,
        "plan_name": pol.plan_name,
        "policy_type": pol.policy_type,
        "document_id": doc.id,
        "current_version": _serialize_version(ver),
    }


@router.get("")
def list_policies(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    policies = (
        db.query(InsurancePolicy)
        .filter(InsurancePolicy.user_id == current_user.id)
        .order_by(InsurancePolicy.created_at.desc())
        .all()
    )
    out = []
    for p in policies:
        ver = (
            db.query(PolicyVersion).filter(PolicyVersion.id == p.current_version_id).first()
            if p.current_version_id
            else None
        )
        out.append(
            {
                "id": p.id,
                "insurer_name": p.insurer_name,
                "policy_number": p.policy_number,
                "plan_name": p.plan_name,
                "policy_type": p.policy_type,
                "status": p.status,
                "created_at": p.created_at,
                "current_version": _serialize_version(ver),
            }
        )
    return out


@router.get("/{policy_id}")
def get_policy(
    policy_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pol = db.query(InsurancePolicy).filter(InsurancePolicy.id == policy_id).first()
    if not pol:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
    assert_owner_or_privileged(pol.user_id, current_user, allow_reviewer=True)

    ver = (
        db.query(PolicyVersion).filter(PolicyVersion.id == pol.current_version_id).first()
        if pol.current_version_id
        else None
    )
    clauses = (
        db.query(PolicyClause).filter(PolicyClause.policy_version_id == ver.id).all() if ver else []
    )
    return {
        "id": pol.id,
        "insurer_name": pol.insurer_name,
        "policy_number": pol.policy_number,
        "plan_name": pol.plan_name,
        "policy_type": pol.policy_type,
        "status": pol.status,
        "current_version": _serialize_version(ver),
        "clauses": [
            {
                "id": c.id,
                "clause_type": c.clause_type,
                "title": c.title,
                "clause_text": c.clause_text,
                "page_number": c.page_number,
                "source_excerpt": c.source_excerpt,
            }
            for c in clauses
        ],
    }


@router.post("/compare")
def compare_policies(
    payload: PolicyCompareRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if len(payload.policy_ids) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Select at least 2 policies to compare",
        )
    items = []
    for pid in payload.policy_ids:
        pol = db.query(InsurancePolicy).filter(InsurancePolicy.id == pid).first()
        if not pol:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Policy {pid} not found")
        assert_owner_or_privileged(pol.user_id, current_user)
        ver = (
            db.query(PolicyVersion).filter(PolicyVersion.id == pol.current_version_id).first()
            if pol.current_version_id
            else None
        )
        items.append(
            {
                "policy_id": pol.id,
                "insurer_name": pol.insurer_name,
                "policy_number": pol.policy_number,
                "policy_type": pol.policy_type,
                "terms": _serialize_version(ver),
            }
        )

    return {
        "policies": items,
        "comparison_note": (
            "Comparison is based strictly on extracted policy terms. Missing fields are marked null/unknown "
            "and should be verified against official policy wordings before making purchasing decisions."
        ),
    }
