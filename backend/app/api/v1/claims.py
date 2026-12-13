from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import (
    assert_owner_or_privileged,
    get_current_user,
    record_audit_log,
    require_roles,
)
from app.core.database import get_db
from app.core.security import UserRole
from app.models.claim import (
    AnomalyFinding,
    Claim,
    ClaimAssessment,
    ClaimCategory,
    ClaimDocument,
    ClaimStatus,
    ReimbursementCalculation,
    ReimbursementLineItem,
    ReviewDecision,
    ReviewTask,
    RiskIndicator,
)
from app.models.document import Document
from app.models.ops import BackgroundJob
from app.models.policy import InsurancePolicy
from app.models.user import User
from app.services.reports import build_claim_assessment_pdf
from app.workers.tasks import run_claim_assessment_task
from app.workflows.claim_graph import run_claim_workflow

router = APIRouter(prefix="/claims", tags=["Claims"])


class ClaimCreateRequest(BaseModel):
    policy_id: str | None = None
    category: ClaimCategory = ClaimCategory.HOSPITALIZATION_REIMBURSEMENT
    patient_name: str | None = None
    hospital_name: str | None = None
    diagnosis_summary: str | None = None
    treatment_date: date | None = None
    admission_date: date | None = None
    discharge_date: date | None = None
    claimed_amount_inr: Decimal = Field(default=Decimal("0.00"), ge=0)
    submission_deadline: date | None = None


class AttachDocumentRequest(BaseModel):
    document_id: str
    document_role: str = "supporting"


class AssessClaimRequest(BaseModel):
    claim_id: str


class ExternalStatusRequest(BaseModel):
    external_status: str
    status: ClaimStatus = ClaimStatus.EXTERNAL_STATUS_UPDATED


class ReviewDecisionRequest(BaseModel):
    outcome: str = Field(pattern="^(approved_internal|needs_documents|rejected_internal|escalated)$")
    notes: str = Field(min_length=3, max_length=2000)
    requested_documents: list[str] = Field(default_factory=list)


def _serialize_claim(c: Claim) -> dict:
    return {
        "id": c.id,
        "claim_reference": c.claim_reference,
        "policy_id": c.policy_id,
        "category": c.category,
        "status": c.status,
        "patient_name": c.patient_name,
        "hospital_name": c.hospital_name,
        "diagnosis_summary": c.diagnosis_summary,
        "treatment_date": c.treatment_date,
        "admission_date": c.admission_date,
        "discharge_date": c.discharge_date,
        "claimed_amount_inr": float(c.claimed_amount_inr),
        "estimated_reimbursement_inr": (
            float(c.estimated_reimbursement_inr)
            if c.estimated_reimbursement_inr is not None
            else None
        ),
        "readiness_score": c.readiness_score,
        "external_status": c.external_status,
        "submission_deadline": c.submission_deadline,
        "metadata_json": c.metadata_json or {},
        "created_at": c.created_at,
        "updated_at": c.updated_at,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_claim(
    payload: ClaimCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.policy_id:
        pol = db.query(InsurancePolicy).filter(InsurancePolicy.id == payload.policy_id).first()
        if not pol:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Policy not found")
        assert_owner_or_privileged(pol.user_id, current_user)

    claim = Claim(
        user_id=current_user.id,
        policy_id=payload.policy_id,
        claim_reference=f"CLM-{uuid.uuid4().hex[:8].upper()}",
        category=payload.category.value,
        status=ClaimStatus.DRAFT.value,
        patient_name=payload.patient_name,
        hospital_name=payload.hospital_name,
        diagnosis_summary=payload.diagnosis_summary,
        treatment_date=payload.treatment_date,
        admission_date=payload.admission_date,
        discharge_date=payload.discharge_date,
        claimed_amount_inr=payload.claimed_amount_inr,
        submission_deadline=payload.submission_deadline,
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)
    return _serialize_claim(claim)


@router.get("")
def list_claims(
    status_filter: str | None = Query(default=None, alias="status"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Claim)
    if current_user.role == UserRole.POLICYHOLDER.value:
        q = q.filter(Claim.user_id == current_user.id)
    if status_filter:
        q = q.filter(Claim.status == status_filter)
    claims = q.order_by(Claim.created_at.desc()).offset(skip).limit(limit).all()
    return [_serialize_claim(c) for c in claims]


@router.get("/reviews")
def list_review_tasks(
    _: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    tasks = db.query(ReviewTask).order_by(ReviewTask.created_at.desc()).all()
    out = []
    for t in tasks:
        c = db.query(Claim).filter(Claim.id == t.claim_id).first()
        out.append(
            {
                "id": t.id,
                "claim_id": t.claim_id,
                "claim_reference": c.claim_reference if c else None,
                "status": t.status,
                "priority": t.priority,
                "reason": t.reason,
                "created_at": t.created_at,
            }
        )
    return out


@router.post("/reviews/{task_id}/decision")
def submit_review_decision(
    task_id: str,
    payload: ReviewDecisionRequest,
    reviewer: User = Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    task = db.query(ReviewTask).filter(ReviewTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review task not found")

    claim = db.query(Claim).filter(Claim.id == task.claim_id).first()
    if claim and claim.user_id == reviewer.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conflict of interest: reviewers cannot adjudicate their own personal claims",
        )

    decision = ReviewDecision(
        review_task_id=task.id,
        reviewer_id=reviewer.id,
        outcome=payload.outcome,
        notes=payload.notes,
        requested_documents=payload.requested_documents,
    )
    task.status = "completed"
    task.assigned_reviewer_id = reviewer.id
    db.add(decision)

    if claim and payload.outcome == "approved_internal":
        claim.status = ClaimStatus.READY_FOR_SUBMISSION.value

    db.commit()
    record_audit_log(
        db,
        user_id=reviewer.id,
        action="claim.review_decision",
        resource_type="review_task",
        resource_id=task.id,
        details={"outcome": payload.outcome},
    )
    return {
        "task_id": task.id,
        "status": task.status,
        "outcome": payload.outcome,
        "disclaimer": "Internal reviewer outcome only, not an official insurer approval.",
    }


@router.get("/{claim_id}")
def get_claim(
    claim_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")
    assert_owner_or_privileged(claim.user_id, current_user, allow_reviewer=True)

    c_docs = db.query(ClaimDocument).filter(ClaimDocument.claim_id == claim.id).all()
    doc_ids = [cd.document_id for cd in c_docs]
    docs = db.query(Document).filter(Document.id.in_(doc_ids)).all() if doc_ids else []
    assessment = (
        db.query(ClaimAssessment)
        .filter(ClaimAssessment.claim_id == claim.id)
        .order_by(ClaimAssessment.created_at.desc())
        .first()
    )
    calc = (
        db.query(ReimbursementCalculation)
        .filter(ReimbursementCalculation.claim_id == claim.id)
        .order_by(ReimbursementCalculation.created_at.desc())
        .first()
    )
    line_items = (
        db.query(ReimbursementLineItem)
        .filter(ReimbursementLineItem.calculation_id == calc.id)
        .order_by(ReimbursementLineItem.step_order.asc())
        .all()
        if calc
        else []
    )
    risks = db.query(RiskIndicator).filter(RiskIndicator.claim_id == claim.id).all()
    anomalies = db.query(AnomalyFinding).filter(AnomalyFinding.claim_id == claim.id).all()

    return {
        **_serialize_claim(claim),
        "documents": [
            {
                "id": d.id,
                "original_filename": d.original_filename,
                "document_type": d.document_type,
                "ocr_confidence": float(d.ocr_confidence) if d.ocr_confidence is not None else None,
            }
            for d in docs
        ],
        "assessment": (
            {
                "id": assessment.id,
                "eligibility_status": assessment.eligibility_status,
                "summary": assessment.summary,
                "applicable_clauses": assessment.applicable_clauses,
                "missing_information": assessment.missing_information,
                "uncertainties": assessment.uncertainties,
                "requires_human_review": assessment.requires_human_review,
                "workflow_trace_id": assessment.workflow_trace_id,
            }
            if assessment
            else None
        ),
        "calculation": (
            {
                "total_claimed_inr": float(calc.total_claimed_inr),
                "potentially_covered_inr": float(calc.potentially_covered_inr),
                "potentially_excluded_inr": float(calc.potentially_excluded_inr),
                "applicable_deductions_inr": float(calc.applicable_deductions_inr),
                "copayment_inr": float(calc.copayment_inr),
                "estimated_reimbursement_inr": (
                    float(calc.estimated_reimbursement_inr)
                    if calc.estimated_reimbursement_inr is not None
                    else None
                ),
                "is_indeterminate": calc.is_indeterminate,
                "assumptions": calc.assumptions,
                "missing_information": calc.missing_information,
                "line_items": [
                    {
                        "step_order": li.step_order,
                        "label": li.label,
                        "amount_inr": float(li.amount_inr),
                        "rule_reference": li.rule_reference,
                        "notes": li.notes,
                    }
                    for li in line_items
                ],
            }
            if calc
            else None
        ),
        "risk_indicators": [
            {
                "id": r.id,
                "code": r.code,
                "severity": r.severity,
                "reason": r.reason,
                "supporting_evidence": r.supporting_evidence,
                "policy_clause": r.policy_clause,
                "recommended_action": r.recommended_action,
                "limitations": r.limitations,
            }
            for r in risks
        ],
        "anomalies": [
            {
                "id": a.id,
                "detector_type": a.detector_type,
                "anomaly_type": a.anomaly_type,
                "severity": a.severity,
                "description": a.description,
                "score": float(a.score) if a.score is not None else None,
            }
            for a in anomalies
        ],
    }


@router.post("/{claim_id}/documents")
def attach_document_to_claim(
    claim_id: str,
    payload: AttachDocumentRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")
    assert_owner_or_privileged(claim.user_id, current_user)

    doc = db.query(Document).filter(Document.id == payload.document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    assert_owner_or_privileged(doc.user_id, current_user)

    existing = (
        db.query(ClaimDocument)
        .filter(ClaimDocument.claim_id == claim.id, ClaimDocument.document_id == doc.id)
        .first()
    )
    if not existing:
        db.add(
            ClaimDocument(
                claim_id=claim.id,
                document_id=doc.id,
                document_role=payload.document_role,
            )
        )
    if claim.status == ClaimStatus.DRAFT.value:
        claim.status = ClaimStatus.DOCUMENTS_UPLOADED.value
    db.commit()
    return {"status": "attached", "claim_id": claim.id, "document_id": doc.id}


@router.post("/assess")
def assess_claim_endpoint(
    payload: AssessClaimRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = db.query(Claim).filter(Claim.id == payload.claim_id).first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")
    assert_owner_or_privileged(claim.user_id, current_user)

    state = run_claim_workflow(db, claim_id=claim.id, user_id=claim.user_id)
    return {
        "claim_id": claim.id,
        "trace_id": state.get("trace_id"),
        "eligibility_status": state.get("eligibility_status"),
        "readiness_score": state.get("readiness", {}).get("overall_score"),
        "requires_human_review": state.get("requires_human_review"),
        "summary": state.get("assessment_summary"),
    }


@router.post("/{claim_id}/assess-async", status_code=status.HTTP_202_ACCEPTED)
def assess_claim_async_endpoint(
    claim_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")
    assert_owner_or_privileged(claim.user_id, current_user)

    job = BackgroundJob(
        user_id=claim.user_id,
        job_type="claim_assessment",
        status="queued",
        progress_percent=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    async_res = run_claim_assessment_task.delay(job.id, claim.id, claim.user_id)
    job.celery_task_id = async_res.id
    db.commit()
    return {
        "job_id": job.id,
        "celery_task_id": async_res.id,
        "claim_id": claim.id,
        "status": "queued",
    }


@router.get("/{claim_id}/report/pdf")
def download_claim_report_pdf(
    claim_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")
    assert_owner_or_privileged(claim.user_id, current_user, allow_reviewer=True)

    assessment = (
        db.query(ClaimAssessment)
        .filter(ClaimAssessment.claim_id == claim.id)
        .order_by(ClaimAssessment.created_at.desc())
        .first()
    )
    calc = (
        db.query(ReimbursementCalculation)
        .filter(ReimbursementCalculation.claim_id == claim.id)
        .order_by(ReimbursementCalculation.created_at.desc())
        .first()
    )
    risks = db.query(RiskIndicator).filter(RiskIndicator.claim_id == claim.id).all()
    anomalies = db.query(AnomalyFinding).filter(AnomalyFinding.claim_id == claim.id).all()

    pdf_bytes = build_claim_assessment_pdf(
        claim=claim,
        assessment=assessment,
        calculation=calc,
        risks=risks,
        anomalies=anomalies,
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{claim.claim_reference}_assessment.pdf"'
        },
    )


@router.patch("/{claim_id}/external-status")
def update_external_status(
    claim_id: str,
    payload: ExternalStatusRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Claim not found")
    assert_owner_or_privileged(claim.user_id, current_user)
    claim.external_status = payload.external_status
    claim.status = payload.status.value
    db.commit()
    return _serialize_claim(claim)
