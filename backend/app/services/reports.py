from __future__ import annotations

import io
from datetime import UTC, datetime

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.models.claim import (
    AnomalyFinding,
    Claim,
    ClaimAssessment,
    ReimbursementCalculation,
    RiskIndicator,
)


def build_claim_assessment_pdf(
    *,
    claim: Claim,
    assessment: ClaimAssessment | None,
    calculation: ReimbursementCalculation | None,
    risks: list[RiskIndicator],
    anomalies: list[AnomalyFinding],
) -> bytes:
    """Generate a downloadable PDF Claim Assessment Report."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    y = height - 48

    def _line(text: str, font: str = "Helvetica", size: int = 10, step: int = 16) -> None:
        nonlocal y
        if y < 60:
            c.showPage()
            y = height - 48
        c.setFont(font, size)
        c.drawString(44, y, text[:105])
        y -= step

    _line("ClaimAI — Health Insurance Claim Assessment Report", "Helvetica-Bold", 14, 22)
    _line(f"Generated: {datetime.now(UTC).isoformat()}", "Helvetica", 8, 18)
    _line(
        "Disclaimer: Evidence-backed advisory assessment only. Not an insurer/TPA approval.",
        "Helvetica-Oblique",
        9,
        20,
    )

    _line(f"Claim Reference: {claim.claim_reference}   Category: {claim.category}", "Helvetica-Bold", 11, 16)
    _line(f"Status: {claim.status}   Readiness Score: {claim.readiness_score or 0}/100", "Helvetica", 10, 16)
    _line(f"Claimed Amount: INR {claim.claimed_amount_inr}", "Helvetica", 10, 22)

    if calculation:
        _line("Reimbursement Calculation Breakdown", "Helvetica-Bold", 11, 16)
        _line(f"Potentially Covered: INR {calculation.potentially_covered_inr}", "Helvetica", 10, 14)
        _line(f"Deductions: INR {calculation.applicable_deductions_inr}   Co-pay: INR {calculation.copayment_inr}", "Helvetica", 10, 14)
        est = (
            f"INR {calculation.estimated_reimbursement_inr}"
            if calculation.estimated_reimbursement_inr is not None
            else "Indeterminate"
        )
        _line(f"Estimated Reimbursement: {est}", "Helvetica-Bold", 10, 20)

    if assessment:
        _line("Eligibility Assessment Summary", "Helvetica-Bold", 11, 16)
        for chunk in [assessment.summary[i : i + 95] for i in range(0, len(assessment.summary), 95)]:
            _line(chunk, "Helvetica", 9, 13)
        y -= 8

    if risks:
        _line(f"Rejection Risk Indicators ({len(risks)})", "Helvetica-Bold", 11, 16)
        for r in risks:
            _line(f"- [{r.severity.upper()}] {r.reason}", "Helvetica", 9, 14)
        y -= 8

    if anomalies:
        _line(f"Billing Anomaly Findings ({len(anomalies)})", "Helvetica-Bold", 11, 16)
        for a in anomalies:
            _line(f"- [{a.detector_type}] {a.description}", "Helvetica", 9, 14)

    c.save()
    return buf.getvalue()


def build_appeal_letter_pdf(letter_text: str, claim_reference: str) -> bytes:
    """Generate a downloadable PDF Appeal Letter."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    _, height = A4
    y = height - 48
    c.setFont("Helvetica-Bold", 13)
    c.drawString(44, y, f"Claim Appeal Draft — {claim_reference}")
    y -= 26
    c.setFont("Helvetica", 10)
    for raw_line in letter_text.splitlines():
        wrapped = [raw_line[i : i + 95] for i in range(0, max(1, len(raw_line)), 95)]
        for part in wrapped:
            if y < 50:
                c.showPage()
                y = height - 48
                c.setFont("Helvetica", 10)
            c.drawString(44, y, part)
            y -= 14
    c.save()
    return buf.getvalue()
