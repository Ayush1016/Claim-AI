from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import assert_owner_or_privileged, get_current_user, require_roles
from app.core.database import get_db
from app.core.security import UserRole
from app.models.claim import Claim, ClaimStatus, ReviewTask
from app.models.document import Document
from app.models.ops import BackgroundJob, LLMUsage
from app.models.user import AuditLog, User

router = APIRouter(tags=["Operations & Admin"])


@router.get("/dashboard/summary")
def user_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Database-backed dashboard metrics for the logged-in user."""
    claims = db.query(Claim).filter(Claim.user_id == current_user.id).all()
    total_claims = len(claims)
    under_review = sum(1 for c in claims if c.status == ClaimStatus.HUMAN_REVIEW_REQUIRED.value)
    ready_count = sum(1 for c in claims if c.status == ClaimStatus.READY_FOR_SUBMISSION.value)
    total_claimed = sum(float(c.claimed_amount_inr) for c in claims)
    est_eligible = sum(float(c.estimated_reimbursement_inr or 0) for c in claims)
    doc_count = (
        db.query(func.count(Document.id)).filter(Document.user_id == current_user.id).scalar() or 0
    )

    status_dist: dict[str, int] = {}
    for c in claims:
        status_dist[c.status] = status_dist.get(c.status, 0) + 1

    return {
        "total_claims": total_claims,
        "claims_under_review": under_review,
        "claims_ready_for_submission": ready_count,
        "total_claimed_inr": round(total_claimed, 2),
        "estimated_eligible_inr": round(est_eligible, 2),
        "total_documents": doc_count,
        "status_distribution": status_dist,
    }


@router.get("/admin/overview")
def admin_overview(
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    total_users = db.query(func.count(User.id)).scalar() or 0
    total_claims = db.query(func.count(Claim.id)).scalar() or 0
    total_docs = db.query(func.count(Document.id)).scalar() or 0
    pending_reviews = (
        db.query(func.count(ReviewTask.id)).filter(ReviewTask.status == "pending").scalar() or 0
    )
    total_llm_calls = db.query(func.count(LLMUsage.id)).scalar() or 0
    total_tokens = db.query(func.coalesce(func.sum(LLMUsage.total_tokens), 0)).scalar() or 0
    return {
        "total_users": total_users,
        "total_claims": total_claims,
        "total_documents": total_docs,
        "pending_reviews": pending_reviews,
        "total_llm_calls": total_llm_calls,
        "total_llm_tokens": int(total_tokens),
    }


@router.get("/admin/audit-logs")
def get_audit_logs(
    limit: int = 100,
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [
        {
            "id": log.id,
            "user_id": log.user_id,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "correlation_id": log.correlation_id,
            "details": log.details,
            "created_at": log.created_at,
        }
        for log in logs
    ]


@router.get("/jobs/{job_id}")
def get_job_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(BackgroundJob).filter(BackgroundJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found")
    if job.user_id:
        assert_owner_or_privileged(job.user_id, current_user)
    return {
        "id": job.id,
        "job_type": job.job_type,
        "status": job.status,
        "progress_percent": job.progress_percent,
        "result": job.result_json,
        "error_message": job.error_message,
    }
