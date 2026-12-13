"""End-to-end Playwright browser verification across all active ClaimAI pages and workflows."""
from __future__ import annotations

import os
import tempfile
import time
import uuid
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from reportlab.pdfgen import canvas


def _temp_pdf(filename: str, lines: list[str]) -> str:
    p = Path(tempfile.gettempdir()) / filename
    c = canvas.Canvas(str(p))
    y = 780
    for line in lines:
        c.drawString(42, y, line)
        y -= 16
    c.save()
    return str(p)


def _temp_jpeg(filename: str, lines: list[str]) -> str:
    p = Path(tempfile.gettempdir()) / filename
    img = Image.new("RGB", (900, 400), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=28)
    except TypeError:
        font = ImageFont.load_default()
    y = 32
    for line in lines:
        draw.text((36, y), line, fill=(20, 20, 20), font=font)
        y += 54
    img.save(p, format="JPEG", quality=92)
    return str(p)


def run_full_site_e2e(base_url: str = "http://localhost:5173") -> dict:
    pol1 = _temp_pdf(
        "POL-SYN-2026-1000.pdf",
        [
            "POLICY SCHEDULE & WORDINGS",
            "Insurer: Bharati Suraksha Health Insurance",
            "Policy Number: POL-SYN-2026-1000",
            "Policy Period: 2026-01-01 to 2026-12-31",
            "Sum Insured: INR 500000",
            "Co-payment: 10%",
            "Deductible: INR 5000",
            "Room Rent Limit: 1% of Sum Insured",
            "Pre-hospitalization: 30 days",
            "Post-hospitalization: 60 days",
            "Daycare Procedures: Covered",
            "Permanent Exclusion: Cosmetic surgery unless medically required.",
        ],
    )
    pol2 = _temp_pdf(
        "POL-SYN-2026-1001.pdf",
        [
            "POLICY SCHEDULE & WORDINGS",
            "Insurer: NivaRaksha General Insurance",
            "Policy Number: POL-SYN-2026-1001",
            "Policy Period: 2026-01-01 to 2026-12-31",
            "Sum Insured: INR 300000",
            "Co-payment: 20%",
            "Deductible: INR 0",
            "Room Rent Limit: 2% of Sum Insured",
            "Pre-hospitalization: 30 days",
            "Post-hospitalization: 60 days",
            "Daycare Procedures: Covered",
        ],
    )
    pol3 = _temp_pdf(
        "POL-SYN-2026-1002.pdf",
        [
            "POLICY SCHEDULE & WORDINGS",
            "Insurer: ArogyaMitra Health Assurance",
            "Policy Number: POL-SYN-2026-1002",
            "Policy Period: 2026-01-01 to 2026-12-31",
            "Sum Insured: INR 750000",
            "Co-payment: 0%",
            "Deductible: INR 2500",
            "Room Rent Limit: 1% of Sum Insured",
            "Pre-hospitalization: 60 days",
            "Post-hospitalization: 90 days",
            "Daycare Procedures: Covered",
        ],
    )
    inv1 = _temp_pdf(
        "INV-2026-10000.pdf",
        [
            "TAX INVOICE / HOSPITAL BILL",
            "Hospital Name: City Care Hospital",
            "Patient Name: Rohan Deshmukh",
            "Invoice No: INV-2026-10000",
            "Invoice Date: 2026-05-12",
            "Grand Total: INR 55000",
        ],
    )
    scan_jpg = _temp_jpeg(
        "E2E-SCAN-INVOICE.jpeg",
        [
            "TAX INVOICE - CITY CARE HOSPITAL",
            "Patient Name: Rohan Deshmukh",
            "Invoice No: INV-2026-7788",
            "Invoice Date: 2026-06-15",
            "Final Diagnosis: Acute Appendicitis",
            "Grand Total: INR 24500",
        ],
    )

    console_errors: list[str] = []
    page_errors: list[str] = []
    api_failures: list[str] = []
    verified_sections: list[str] = []
    expect_negative_api = False

    email = f"e2e.{uuid.uuid4().hex[:8]}@example.com"
    password = "StrongPassword!123"

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()

        page.on(
            "console",
            lambda msg: console_errors.append(msg.text)
            if msg.type == "error" and not expect_negative_api
            else None,
        )
        page.on("pageerror", lambda err: page_errors.append(str(err)))
        page.on(
            "response",
            lambda res: api_failures.append(f"{res.status} {res.url}")
            if "/api/" in res.url and res.status >= 400 and not expect_negative_api
            else None,
        )

        # 1. Landing Page
        page.goto(f"{base_url}/", wait_until="networkidle")
        assert page.locator("h1").inner_text().startswith("Understand your policy")
        verified_sections.append("1. Landing Page (/)")

        # 2. Registration
        page.get_by_role("link", name="Get Started").click()
        page.wait_for_url("**/register")
        page.fill("#reg-fullname", "Rohan Deshmukh")
        page.fill("#reg-email", email)
        page.fill("#reg-password", password)
        page.get_by_role("button", name="Register").click()
        page.wait_for_url("**/dashboard", timeout=15000)
        verified_sections.append("2. Registration (/register) -> Redirect (/dashboard)")

        # 3. Dashboard (initial)
        page.get_by_role("heading", name="ClaimAI Dashboard").wait_for(timeout=15000)
        verified_sections.append("3. User Dashboard (/dashboard)")

        # 4. Policies Upload, Detail, List & Compare
        for pol_file in (pol1, pol2):
            page.goto(f"{base_url}/policies/upload", wait_until="networkidle")
            page.locator('input[type="file"]').set_input_files(pol_file)
            page.get_by_role("button", name="Upload & Index Policy").click()
            page.wait_for_url(
                lambda u: "/policies/" in u and not u.endswith("/upload") and not u.endswith("/compare"),
                timeout=90000,
            )
            page.get_by_text("Extracted Policy Clauses").wait_for(timeout=15000)
        verified_sections.append("4a. Policy Upload (/policies/upload) & Policy Detail (/policies/:id)")

        page.goto(f"{base_url}/policies", wait_until="networkidle")
        page.get_by_text("POL-SYN-2026-1000").wait_for(timeout=15000)
        page.get_by_text("POL-SYN-2026-1001").wait_for(timeout=15000)
        verified_sections.append("4b. Policies List (/policies)")

        page.goto(f"{base_url}/policies/compare", wait_until="networkidle")
        page.get_by_role("button", name="POL-SYN-2026-1000", exact=False).click()
        page.get_by_role("button", name="POL-SYN-2026-1001", exact=False).click()
        page.get_by_role("button", name="Compare Selected (2)").click()
        page.get_by_text("Sum Insured (INR)").wait_for(timeout=15000)
        verified_sections.append("4c. Policy Comparison (/policies/compare)")

        # 5. Documents Upload, Image RapidOCR, Re-run OCR & Extraction Review
        page.goto(f"{base_url}/documents", wait_until="networkidle")
        page.locator('input[type="file"]').set_input_files(inv1)
        page.get_by_text("INV-2026-10000.pdf").wait_for(timeout=30000)
        page.get_by_role("link", name="Review").first.click()
        page.wait_for_url("**/documents/*/review")
        page.get_by_text("Extracted Fields & Human Verification").wait_for(timeout=15000)
        verify_btn = page.get_by_role("button", name="Verify").first
        verify_btn.click()
        page.get_by_text("Verified").first.wait_for(timeout=10000)
        verified_sections.append("5a. Documents (/documents) & Extraction Review (/documents/:id/review)")

        # Image OCR check on /documents
        page.goto(f"{base_url}/documents", wait_until="networkidle")
        page.locator('input[type="file"]').set_input_files(scan_jpg)
        jpg_row = page.locator("tr", has_text="E2E-SCAN-INVOICE.jpeg")
        jpg_row.wait_for(timeout=45000)
        ocr_conf_text = jpg_row.locator("td").nth(3).inner_text().strip()
        assert ocr_conf_text not in {"", "0%", "N/A"}, f"Unexpected JPEG OCR confidence: {ocr_conf_text}"
        jpg_row.get_by_role("button", name="Re-run OCR").click()
        jpg_row.get_by_role("button", name="Re-run OCR").wait_for(timeout=45000)
        verified_sections.append(f"5b. Image RapidOCR & Re-run OCR ({ocr_conf_text})")

        # 6. Claim Creation Wizard (including inline + Upload Policy PDF) & All 6 Claim Tabs + PDF Export
        page.goto(f"{base_url}/claims/new", wait_until="networkidle")
        page.locator('input[type="file"][accept=".pdf"]').set_input_files(pol3)
        policy_select = page.locator("select").nth(1)
        page.wait_for_function(
            "el => el && el.value && el.value.length > 0",
            arg=policy_select.element_handle(),
            timeout=45000,
        )
        page.locator('input[type="number"]').fill("55000")
        page.get_by_role("button", name="INV-2026-10000.pdf", exact=False).click()
        page.get_by_role("button", name="Create & Run Assessment").click()
        page.wait_for_url("**/claims/*/assessment", timeout=60000)
        page.get_by_text("Eligibility Assessment").wait_for(timeout=15000)

        for tab_name, expected_heading in [
            ("Reimbursement", "Deterministic Reimbursement Breakdown"),
            ("Readiness", "Claim Readiness Score:"),
            ("Rejection Risks", "Rejection Risk Indicators"),
            ("Billing Anomalies", "Billing Anomaly Report"),
            ("Progress", "Claim Processing Lifecycle"),
        ]:
            page.get_by_role("link", name=tab_name, exact=True).click()
            page.get_by_text(expected_heading, exact=False).wait_for(timeout=10000)

        # Update external status on Progress tab
        page.get_by_placeholder("e.g. Submitted on TPA portal #TPA-8821").fill("Submitted #TPA-900")
        page.get_by_role("button", name="Update Status").click()
        page.get_by_text("Submitted #TPA-900").wait_for(timeout=10000)

        # Export Claim PDF
        with page.expect_download(timeout=15000) as dl_info:
            page.get_by_role("button", name="Export PDF").click()
        assert dl_info.value.suggested_filename.endswith(".pdf")
        verified_sections.append("6a. Claim Wizard (/claims/new + Inline Policy Upload), All 6 Tabs & PDF Export")

        # Claim History
        page.goto(f"{base_url}/claims", wait_until="networkidle")
        page.get_by_text("CLM-", exact=False).first.wait_for(timeout=15000)
        verified_sections.append("6b. Claim History (/claims)")

        # 7. Appeal Assistant + Save Draft + Export PDF
        page.goto(f"{base_url}/appeals", wait_until="networkidle")
        page.locator("select").first.select_option(index=1)
        page.get_by_placeholder("Paste the insurer's rejection reason...").fill(
            "Room rent proportionate deduction dispute"
        )
        page.get_by_role("button", name="Generate Evidence-Backed Appeal").click()
        page.get_by_role("button", name="Save Draft").first.wait_for(timeout=45000)
        page.get_by_role("button", name="Save Draft").first.click()
        page.get_by_text("reviewed").first.wait_for(timeout=10000)
        with page.expect_download(timeout=15000) as app_dl:
            page.get_by_role("button", name="Export PDF").first.click()
        assert app_dl.value.suggested_filename.endswith(".pdf")
        verified_sections.append("7. Appeal Assistant (/appeals) + Save Draft + PDF Export")

        # 8. Conversational AI Assistant
        page.goto(f"{base_url}/chat", wait_until="networkidle")
        page.get_by_placeholder("Ask a question grounded in your policy...").fill(
            "What is my sum insured and co-payment?"
        )
        page.get_by_role("button", name="Ask").click()
        page.get_by_text("[Page 1]", exact=False).first.wait_for(timeout=45000)
        verified_sections.append("8. AI Chat Assistant (/chat) with Page Citations")

        # 9. Notifications
        page.goto(f"{base_url}/notifications", wait_until="networkidle")
        page.get_by_text("Assessment Completed:", exact=False).first.wait_for(timeout=15000)
        page.get_by_role("button", name="Mark Read").first.click()
        time.sleep(0.5)
        verified_sections.append("9. Notifications (/notifications) & Mark Read")

        # 10. Settings, Dark Mode & Separate Staff Accounts (Reviewer & Admin)
        page.get_by_role("button", name="Toggle theme").click()
        assert "dark" in (page.locator("html").get_attribute("class") or "")
        page.goto(f"{base_url}/settings", wait_until="networkidle")
        page.get_by_role("heading", name="User Settings").wait_for(timeout=15000)
        page.locator('input[type="text"]').nth(0).fill("Bengaluru")
        page.locator('input[type="text"]').nth(1).fill("Karnataka")
        page.get_by_role("button", name="Save Preferences").click()
        page.get_by_text("Preferences saved.").wait_for(timeout=10000)

        page.get_by_role("button", name="Sign Out").click()
        page.wait_for_url("**/login", timeout=10000)
        page.fill("#login-email", "reviewer@claimai.in")
        page.fill("#login-password", "Reviewer@ClaimAI2026!")
        page.get_by_role("button", name="Sign In").click()
        page.wait_for_url("**/dashboard", timeout=15000)
        page.goto(f"{base_url}/reviewer", wait_until="networkidle")
        page.get_by_role("heading", name="Reviewer Queue").wait_for(timeout=15000)
        if page.get_by_role("button", name="Approve (Internal)").count() > 0:
            page.get_by_role("button", name="Approve (Internal)").first.click()
            time.sleep(0.5)
        verified_sections.append("10a. Settings (/settings), Dark Mode & Reviewer Queue (/reviewer)")

        page.get_by_role("button", name="Sign Out").click()
        page.wait_for_url("**/login", timeout=10000)
        page.fill("#login-email", "admin@claimai.in")
        page.fill("#login-password", "Admin@ClaimAI2026!")
        page.get_by_role("button", name="Sign In").click()
        page.wait_for_url("**/dashboard", timeout=15000)
        page.goto(f"{base_url}/admin", wait_until="networkidle")
        page.get_by_role("heading", name="Admin Console").wait_for(timeout=15000)
        page.get_by_text("Registered Users & Role Management").wait_for(timeout=15000)
        verified_sections.append("10b. Admin Console (/admin)")

        # 11. Sign Out & Policyholder Re-Login
        page.get_by_role("button", name="Sign Out").click()
        page.wait_for_url("**/login", timeout=10000)
        page.fill("#login-email", email)
        page.fill("#login-password", password)
        page.get_by_role("button", name="Sign In").click()
        page.wait_for_url("**/dashboard", timeout=15000)
        page.get_by_text("CLM-", exact=False).first.wait_for(timeout=15000)
        verified_sections.append("11. Sign Out & Re-Login (/login -> /dashboard with populated data)")

        # 12. Browser Refresh (F5), Direct Deep-Link Navigation & Mobile Responsive Drawer (375x812)
        page.goto(f"{base_url}/policies/compare", wait_until="networkidle")
        page.reload(wait_until="networkidle")
        page.get_by_role("heading", name="Policy Comparison").wait_for(timeout=10000)

        page.set_viewport_size({"width": 375, "height": 812})
        menu_btn = page.get_by_role("button", name="Toggle navigation menu")
        menu_btn.wait_for(timeout=10000)
        menu_btn.click()
        page.get_by_role("link", name="Claim History").click()
        page.wait_for_url("**/claims", timeout=10000)
        page.set_viewport_size({"width": 1280, "height": 800})
        verified_sections.append("12. Browser Refresh, Deep-Link SPA Routing & Mobile Responsive Drawer (375x812)")

        # 13. Expired Session Auto-Redirect & Human-Readable 422 Validation Error Banner
        expect_negative_api = True
        page.evaluate(
            """() => {
                localStorage.setItem('claimai_access_token', 'expired.invalid.jwt');
                localStorage.setItem('claimai_refresh_token', 'expired.invalid.refresh');
            }"""
        )
        page.goto(f"{base_url}/policies", wait_until="networkidle")
        page.wait_for_url("**/login", timeout=15000)

        page.goto(f"{base_url}/register", wait_until="networkidle")
        page.fill("#reg-fullname", "Invalid TLD Check")
        page.fill("#reg-email", "user@reserved.test")
        page.fill("#reg-password", "ValidPass@2026!")
        page.get_by_role("button", name="Register").click()
        err_alert = page.get_by_role("alert")
        err_alert.wait_for(timeout=10000)
        alert_txt = err_alert.inner_text()
        assert "[object Object]" not in alert_txt, f"Unformatted 422 error banner: {alert_txt}"
        expect_negative_api = False
        verified_sections.append("13. Expired Session Auto-Redirect & Readable 422 Form Validation Error")

        browser.close()

    return {
        "verified_count": len(verified_sections),
        "verified_sections": verified_sections,
        "console_errors": console_errors,
        "page_errors": page_errors,
        "api_failures": api_failures,
    }


@pytest.mark.e2e
@pytest.mark.skipif(
    not os.getenv("CLAIMAI_E2E_BASE_URL"),
    reason="set CLAIMAI_E2E_BASE_URL to run browser E2E",
)
def test_playwright_full_site_journey() -> None:
    result = run_full_site_e2e(os.environ["CLAIMAI_E2E_BASE_URL"])
    assert result["page_errors"] == [], f"Uncaught page errors: {result['page_errors']}"
    assert result["api_failures"] == [], f"Failed API calls: {result['api_failures']}"
    assert result["console_errors"] == [], f"Console errors: {result['console_errors']}"


if __name__ == "__main__":
    import json
    import sys

    target_url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173"
    out = run_full_site_e2e(target_url)
    print(json.dumps(out, indent=2))
    if out["page_errors"] or out["api_failures"] or out["console_errors"]:
        raise SystemExit(1)
