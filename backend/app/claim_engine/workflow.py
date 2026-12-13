from __future__ import annotations

import asyncio
import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, TypedDict, cast

from langgraph.graph import END, StateGraph
from sqlalchemy.orm import Session

from app.claim_engine.analysis import (
    InvoiceRecord,
    compute_claim_readiness,
    evaluate_rejection_risks,
    run_deterministic_anomaly_checks,
    run_ml_anomaly_checks,
)
from app.claim_engine.reimbursement import (
    ClaimFinancialInput,
    PolicyRulesInput,
    calculate_reimbursement,
)
from app.core.database import get_session_factory
from app.core.logging import get_logger
from app.models.chat import Notification
from app.models.claim import (
    AnomalyFinding,
    Claim,
    ClaimAssessment,
    ClaimAssessmentVersion,
    ClaimDocument,
    ClaimStatus,
    ReimbursementCalculation,
    ReimbursementLineItem,
    ReviewTask,
    RiskIndicator,
    ValidationResult,
)
from app.models.document import Document, ExtractedField
from app.models.ops import AgentExecution, BackgroundJob, LLMUsage
from app.models.policy import InsurancePolicy, PolicyVersion
from app.rag.retriever import retrieve_chunks
from app.services.llm import get_llm_provider

logger = get_logger("claimai.workflow")

PROMPT_VERSION = "claim_assessment_v1.0"
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="claimai-bg")


class ClaimWorkflowState(TypedDict, total=False):
    claim_id: str
    user_id: str
    trace_id: str
    step_count: int
    max_steps: int
    llm_calls: int
    total_tokens: int
    doc_types: list[str]
    anomalies: list[dict[str, Any]]
    retrieved_clauses: list[dict[str, Any]]
    reimbursement: dict[str, Any]
    readiness: dict[str, Any]
    risks: list[dict[str, Any]]
    assessment_summary: str
    eligibility_status: str
    requires_human_review: bool
    verification_passed: bool
    error: str | None


def run_claim_workflow(db: Session, claim_id: str, user_id: str) -> ClaimWorkflowState:
    """Execute the stateful LangGraph claim assessment workflow and persist results."""
    start_ts = time.perf_counter()
    trace_id = str(uuid.uuid4())

    claim = db.query(Claim).filter(Claim.id == claim_id, Claim.user_id == user_id).first()
    if not claim:
        raise ValueError("Claim not found")

    claim_docs = db.query(ClaimDocument).filter(ClaimDocument.claim_id == claim.id).all()
    doc_ids = [cd.document_id for cd in claim_docs]
    docs = db.query(Document).filter(Document.id.in_(doc_ids)).all() if doc_ids else []
    fields = (
        db.query(ExtractedField).filter(ExtractedField.document_id.in_(doc_ids)).all()
        if doc_ids
        else []
    )

    policy_version: PolicyVersion | None = None
    if claim.policy_id:
        pol = db.query(InsurancePolicy).filter(InsurancePolicy.id == claim.policy_id).first()
        if pol and pol.current_version_id:
            policy_version = (
                db.query(PolicyVersion).filter(PolicyVersion.id == pol.current_version_id).first()
            )

    def orchestrator_node(state: ClaimWorkflowState) -> ClaimWorkflowState:
        return {
            **state,
            "step_count": state.get("step_count", 0) + 1,
            "max_steps": 12,
            "llm_calls": 0,
            "total_tokens": 0,
        }

    def validation_node(state: ClaimWorkflowState) -> ClaimWorkflowState:
        records: list[InvoiceRecord] = []
        fields_by_doc: dict[str, dict[str, str]] = {}
        for f in fields:
            fields_by_doc.setdefault(f.document_id, {})[f.field_name] = f.field_value or ""

        for d in docs:
            fmap = fields_by_doc.get(d.id, {})
            amt = None
            if fmap.get("total_amount_inr"):
                try:
                    amt = Decimal(fmap["total_amount_inr"].replace(",", ""))
                except Exception:
                    amt = None
            adm_dt = None
            dis_dt = None
            if fmap.get("admission_date"):
                try:
                    adm_dt = date.fromisoformat(fmap["admission_date"][:10])
                except Exception:
                    adm_dt = None
            if fmap.get("discharge_date"):
                try:
                    dis_dt = date.fromisoformat(fmap["discharge_date"][:10])
                except Exception:
                    dis_dt = None
            records.append(
                InvoiceRecord(
                    document_id=d.id,
                    file_hash=d.file_hash_sha256,
                    invoice_number=fmap.get("invoice_number"),
                    patient_name=fmap.get("patient_name"),
                    admission_date=adm_dt,
                    discharge_date=dis_dt,
                    total_amount_inr=amt,
                    line_items=list((d.metadata_json or {}).get("line_items", [])),
                )
            )

        det_anomalies = run_deterministic_anomaly_checks(records)
        ml_anomalies = run_ml_anomaly_checks(records)
        all_anomalies = det_anomalies + ml_anomalies

        return {
            **state,
            "step_count": state.get("step_count", 0) + 1,
            "doc_types": [d.document_type for d in docs],
            "anomalies": [asdict(a) for a in all_anomalies],
        }

    def policy_retrieval_node(state: ClaimWorkflowState) -> ClaimWorkflowState:
        query = (
            f"coverage exclusions waiting period room rent copayment for "
            f"{claim.category} {claim.diagnosis_summary or ''}"
        )
        chunks = retrieve_chunks(
            db,
            user_id=user_id,
            query=query,
            policy_version_id=policy_version.id if policy_version else None,
            top_k=5,
        )
        return {
            **state,
            "step_count": state.get("step_count", 0) + 1,
            "retrieved_clauses": [asdict(c) for c in chunks],
        }

    def reimbursement_node(state: ClaimWorkflowState) -> ClaimWorkflowState:
        if policy_version:
            pol_in = PolicyRulesInput(
                sum_insured_inr=policy_version.sum_insured_inr,
                remaining_sum_insured_inr=policy_version.remaining_sum_insured_inr,
                effective_from=policy_version.effective_from,
                effective_to=policy_version.effective_to,
                copayment_percent=policy_version.copayment_percent,
                deductible_inr=policy_version.deductible_inr or Decimal("0.00"),
                room_rent_limit_type=policy_version.room_rent_limit_type,
                room_rent_limit_value=policy_version.room_rent_limit_value,
                pre_hosp_days=policy_version.pre_hosp_days,
                post_hosp_days=policy_version.post_hosp_days,
                opd_covered=policy_version.opd_covered,
                opd_limit_inr=policy_version.opd_limit_inr,
                daycare_covered=policy_version.daycare_covered,
            )
        else:
            pol_in = PolicyRulesInput()

        claim_in = ClaimFinancialInput(
            category=claim.category,
            total_claimed_inr=claim.claimed_amount_inr,
            treatment_date=claim.treatment_date,
            admission_date=claim.admission_date,
            discharge_date=claim.discharge_date,
        )
        res = calculate_reimbursement(pol_in, claim_in)
        return {
            **state,
            "step_count": state.get("step_count", 0) + 1,
            "reimbursement": asdict(res),
        }

    def readiness_and_risk_node(state: ClaimWorkflowState) -> ClaimWorkflowState:
        pol_missing: list[str] = []
        if policy_version:
            pol_missing = list((policy_version.normalized_terms or {}).get("missing_critical_terms", []))
        unverified_count = sum(1 for f in fields if f.needs_review and not f.is_verified)

        readiness = compute_claim_readiness(
            category=claim.category,
            uploaded_doc_types=state.get("doc_types", []),
            consistency_checks_passed=1 if not state.get("anomalies") else 0,
            consistency_checks_total=1,
            policy_missing_terms=pol_missing,
            has_policy_attached=policy_version is not None,
            financial_anomalies_count=len(state.get("anomalies", [])),
            unverified_fields_count=unverified_count,
        )
        risks = evaluate_rejection_risks(
            missing_documents=readiness.missing_documents,
            treatment_date=claim.treatment_date,
            policy_effective_from=policy_version.effective_from if policy_version else None,
            policy_effective_to=policy_version.effective_to if policy_version else None,
            submission_deadline_days=(
                policy_version.claim_submission_deadline_days if policy_version else None
            ),
            discharge_date=claim.discharge_date,
            policy_missing_terms=pol_missing,
            anomalies_count=len(state.get("anomalies", [])),
        )
        return {
            **state,
            "step_count": state.get("step_count", 0) + 1,
            "readiness": asdict(readiness),
            "risks": [asdict(r) for r in risks],
        }

    def assessment_node(state: ClaimWorkflowState) -> ClaimWorkflowState:
        reimb = state.get("reimbursement", {})
        readiness = state.get("readiness", {})
        clauses = state.get("retrieved_clauses", [])
        risks = state.get("risks", [])

        est = reimb.get("estimated_reimbursement_inr")
        est_str = f"INR {est}" if est is not None else "Indeterminate (missing policy terms)"
        fallback_summary = (
            f"Advisory Assessment ({PROMPT_VERSION}): Claim {claim.claim_reference} "
            f"(category: {claim.category}, claimed: INR {claim.claimed_amount_inr}). "
            f"Estimated eligible reimbursement: {est_str}. "
            f"Readiness score: {readiness.get('overall_score', 0)}/100. "
            f"Identified {len(risks)} risk indicator(s) and {len(clauses)} supporting policy excerpt(s). "
            "This is an evidence-backed advisory assessment, not an insurer approval."
        )

        llm_calls = state.get("llm_calls", 0)
        total_tokens = state.get("total_tokens", 0)
        summary_text = fallback_summary

        try:
            provider = get_llm_provider()
            clause_snippets = "\n".join(
                f"- [Page {c.get('page_number')}] {c.get('content', '')[:1200]}"
                for c in clauses[:3]
            )
            prompt = (
                f"You are ClaimAI, an evidence-backed health insurance advisory assistant (not an insurer).\n"
                f"Claim category: {claim.category}\nClaimed: INR {claim.claimed_amount_inr}\n"
                f"Deterministic estimate: {est_str}\nReadiness score: {readiness.get('overall_score', 0)}/100\n"
                f"Retrieved policy clauses:\n{clause_snippets or 'None retrieved'}\n"
                f"Write a concise 3-sentence advisory summary citing page numbers where available."
            )
            resp = asyncio.run(
                provider.chat(
                    [
                        {"role": "system", "content": "Provide factual, cited insurance claim guidance."},
                        {"role": "user", "content": prompt},
                    ]
                )
            )
            summary_text = resp.content.strip()
            llm_calls += 1
            total_tokens += resp.total_tokens
            db.add(
                LLMUsage(
                    user_id=user_id,
                    provider=resp.provider,
                    model_id=resp.model,
                    prompt_tokens=resp.prompt_tokens,
                    completion_tokens=resp.completion_tokens,
                    total_tokens=resp.total_tokens,
                    latency_ms=resp.latency_ms,
                    status="success",
                )
            )
        except Exception as exc:
            logger.warning("assessment_llm_fallback_used", error=str(exc))

        return {
            **state,
            "step_count": state.get("step_count", 0) + 1,
            "llm_calls": llm_calls,
            "total_tokens": total_tokens,
            "assessment_summary": summary_text,
        }

    def verification_node(state: ClaimWorkflowState) -> ClaimWorkflowState:
        reimb = state.get("reimbursement", {})
        risks = state.get("risks", [])
        anomalies = state.get("anomalies", [])
        needs_review = bool(
            reimb.get("requires_human_review")
            or reimb.get("is_indeterminate")
            or any(r.get("severity") in {"high", "requires_human_review"} for r in risks)
            or len(anomalies) > 0
        )
        elig = (
            "indeterminate"
            if reimb.get("is_indeterminate")
            else ("needs_review" if needs_review else "potentially_eligible")
        )
        return {
            **state,
            "step_count": state.get("step_count", 0) + 1,
            "requires_human_review": needs_review,
            "eligibility_status": elig,
            "verification_passed": True,
        }

    graph = StateGraph(ClaimWorkflowState)
    graph.add_node("orchestrator", orchestrator_node)
    graph.add_node("validate", validation_node)
    graph.add_node("retrieve_policy", policy_retrieval_node)
    graph.add_node("calculate", reimbursement_node)
    graph.add_node("readiness_risks", readiness_and_risk_node)
    graph.add_node("assess", assessment_node)
    graph.add_node("verify", verification_node)

    graph.set_entry_point("orchestrator")
    graph.add_edge("orchestrator", "validate")
    graph.add_edge("validate", "retrieve_policy")
    graph.add_edge("retrieve_policy", "calculate")
    graph.add_edge("calculate", "readiness_risks")
    graph.add_edge("readiness_risks", "assess")
    graph.add_edge("assess", "verify")
    graph.add_edge("verify", END)

    compiled = graph.compile()
    final_state = cast(
        ClaimWorkflowState,
        compiled.invoke({"claim_id": claim.id, "user_id": user_id, "trace_id": trace_id}),
    )

    db.query(ValidationResult).filter(ValidationResult.claim_id == claim.id).delete()
    db.query(RiskIndicator).filter(RiskIndicator.claim_id == claim.id).delete()
    db.query(AnomalyFinding).filter(AnomalyFinding.claim_id == claim.id).delete()

    for a in final_state.get("anomalies", []):
        db.add(
            AnomalyFinding(
                claim_id=claim.id,
                document_id=a.get("document_id"),
                detector_type=a["detector_type"],
                anomaly_type=a["anomaly_type"],
                severity=a["severity"],
                description=a["description"],
                score=Decimal(str(a["score"])) if a.get("score") is not None else None,
                details=a.get("details") or {},
            )
        )

    for r in final_state.get("risks", []):
        db.add(
            RiskIndicator(
                claim_id=claim.id,
                code=r["code"],
                severity=r["severity"],
                reason=r["reason"],
                supporting_evidence=r["supporting_evidence"],
                policy_clause=r.get("policy_clause"),
                recommended_action=r["recommended_action"],
                limitations=r.get("limitations"),
            )
        )

    reimb = final_state.get("reimbursement", {})
    calc = ReimbursementCalculation(
        claim_id=claim.id,
        total_claimed_inr=Decimal(str(reimb.get("total_claimed_inr", "0.00"))),
        potentially_covered_inr=Decimal(str(reimb.get("potentially_covered_inr", "0.00"))),
        potentially_excluded_inr=Decimal(str(reimb.get("potentially_excluded_inr", "0.00"))),
        applicable_deductions_inr=Decimal(str(reimb.get("applicable_deductions_inr", "0.00"))),
        copayment_inr=Decimal(str(reimb.get("copayment_inr", "0.00"))),
        estimated_reimbursement_inr=(
            Decimal(str(reimb["estimated_reimbursement_inr"]))
            if reimb.get("estimated_reimbursement_inr") is not None
            else None
        ),
        is_indeterminate=bool(reimb.get("is_indeterminate", False)),
        assumptions=reimb.get("assumptions", []),
        missing_information=reimb.get("missing_information", []),
        policy_references=reimb.get("policy_references", []),
    )
    db.add(calc)
    db.flush()
    for li in reimb.get("line_items", []):
        db.add(
            ReimbursementLineItem(
                calculation_id=calc.id,
                step_order=li["step_order"],
                label=li["label"],
                amount_inr=Decimal(str(li["amount_inr"])),
                rule_reference=li.get("rule_reference"),
                notes=li.get("notes"),
            )
        )

    readiness = final_state.get("readiness", {})
    assessment = ClaimAssessment(
        claim_id=claim.id,
        eligibility_status=final_state.get("eligibility_status", "indeterminate"),
        summary=final_state.get("assessment_summary", ""),
        applicable_clauses=final_state.get("retrieved_clauses", []),
        missing_information=readiness.get("missing_documents", []),
        uncertainties=reimb.get("missing_information", []),
        requires_human_review=bool(final_state.get("requires_human_review", False)),
        workflow_trace_id=trace_id,
    )
    db.add(assessment)
    db.flush()
    db.add(
        ClaimAssessmentVersion(
            assessment_id=assessment.id,
            version_number=1,
            snapshot_json=json.loads(
                json.dumps(
                    {
                        "reimbursement": reimb,
                        "readiness": readiness,
                        "eligibility_status": assessment.eligibility_status,
                    },
                    default=str,
                )
            ),
        )
    )

    claim.estimated_reimbursement_inr = calc.estimated_reimbursement_inr
    claim.readiness_score = int(readiness.get("overall_score", 0))
    claim.metadata_json = json.loads(json.dumps({"readiness": readiness}, default=str))
    claim.status = (
        ClaimStatus.HUMAN_REVIEW_REQUIRED.value
        if assessment.requires_human_review
        else ClaimStatus.READY_FOR_SUBMISSION.value
    )

    db.add(
        Notification(
            user_id=user_id,
            claim_id=claim.id,
            notification_type="assessment_completed",
            title=f"Assessment Completed: {claim.claim_reference}",
            message=(
                f"Readiness score {claim.readiness_score}/100 ({claim.status}). "
                f"Review calculation breakdown and checklist items."
            ),
        )
    )

    if assessment.requires_human_review:
        existing_task = (
            db.query(ReviewTask)
            .filter(ReviewTask.claim_id == claim.id, ReviewTask.status == "pending")
            .first()
        )
        if not existing_task:
            db.add(
                ReviewTask(
                    claim_id=claim.id,
                    status="pending",
                    priority="high" if final_state.get("anomalies") else "normal",
                    reason="Automated verification flagged risks, anomalies, or missing policy terms.",
                )
            )

    latency_ms = int((time.perf_counter() - start_ts) * 1000)
    db.add(
        AgentExecution(
            claim_id=claim.id,
            trace_id=trace_id,
            workflow_name="claim_assessment",
            status="completed",
            step_count=final_state.get("step_count", 0),
            llm_calls=final_state.get("llm_calls", 0),
            total_tokens=final_state.get("total_tokens", 0),
            latency_ms=latency_ms,
            state_snapshot={"eligibility_status": assessment.eligibility_status},
        )
    )
    db.commit()
    return final_state


def run_claim_assessment_job(job_id: str, claim_id: str, user_id: str) -> dict:
    """Execute claim assessment workflow in background thread with DB job state tracking."""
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
        logger.exception("claim_assessment_job_failed", claim_id=claim_id)
        db.rollback()
        job = db.query(BackgroundJob).filter(BackgroundJob.id == job_id).first()
        if job:
            job.status = "failed"
            job.error_message = str(exc)
            db.commit()
        return {"status": "failed", "claim_id": claim_id, "error": str(exc)}
    finally:
        db.close()


def enqueue_claim_assessment(job_id: str, claim_id: str, user_id: str) -> str:
    """Submit a claim assessment job to the bounded in-process thread pool."""
    task_ref = f"bg-{job_id}"
    _executor.submit(run_claim_assessment_job, job_id, claim_id, user_id)
    return task_ref


def check_deadlines_and_notify() -> dict:
    """Create in-app deadline reminders for claims due within 7 days (deduplicated per claim)."""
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
            existing = (
                db.query(Notification)
                .filter(
                    Notification.user_id == c.user_id,
                    Notification.claim_id == c.id,
                    Notification.notification_type == "deadline_reminder",
                    Notification.is_read.is_(False),
                )
                .first()
            )
            if existing:
                continue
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
    except Exception as exc:
        logger.warning("deadline_check_failed", error=str(exc))
        db.rollback()
        return {"notifications_created": 0}
    finally:
        db.close()


async def periodic_deadline_scheduler(stop_event: asyncio.Event, interval_seconds: int = 86400) -> None:
    """Lightweight asyncio periodic deadline notifier."""
    await asyncio.sleep(5)
    while not stop_event.is_set():
        await asyncio.to_thread(check_deadlines_and_notify)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
        except TimeoutError:
            continue
