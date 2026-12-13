from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from app.core.database import get_session_factory
from app.core.logging import get_logger
from app.models.chat import Notification
from app.models.claim import Claim, ClaimStatus
from app.models.ops import BackgroundJob
from app.workers.celery_app import celery_app
from app.workflows.claim_graph import run_claim_workflow

logger = get_logger("claimai.workers")


@celery_app.task(bind=True, max_retries=3, default_retry_delay=10)
def run_claim_assessment_task(self, job_id: str, claim_id: str, user_id: str) -> dict:
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        job = db.query(BackgroundJob).filter(BackgroundJob.id == job_id).first()
        if job:
            job.status = "running"
            job.started_at = datetime.now(UTC)
            job.progress_percent = 20
            db.commit()

        state = run_claim_workflow(db, claim_id=claim_id, user_id=user_id)

        if job:
            job.status = "completed"
            job.progress_percent = 100
            job.completed_at = datetime.now(UTC)
            job.result_json = {"eligibility_status": state.get("eligibility_status")}
            db.commit()
        return {"status": "completed", "claim_id": claim_id}
    except Exception as exc:
        logger.exception("claim_assessment_task_failed", claim_id=claim_id)
        job = db.query(BackgroundJob).filter(BackgroundJob.id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = str(exc)
            db.commit()
        raise self.retry(exc=exc) from exc
    finally:
        db.close()


@celery_app.task
def check_deadlines_and_notify() -> dict:
    """Scheduled task to create in-app deadline reminders (email disabled by default)."""
    SessionLocal = get_session_factory()
    db = SessionLocal()
    created = 0
    try:
        soon = date.today() + timedelta(days=7)
        claims = (
            db.query(Claim)
            .filter(
                Claim.submission_deadline.isnot(None),
                Claim.submission_deadline <= soon,
                Claim.status != ClaimStatus.CLOSED.value,
            )
            .all()
        )
        for c in claims:
            db.add(
                Notification(
                    user_id=c.user_id,
                    claim_id=c.id,
                    notification_type="deadline_reminder",
                    title=f"Submission deadline approaching: {c.claim_reference}",
                    message=f"Claim {c.claim_reference} has a submission deadline on {c.submission_deadline}.",
                )
            )
            created += 1
        db.commit()
        return {"notifications_created": created}
    finally:
        db.close()
