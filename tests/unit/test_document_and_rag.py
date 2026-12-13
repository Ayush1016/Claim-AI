from __future__ import annotations

import io

import pytest
from reportlab.pdfgen import canvas

from app.extraction.extractor import classify_document, extract_structured_fields
from app.ingestion.validator import validate_upload_bytes
from app.ocr.processor import parse_document_bytes
from app.rag.chunker import chunk_document_pages
from app.rag.policy_parser import parse_policy_document


def _make_pdf_bytes(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 780
    for line in lines:
        c.drawString(40, y, line)
        y -= 18
    c.save()
    return buf.getvalue()


@pytest.mark.unit
def test_upload_validation_rejects_empty_and_unsupported() -> None:
    with pytest.raises(ValueError, match="empty"):
        validate_upload_bytes("empty.pdf", b"")

    with pytest.raises(ValueError, match="Unsupported"):
        validate_upload_bytes("script.exe", b"MZ12345")

    with pytest.raises(ValueError, match="Invalid PDF"):
        validate_upload_bytes("fake.pdf", b"NOT_A_PDF")


@pytest.mark.unit
def test_pdf_parsing_extraction_and_policy_normalization() -> None:
    pol_pdf = _make_pdf_bytes(
        [
            "POLICY SCHEDULE",
            "Insurer: Bharati Suraksha Health Insurance",
            "Policy Number: POL-2026-9988",
            "Policy Period: 2026-01-01 to 2026-12-31",
            "Sum Insured: INR 500000",
            "Co-payment: 10%",
            "Deductible: INR 5000",
            "Room Rent Limit: 1% of Sum Insured",
            "Pre-hospitalization: 30 days",
            "Post-hospitalization: 60 days",
            "OPD Coverage: Covered up to INR 10000",
            "Daycare Procedures: Covered",
        ]
    )
    parsed = parse_document_bytes(pol_pdf, "application/pdf")
    assert parsed.page_count == 1
    assert parsed.is_scanned is False

    pol_data = parse_policy_document(parsed)
    assert pol_data.insurer_name == "Bharati Suraksha Health Insurance"
    assert pol_data.policy_number == "POL-2026-9988"
    assert str(pol_data.sum_insured_inr) == "500000"
    assert str(pol_data.copayment_percent) == "10"
    assert pol_data.pre_hosp_days == 30
    assert pol_data.opd_covered is True

    chunks = chunk_document_pages(parsed, document_type="policy_schedule")
    assert len(chunks) >= 1


@pytest.mark.unit
def test_invoice_classification_and_field_extraction() -> None:
    inv_pdf = _make_pdf_bytes(
        [
            "TAX INVOICE / HOSPITAL BILL",
            "Hospital Name: City Care Hospital",
            "Patient Name: Meera Nair",
            "Invoice No: INV-2026-441",
            "Invoice Date: 2026-05-10",
            "Grand Total: INR 42500",
        ]
    )
    parsed = parse_document_bytes(inv_pdf, "application/pdf")
    doc_type, conf = classify_document(parsed.pages[0].raw_text, "bill.pdf")
    assert doc_type in {"hospital_bill", "medical_invoice"}
    assert conf > 0.5

    fields = {f.field_name: f.field_value for f in extract_structured_fields(parsed)}
    assert fields["patient_name"] == "Meera Nair"
    assert fields["invoice_number"] == "INV-2026-441"
    assert fields["total_amount_inr"] == "42500"
