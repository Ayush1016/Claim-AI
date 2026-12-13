"""Deterministic synthetic test document generator for ClaimAI Dockerized E2E validation.

Generates 14+ clearly labeled synthetic test documents (PDFs, multi-page PDFs, scanned PDF,
scanned JPEG image, itemized table PDF, and corrupted PDFs) plus machine-readable ground truth.
NO REAL PATIENT OR INSURER DATA IS USED.
"""
from __future__ import annotations

import io
import json
from pathlib import Path

import fitz  # PyMuPDF
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT_DIR = Path(__file__).resolve().parent / "synthetic"
WATERMARK = "SYNTHETIC TEST DATA - FICTIONAL RECORD FOR AUTOMATED QA ONLY"


def _styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="Banner",
            parent=styles["Normal"],
            fontSize=8,
            textColor=colors.red,
            spaceAfter=8,
        )
    )
    styles.add(
        ParagraphStyle(
            name="DocTitle",
            parent=styles["Heading1"],
            fontSize=15,
            spaceAfter=10,
        )
    )
    styles.add(
        ParagraphStyle(
            name="SectionHdr",
            parent=styles["Heading2"],
            fontSize=11,
            spaceBefore=8,
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="BodyLine",
            parent=styles["Normal"],
            fontSize=10,
            leading=14,
            spaceAfter=3,
        )
    )
    return styles


def _build_pdf(path: Path, pages_blocks: list[list]) -> None:
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=36,
        bottomMargin=36,
    )
    story = []
    st = _styles()
    for idx, blocks in enumerate(pages_blocks):
        story.append(Paragraph(WATERMARK, st["Banner"]))
        story.extend(blocks)
        if idx < len(pages_blocks) - 1:
            story.append(PageBreak())
    doc.build(story)


def generate_all() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    st = _styles()

    # 1. Standard Health Insurance Policy PDF (2 pages)
    p1_path = OUT_DIR / "01_health_insurance_policy_standard.pdf"
    _build_pdf(
        p1_path,
        [
            [
                Paragraph("POLICY SCHEDULE & WORDINGS - HEALTH INSURANCE", st["DocTitle"]),
                Paragraph("Insurer: Star Shield Synthetic Health Insurance Ltd", st["BodyLine"]),
                Paragraph("Policy Number: SYN-POL-2026-1001", st["BodyLine"]),
                Paragraph("Plan Name: Star Shield Platinum Family Floater", st["BodyLine"]),
                Paragraph("Policy Type: Family Floater (IRDAI UIN: SYNHLIP26001V012526)", st["BodyLine"]),
                Paragraph("Policyholder Name: Aarav Sharma (Fictional)", st["BodyLine"]),
                Paragraph("Covered Members: Aarav Sharma (Self, 34), Priya Sharma (Spouse, 32)", st["BodyLine"]),
                Paragraph("Policy Period: 2026-01-01 to 2026-12-31", st["BodyLine"]),
                Paragraph("Sum Insured: INR 500,000", st["BodyLine"]),
                Paragraph("Annual Premium: INR 18,500", st["BodyLine"]),
                Paragraph("Co-payment: 10%", st["BodyLine"]),
                Paragraph("Deductible: INR 5,000", st["BodyLine"]),
                Paragraph("Room Rent Limit: 1% of Sum Insured", st["BodyLine"]),
                Paragraph("ICU Limit: INR 10,000", st["BodyLine"]),
                Paragraph("Pre-hospitalization: 30 days", st["BodyLine"]),
                Paragraph("Post-hospitalization: 60 days", st["BodyLine"]),
                Paragraph("OPD Coverage: Covered up to INR 15,000", st["BodyLine"]),
                Paragraph("Day care Procedures: Covered", st["BodyLine"]),
                Paragraph("Ambulance Limit: INR 3,000", st["BodyLine"]),
                Paragraph("No Claim Bonus: 20%", st["BodyLine"]),
                Paragraph("Claim Submission Deadline: 15 days", st["BodyLine"]),
            ],
            [
                Paragraph("SECTION 2 - COVERAGE CLAUSES, RESTORATION & EXCLUSIONS", st["SectionHdr"]),
                Paragraph(
                    "Clause 2.1 Covered Expenses: Inpatient hospitalization expenses including room boarding, "
                    "nursing, surgeon fees, diagnostic tests, MRI, CT scan, medicines, and daycare procedures "
                    "are covered up to Sum Insured INR 500,000 subject to a 10% co-payment and INR 5,000 annual deductible.",
                    st["BodyLine"],
                ),
                Paragraph(
                    "Clause 2.2 Restoration Benefit: 100% automatic restoration of base Sum Insured once per policy year "
                    "for unrelated illnesses after exhaustion of primary coverage.",
                    st["BodyLine"],
                ),
                Paragraph(
                    "Clause 3.1 Waiting Period: Initial waiting period of 30 days from policy commencement except accidental injuries. "
                    "Pre-existing disease (PED) waiting period is 24 months of continuous coverage.",
                    st["BodyLine"],
                ),
                Paragraph(
                    "Clause 4.1 Permanent Exclusions: Cosmetic or aesthetic surgery, unproven experimental treatments, "
                    "self-inflicted injuries, and non-medical consumables (gloves, masks, toiletries) are permanently excluded.",
                    st["BodyLine"],
                ),
                Paragraph(
                    "Clause 6.2 Claim Documentation: Reimbursement claims must be submitted within 15 days from discharge "
                    "along with original signed Discharge Summary, Itemized Hospital Bill, Payment Receipt, Treating Doctor Prescription, and Claim Form.",
                    st["BodyLine"],
                ),
            ],
        ],
    )

    # 2. Policy with Strict Exclusions, Sublimits & Waiting Periods (2 pages)
    p2_path = OUT_DIR / "02_policy_exclusions_waiting_periods.pdf"
    _build_pdf(
        p2_path,
        [
            [
                Paragraph("INDIVIDUAL HEALTH POLICY SCHEDULE & EXCLUSIONS", st["DocTitle"]),
                Paragraph("Insurer: BharatCare Synthetic General Insurance Co", st["BodyLine"]),
                Paragraph("Policy Number: SYN-POL-2026-2002", st["BodyLine"]),
                Paragraph("Plan Name: BharatCare Essential Individual Plan", st["BodyLine"]),
                Paragraph("Policyholder Name: Rohan Verma (Fictional)", st["BodyLine"]),
                Paragraph("Policy Period: 2026-01-01 to 2026-12-31", st["BodyLine"]),
                Paragraph("Sum Insured: INR 300,000", st["BodyLine"]),
                Paragraph("Annual Premium: INR 11,200", st["BodyLine"]),
                Paragraph("Co-payment: 20%", st["BodyLine"]),
                Paragraph("Deductible: INR 10,000", st["BodyLine"]),
                Paragraph("Room Rent Limit: INR 3,000 per day", st["BodyLine"]),
                Paragraph("ICU Limit: INR 6,000", st["BodyLine"]),
                Paragraph("Pre-hospitalization: 30 days", st["BodyLine"]),
                Paragraph("Post-hospitalization: 60 days", st["BodyLine"]),
                Paragraph("OPD Coverage: Not Covered", st["BodyLine"]),
                Paragraph("Day care Procedures: Covered", st["BodyLine"]),
                Paragraph("Ambulance Limit: INR 1,500", st["BodyLine"]),
                Paragraph("No Claim Bonus: 10%", st["BodyLine"]),
                Paragraph("Claim Submission Deadline: 15 days", st["BodyLine"]),
            ],
            [
                Paragraph("WAITING PERIODS, SUB-LIMITS & PERMANENT EXCLUSIONS", st["SectionHdr"]),
                Paragraph(
                    "Clause 5.1 Initial Waiting Period: 30 days initial waiting period applies from inception date 2026-01-01 "
                    "for all illnesses other than accidental hospitalization.",
                    st["BodyLine"],
                ),
                Paragraph(
                    "Clause 5.2 Specific Disease Waiting Period: 24 months waiting period applies to Cataract, Hernia, "
                    "Hysterectomy, Joint / Knee Replacement, and Kidney or Urinary Stones.",
                    st["BodyLine"],
                ),
                Paragraph(
                    "Clause 5.3 Pre-Existing Disease (PED) Waiting Period: 36 months waiting period applies to declared "
                    "pre-existing conditions including Hypertension and Type 2 Diabetes Mellitus.",
                    st["BodyLine"],
                ),
                Paragraph(
                    "Clause 5.4 Disease Sub-limits: Cataract surgery is subject to a sub-limit of INR 40,000 per eye. "
                    "Total Knee Replacement is capped at a sub-limit of INR 120,000 per knee.",
                    st["BodyLine"],
                ),
                Paragraph(
                    "Clause 5.5 Permanent Exclusions: Cosmetic surgery, Rhinoplasty, Dental root canal or implants (non-accidental), "
                    "Infertility and IVF procedures, Obesity/Bariatric surgery, and Ayurvedic wellness stays are not covered.",
                    st["BodyLine"],
                ),
            ],
        ],
    )

    # 3. Hospital Discharge Summary
    p3_path = OUT_DIR / "03_hospital_discharge_summary.pdf"
    _build_pdf(
        p3_path,
        [
            [
                Paragraph("DISCHARGE SUMMARY", st["DocTitle"]),
                Paragraph("Hospital Name: Sunrise Multispeciality Hospital", st["BodyLine"]),
                Paragraph("Patient Name: Aarav Sharma", st["BodyLine"]),
                Paragraph("Policy Number: SYN-POL-2026-1001", st["BodyLine"]),
                Paragraph("Consultant Name: Dr. Meera Nair", st["BodyLine"]),
                Paragraph("UHID Number: UHID-SYN-9012", st["BodyLine"]),
                Paragraph("Date of Admission: 2026-05-10", st["BodyLine"]),
                Paragraph("Date of Discharge: 2026-05-14", st["BodyLine"]),
                Paragraph("Final Diagnosis: Acute Dengue Fever with Thrombocytopenia", st["BodyLine"]),
                Paragraph(
                    "Course in Hospital: Admitted with high-grade fever, myalgia, and platelet count 62,000/uL. "
                    "Managed conservatively with IV crystalloids, antipyretics, serial hemogram monitoring, and HRCT chest. "
                    "Platelets improved to 148,000/uL at discharge. Discharged in hemodynamically stable condition.",
                    st["BodyLine"],
                ),
            ]
        ],
    )

    # 4. Hospital Final Bill
    p4_path = OUT_DIR / "04_hospital_final_bill.pdf"
    _build_pdf(
        p4_path,
        [
            [
                Paragraph("INPATIENT HOSPITAL BILL (FINAL)", st["DocTitle"]),
                Paragraph("Hospital Name: Sunrise Multispeciality Hospital", st["BodyLine"]),
                Paragraph("Patient Name: Aarav Sharma", st["BodyLine"]),
                Paragraph("Doctor Name: Dr. Meera Nair", st["BodyLine"]),
                Paragraph("Bill Number: INV-HOSP-2026-501", st["BodyLine"]),
                Paragraph("Bill Date: 2026-05-14", st["BodyLine"]),
                Paragraph("Date of Admission: 2026-05-10", st["BodyLine"]),
                Paragraph("Date of Discharge: 2026-05-14", st["BodyLine"]),
                Paragraph("Policy Number: SYN-POL-2026-1001", st["BodyLine"]),
                Paragraph("Final Diagnosis: Acute Dengue Fever with Thrombocytopenia", st["BodyLine"]),
                Paragraph("Room Charges (4 Days @ INR 4,500/day): INR 18,000.00", st["BodyLine"]),
                Paragraph("ICU & High Dependency Observation: INR 15,000.00", st["BodyLine"]),
                Paragraph("Doctor & Nursing Consultation Fees: INR 16,000.00", st["BodyLine"]),
                Paragraph("Laboratory & Radiology Charges: INR 21,000.00", st["BodyLine"]),
                Paragraph("Inpatient Medicines & IV Consumables: INR 15,000.00", st["BodyLine"]),
                Paragraph("Total Bill: INR 85,000.00", st["BodyLine"]),
                Paragraph("Net Payable: INR 85,000.00", st["BodyLine"]),
                Paragraph("Paid Amount: INR 85,000.00", st["BodyLine"]),
            ]
        ],
    )

    # 5. Itemized Medical Invoice with PDF Grid Table
    p5_path = OUT_DIR / "05_itemized_medical_invoice.pdf"
    tbl_data = [
        ["Description", "Qty", "Unit Price (INR)", "Amount (INR)"],
        ["Private Single Room Charges", "4", "4500.00", "18000.00"],
        ["HDU / Step-Down ICU Monitoring", "2", "7500.00", "15000.00"],
        ["Internal Medicine Specialist Visits", "8", "2000.00", "16000.00"],
        ["Serial CBC, Dengue NS1 & LFT Panels", "6", "2416.67", "14500.00"],
        ["HRCT Chest & Upper Abdomen", "1", "6500.00", "6500.00"],
        ["IV Crystalloids & Inpatient Pharmacy", "1", "15000.00", "15000.00"],
    ]
    tbl = Table(tbl_data, colWidths=[230, 50, 100, 100])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                ("GRID", (0, 0), (-1, -1), 0.75, colors.black),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    _build_pdf(
        p5_path,
        [
            [
                Paragraph("TAX INVOICE - ITEMIZED MEDICAL SCHEDULE", st["DocTitle"]),
                Paragraph("Hospital Name: Sunrise Multispeciality Hospital", st["BodyLine"]),
                Paragraph("Patient Name: Aarav Sharma", st["BodyLine"]),
                Paragraph("Doctor Name: Dr. Meera Nair", st["BodyLine"]),
                Paragraph("Invoice Number: INV-ITEM-2026-502", st["BodyLine"]),
                Paragraph("Invoice Date: 2026-05-14", st["BodyLine"]),
                Spacer(1, 8),
                tbl,
                Spacer(1, 10),
                Paragraph("Grand Total: INR 85,000.00", st["BodyLine"]),
                Paragraph("Paid Amount: INR 85,000.00", st["BodyLine"]),
            ]
        ],
    )

    # 6. Doctor Prescription
    p6_path = OUT_DIR / "06_doctor_prescription.pdf"
    _build_pdf(
        p6_path,
        [
            [
                Paragraph("CLINICAL PRESCRIPTION (Rx)", st["DocTitle"]),
                Paragraph("Clinic Name: Sunrise Multispeciality Clinic", st["BodyLine"]),
                Paragraph("Doctor Name: Dr. Meera Nair", st["BodyLine"]),
                Paragraph("Reg. No: KMC-SYN-88412", st["BodyLine"]),
                Paragraph("Patient Name: Aarav Sharma", st["BodyLine"]),
                Paragraph("Date: 2026-05-14", st["BodyLine"]),
                Paragraph("Diagnosis: Acute Dengue Fever with Thrombocytopenia (Post-discharge recovery)", st["BodyLine"]),
                Paragraph("Rx / Advise & Dosage:", st["SectionHdr"]),
                Paragraph("1. Tab Paracetamol 650 mg - 1 tablet SOS for fever > 100F (Max 3/day) x 5 days", st["BodyLine"]),
                Paragraph("2. Tab Carica Papaya Leaf Extract 1100 mg - 1 tablet TID after meals x 7 days", st["BodyLine"]),
                Paragraph("3. Oral Rehydration Salts (ORS) - 2 liters daily x 7 days", st["BodyLine"]),
                Paragraph("4. Repeat CBC & Platelet Count after 5 days.", st["BodyLine"]),
            ]
        ],
    )

    # 7. Diagnostic Laboratory Report
    p7_path = OUT_DIR / "07_diagnostic_lab_report.pdf"
    _build_pdf(
        p7_path,
        [
            [
                Paragraph("DIAGNOSTIC PATHOLOGY & LABORATORY REPORT", st["DocTitle"]),
                Paragraph("Laboratory Name: MetroPath Diagnostics Lab", st["BodyLine"]),
                Paragraph("Patient Name: Aarav Sharma", st["BodyLine"]),
                Paragraph("Referred By: Dr. Meera Nair", st["BodyLine"]),
                Paragraph("Report Number: LAB-2026-7781", st["BodyLine"]),
                Paragraph("Collection Date: 2026-05-10", st["BodyLine"]),
                Paragraph("Investigation: Complete Hemogram & Dengue NS1 Antigen Panel", st["BodyLine"]),
                Paragraph("Dengue NS1 Antigen (ELISA): POSITIVE / REACTIVE (Reference Range: Non-Reactive)", st["BodyLine"]),
                Paragraph("Hemoglobin: 14.2 g/dL (Reference Range: 13.0 - 17.0 g/dL)", st["BodyLine"]),
                Paragraph("Platelet Count: 62,000 /uL (Reference Range: 150,000 - 410,000 /uL)", st["BodyLine"]),
                Paragraph("Hematocrit (PCV): 44.5% (Reference Range: 40 - 50%)", st["BodyLine"]),
                Paragraph("Conclusion: Acute Dengue NS1 Reactive with moderate thrombocytopenia.", st["BodyLine"]),
                Paragraph("Total Amount: INR 2,400.00", st["BodyLine"]),
            ]
        ],
    )

    # 8. CT Scan Report
    p8_path = OUT_DIR / "08_ct_scan_report.pdf"
    _build_pdf(
        p8_path,
        [
            [
                Paragraph("RADIOLOGY & CT SCAN DIAGNOSTIC REPORT", st["DocTitle"]),
                Paragraph("Diagnostic Name: Apex Radiology Diagnostics", st["BodyLine"]),
                Paragraph("Patient Name: Aarav Sharma", st["BodyLine"]),
                Paragraph("Radiologist: Dr. Vikram Rao", st["BodyLine"]),
                Paragraph("Report Number: CT-2026-9910", st["BodyLine"]),
                Paragraph("Scan Date: 2026-05-11", st["BodyLine"]),
                Paragraph("Modality: HRCT Chest and Upper Abdomen", st["BodyLine"]),
                Paragraph(
                    "Findings: Lung parenchyma demonstrates clear bronchovascular markings without focal consolidation. "
                    "Minimal bilateral dependent pleural effusion (right > left) measuring 8 mm thickness.",
                    st["BodyLine"],
                ),
                Paragraph(
                    "Impression: Mild bilateral pleural effusion secondary to viral dengue serositis; no pneumonia.",
                    st["BodyLine"],
                ),
                Paragraph("Total Amount: INR 6,500.00", st["BodyLine"]),
            ]
        ],
    )

    # 9. Pharmacy Invoice
    p9_path = OUT_DIR / "09_pharmacy_invoice.pdf"
    _build_pdf(
        p9_path,
        [
            [
                Paragraph("RETAIL PHARMACY & CHEMIST TAX INVOICE", st["DocTitle"]),
                Paragraph("Hospital Name: Sunrise Pharmacy & Health Care", st["BodyLine"]),
                Paragraph("Patient Name: Aarav Sharma", st["BodyLine"]),
                Paragraph("Doctor Name: Dr. Meera Nair", st["BodyLine"]),
                Paragraph("Invoice Number: PHM-2026-3312", st["BodyLine"]),
                Paragraph("Invoice Date: 2026-05-15", st["BodyLine"]),
                Paragraph("1. Tablet Dolo 650mg | Batch No: B2601 | Expiry: 11/2027 | Qty: 2 Strips | MRP: INR 120.00", st["BodyLine"]),
                Paragraph("2. Capsule Caripill 1100mg | Batch No: C9912 | Expiry: 08/2027 | Qty: 2 Boxes | MRP: INR 1,080.00", st["BodyLine"]),
                Paragraph("3. Sachets Electral ORS | Batch No: E4410 | Expiry: 06/2027 | Qty: 15 | MRP: INR 360.00", st["BodyLine"]),
                Paragraph("4. Capsule Pantoprazole 40mg | Batch No: P1108 | Expiry: 09/2027 | Qty: 2 Strips | MRP: INR 300.00", st["BodyLine"]),
                Paragraph("Grand Total: INR 1,860.00", st["BodyLine"]),
                Paragraph("Paid Amount: INR 1,860.00", st["BodyLine"]),
            ]
        ],
    )

    # 10. Claim Application Form
    p10_path = OUT_DIR / "10_claim_application_form.pdf"
    _build_pdf(
        p10_path,
        [
            [
                Paragraph("HEALTH INSURANCE CLAIM FORM - PART A & PART B", st["DocTitle"]),
                Paragraph("Insured Details & Declaration (Synthetic Test Form)", st["SectionHdr"]),
                Paragraph("Policy Number: SYN-POL-2026-1001", st["BodyLine"]),
                Paragraph("Patient Name: Aarav Sharma", st["BodyLine"]),
                Paragraph("Hospital Name: Sunrise Multispeciality Hospital", st["BodyLine"]),
                Paragraph("Doctor Name: Dr. Meera Nair", st["BodyLine"]),
                Paragraph("Reg Number: CLMFRM-2026-101", st["BodyLine"]),
                Paragraph("Date of Admission: 2026-05-10", st["BodyLine"]),
                Paragraph("Date of Discharge: 2026-05-14", st["BodyLine"]),
                Paragraph("Final Diagnosis: Acute Dengue Fever with Thrombocytopenia", st["BodyLine"]),
                Paragraph("Total Amount: INR 85,000.00", st["BodyLine"]),
            ]
        ],
    )

    # 11. Claim Rejection Letter
    p11_path = OUT_DIR / "11_claim_rejection_letter.pdf"
    _build_pdf(
        p11_path,
        [
            [
                Paragraph("CLAIM REPUDIATION / DENIAL OF CLAIM LETTER", st["DocTitle"]),
                Paragraph("Insurer: Star Shield Synthetic Health Insurance Ltd", st["BodyLine"]),
                Paragraph("Report Number: REJ-2026-4401", st["BodyLine"]),
                Paragraph("Date: 2026-05-25", st["BodyLine"]),
                Paragraph("Policy Number: SYN-POL-2026-1001", st["BodyLine"]),
                Paragraph("Patient Name: Aarav Sharma", st["BodyLine"]),
                Paragraph("Hospital Name: Sunrise Multispeciality Hospital", st["BodyLine"]),
                Paragraph("Total Amount: INR 85,000.00", st["BodyLine"]),
                Paragraph(
                    "Subject: Claim Rejected / Repudiated under Clause 6.2 (Deficiency of Mandatory Documents)",
                    st["SectionHdr"],
                ),
                Paragraph(
                    "We regret to inform you that your reimbursement claim for INR 85,000.00 regarding hospitalization "
                    "from 2026-05-10 to 2026-05-14 stands repudiated due to non-submission of the original treating "
                    "doctor prescription and itemized inpatient pharmacy breakup within the stipulated query timeline. "
                    "You may submit a written representation / appeal within 30 days with supporting documents.",
                    st["BodyLine"],
                ),
            ]
        ],
    )

    # 12. Scanned Image-Based Medical Document (.jpg AND zero-text scanned .pdf)
    p12_jpg_path = OUT_DIR / "12_scanned_payment_receipt.jpg"
    p12_pdf_path = OUT_DIR / "12b_scanned_payment_receipt_image_pdf.pdf"
    img = Image.new("RGB", (1240, 900), color=(252, 251, 247))
    draw = ImageDraw.Draw(img)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 30)
        font_body = ImageFont.truetype("arial.ttf", 23)
        font_warn = ImageFont.truetype("arial.ttf", 17)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_body = ImageFont.load_default()
        font_warn = ImageFont.load_default()

    draw.text((50, 30), WATERMARK, fill=(200, 30, 30), font=font_warn)
    draw.text((50, 80), "PAYMENT RECEIPT - FINAL SETTLEMENT", fill=(15, 23, 42), font=font_hdr)
    receipt_lines = [
        "Hospital Name: Sunrise Multispeciality Hospital",
        "Receipt No: RCP-2026-8801",
        "Receipt Date: 2026-05-14",
        "Patient Name: Aarav Sharma",
        "Policy Number: SYN-POL-2026-1001",
        "Received with thanks via UPI Transaction ID: SYN9988776655",
        "Total Amount: INR 85000.00",
        "Paid Amount: INR 85000.00",
    ]
    y = 160
    for ln in receipt_lines:
        draw.text((50, y), ln, fill=(20, 20, 20), font=font_body)
        y += 58
    img.save(p12_jpg_path, format="JPEG", quality=92)

    # Embed JPEG into a zero-native-text PDF to force PyMuPDF scanned-page OCR branch
    scanned_pdf = fitz.open()
    spage = scanned_pdf.new_page(width=595, height=842)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    spage.insert_image(fitz.Rect(20, 40, 575, 460), stream=buf.getvalue())
    scanned_pdf.save(str(p12_pdf_path))
    scanned_pdf.close()

    # 13. Multi-Page PDF (4 pages)
    p13_path = OUT_DIR / "13_multipage_hospital_case.pdf"
    _build_pdf(
        p13_path,
        [
            [
                Paragraph("MULTIPAGE INPATIENT RECORD - PAGE 1: ADMISSION NOTE", st["DocTitle"]),
                Paragraph("Hospital Name: Apex Heart and Medical Centre", st["BodyLine"]),
                Paragraph("Patient Name: Rohan Verma", st["BodyLine"]),
                Paragraph("Policy Number: SYN-POL-2026-2002", st["BodyLine"]),
                Paragraph("Doctor Name: Dr. Arvind Kulkarni", st["BodyLine"]),
                Paragraph("Date of Admission: 2026-06-02", st["BodyLine"]),
                Paragraph("Date of Discharge: 2026-06-06", st["BodyLine"]),
                Paragraph("Final Diagnosis: Acute Appendicitis - Laparoscopic Appendectomy", st["BodyLine"]),
            ],
            [
                Paragraph("PAGE 2: OPERATIVE & CLINICAL PROGRESS NOTES", st["SectionHdr"]),
                Paragraph(
                    "Emergency laparoscopic appendectomy performed under general anesthesia on 2026-06-02. "
                    "Intraoperative findings showed acutely inflamed non-perforated appendix. Post-op recovery uneventful.",
                    st["BodyLine"],
                ),
            ],
            [
                Paragraph("PAGE 3: CONSOLIDATED HOSPITAL BILL SUMMARY", st["SectionHdr"]),
                Paragraph("Bill Number: INV-APEX-2026-909", st["BodyLine"]),
                Paragraph("Bill Date: 2026-06-06", st["BodyLine"]),
                Paragraph("Room Charges (4 Days @ INR 4,500/day): INR 18,000.00", st["BodyLine"]),
                Paragraph("Operation Theatre & Surgeon Charges: INR 92,000.00", st["BodyLine"]),
                Paragraph("Anesthesia, Medicines & Diagnostics: INR 32,500.00", st["BodyLine"]),
                Paragraph("Total Bill: INR 142,500.00", st["BodyLine"]),
                Paragraph("Paid Amount: INR 142,500.00", st["BodyLine"]),
            ],
            [
                Paragraph("PAGE 4: DISCHARGE SUMMARY & FOLLOW-UP", st["SectionHdr"]),
                Paragraph(
                    "Discharged on 2026-06-06 on oral antibiotics and analgesics. Suture site healthy. "
                    "Follow up in Surgical OPD after 7 days.",
                    st["BodyLine"],
                ),
            ],
        ],
    )

    # 14. Corrupted / Invalid PDFs
    p14_corrupt_path = OUT_DIR / "14_corrupted_invalid.pdf"
    p14_corrupt_path.write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog /BrokenStream >>>\n%%TRUNCATED_CORRUPT")

    p14_bad_magic = OUT_DIR / "14b_invalid_magic_signature.pdf"
    p14_bad_magic.write_bytes(b"NOT_A_PDF_HEADER_SYNTHETIC_NEGATIVE_TEST")

    ground_truth = {
        "synthetic_disclaimer": WATERMARK,
        "policies": {
            "01_health_insurance_policy_standard.pdf": {
                "insurer_name": "Star Shield Synthetic Health Insurance Ltd",
                "policy_number": "SYN-POL-2026-1001",
                "policy_type": "family_floater",
                "effective_from": "2026-01-01",
                "effective_to": "2026-12-31",
                "sum_insured_inr": 500000.0,
                "premium_inr": 18500.0,
                "copayment_percent": 10.0,
                "deductible_inr": 5000.0,
                "room_rent_limit_type": "percent_of_sum_insured",
                "room_rent_limit_value": 1.0,
                "icu_limit_value": 10000.0,
                "pre_hosp_days": 30,
                "post_hosp_days": 60,
                "opd_covered": True,
                "opd_limit_inr": 15000.0,
                "daycare_covered": True,
                "ambulance_limit_inr": 3000.0,
                "no_claim_bonus_percent": 20.0,
                "claim_submission_deadline_days": 15,
            },
            "02_policy_exclusions_waiting_periods.pdf": {
                "insurer_name": "BharatCare Synthetic General Insurance Co",
                "policy_number": "SYN-POL-2026-2002",
                "policy_type": "individual",
                "effective_from": "2026-01-01",
                "effective_to": "2026-12-31",
                "sum_insured_inr": 300000.0,
                "premium_inr": 11200.0,
                "copayment_percent": 20.0,
                "deductible_inr": 10000.0,
                "room_rent_limit_type": "fixed_per_day",
                "room_rent_limit_value": 3000.0,
                "icu_limit_value": 6000.0,
                "pre_hosp_days": 30,
                "post_hosp_days": 60,
                "opd_covered": False,
                "daycare_covered": True,
                "ambulance_limit_inr": 1500.0,
                "no_claim_bonus_percent": 10.0,
                "claim_submission_deadline_days": 15,
            },
        },
        "documents": {
            "03_hospital_discharge_summary.pdf": {
                "expected_type": "discharge_summary",
                "page_count": 1,
                "is_scanned": False,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "hospital_name": "Sunrise Multispeciality Hospital",
                    "doctor_name": "Dr. Meera Nair",
                    "admission_date": "2026-05-10",
                    "discharge_date": "2026-05-14",
                    "diagnosis": "Acute Dengue Fever with Thrombocytopenia",
                    "policy_number": "SYN-POL-2026-1001",
                },
            },
            "04_hospital_final_bill.pdf": {
                "expected_type": "hospital_bill",
                "page_count": 1,
                "is_scanned": False,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "hospital_name": "Sunrise Multispeciality Hospital",
                    "doctor_name": "Dr. Meera Nair",
                    "invoice_number": "INV-HOSP-2026-501",
                    "invoice_date": "2026-05-14",
                    "admission_date": "2026-05-10",
                    "discharge_date": "2026-05-14",
                    "total_amount_inr": "85000.00",
                    "paid_amount_inr": "85000.00",
                    "policy_number": "SYN-POL-2026-1001",
                },
            },
            "05_itemized_medical_invoice.pdf": {
                "expected_type": "medical_invoice",
                "page_count": 1,
                "is_scanned": False,
                "min_line_items": 6,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "hospital_name": "Sunrise Multispeciality Hospital",
                    "doctor_name": "Dr. Meera Nair",
                    "invoice_number": "INV-ITEM-2026-502",
                    "invoice_date": "2026-05-14",
                    "total_amount_inr": "85000.00",
                    "paid_amount_inr": "85000.00",
                },
            },
            "06_doctor_prescription.pdf": {
                "expected_type": "prescription",
                "page_count": 1,
                "is_scanned": False,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "doctor_name": "Dr. Meera Nair",
                    "invoice_date": "2026-05-14",
                },
            },
            "07_diagnostic_lab_report.pdf": {
                "expected_type": "diagnostic_report",
                "page_count": 1,
                "is_scanned": False,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "hospital_name": "MetroPath Diagnostics Lab",
                    "doctor_name": "Dr. Meera Nair",
                    "invoice_number": "LAB-2026-7781",
                    "invoice_date": "2026-05-10",
                    "total_amount_inr": "2400.00",
                },
            },
            "08_ct_scan_report.pdf": {
                "expected_type": "diagnostic_report",
                "page_count": 1,
                "is_scanned": False,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "hospital_name": "Apex Radiology Diagnostics",
                    "doctor_name": "Dr. Vikram Rao",
                    "invoice_number": "CT-2026-9910",
                    "invoice_date": "2026-05-11",
                    "total_amount_inr": "6500.00",
                },
            },
            "09_pharmacy_invoice.pdf": {
                "expected_type": "pharmacy_bill",
                "page_count": 1,
                "is_scanned": False,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "doctor_name": "Dr. Meera Nair",
                    "invoice_number": "PHM-2026-3312",
                    "invoice_date": "2026-05-15",
                    "total_amount_inr": "1860.00",
                    "paid_amount_inr": "1860.00",
                },
            },
            "10_claim_application_form.pdf": {
                "expected_type": "claim_form",
                "page_count": 1,
                "is_scanned": False,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "hospital_name": "Sunrise Multispeciality Hospital",
                    "doctor_name": "Dr. Meera Nair",
                    "admission_date": "2026-05-10",
                    "discharge_date": "2026-05-14",
                    "total_amount_inr": "85000.00",
                    "policy_number": "SYN-POL-2026-1001",
                },
            },
            "11_claim_rejection_letter.pdf": {
                "expected_type": "rejection_letter",
                "page_count": 1,
                "is_scanned": False,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "hospital_name": "Sunrise Multispeciality Hospital",
                    "invoice_number": "REJ-2026-4401",
                    "invoice_date": "2026-05-25",
                    "total_amount_inr": "85000.00",
                    "policy_number": "SYN-POL-2026-1001",
                },
            },
            "12_scanned_payment_receipt.jpg": {
                "expected_type": "payment_receipt",
                "page_count": 1,
                "is_scanned": True,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "invoice_number": "RCP-2026-8801",
                    "total_amount_inr": "85000.00",
                    "paid_amount_inr": "85000.00",
                    "policy_number": "SYN-POL-2026-1001",
                },
            },
            "12b_scanned_payment_receipt_image_pdf.pdf": {
                "expected_type": "payment_receipt",
                "page_count": 1,
                "is_scanned": True,
                "fields": {
                    "patient_name": "Aarav Sharma",
                    "invoice_number": "RCP-2026-8801",
                    "total_amount_inr": "85000.00",
                },
            },
            "13_multipage_hospital_case.pdf": {
                "expected_type": "discharge_summary",
                "page_count": 4,
                "is_scanned": False,
                "fields": {
                    "patient_name": "Rohan Verma",
                    "hospital_name": "Apex Heart and Medical Centre",
                    "doctor_name": "Dr. Arvind Kulkarni",
                    "admission_date": "2026-06-02",
                    "discharge_date": "2026-06-06",
                    "invoice_number": "INV-APEX-2026-909",
                    "total_amount_inr": "142500.00",
                    "policy_number": "SYN-POL-2026-2002",
                },
            },
        },
        "negative_files": [
            "14_corrupted_invalid.pdf",
            "14b_invalid_magic_signature.pdf",
        ],
    }

    gt_path = OUT_DIR / "ground_truth.json"
    gt_path.write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")
    return ground_truth


if __name__ == "__main__":
    gt = generate_all()
    files = sorted(p.name for p in OUT_DIR.iterdir())
    print(f"Generated {len(files)} files in {OUT_DIR}:")
    for f in files:
        print(" -", f)
