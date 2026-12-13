from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.ocr.processor import DocumentParseResult

DOC_TYPE_KEYWORDS: list[tuple[str, list[str]]] = [
    ("rejection_letter", ["claim repudiation", "claim rejected", "rejection", "repudiated", "denial of claim"]),
    ("policy_schedule", ["policy schedule", "sum insured", "waiting period", "co-payment", "policy wordings", "irdai"]),
    ("policy_endorsement", ["endorsement", "amendment to policy"]),
    ("discharge_summary", ["discharge summary", "date of admission", "date of discharge", "final diagnosis", "course in hospital"]),
    ("pharmacy_bill", ["pharmacy", "chemist", "tablet", "capsule", "batch no", "expiry", "mrp"]),
    ("diagnostic_report", ["laboratory", "pathology", "radiology", "ct scan", "mri", "diagnostic report", "reference range"]),
    ("prescription", ["rx", "prescription", "advise", "dosage", "reg. no"]),
    ("payment_receipt", ["payment receipt", "receipt no", "received with thanks", "upi", "transaction id"]),
    ("claim_form", ["claim form", "part a", "part b", "insured details"]),
    ("hospital_bill", ["hospital bill", "inpatient bill", "room charges", "icu charges", "total bill", "net payable"]),
    ("medical_invoice", ["invoice", "tax invoice", "bill no", "grand total", "total amount"]),
]


@dataclass
class ExtractedFieldItem:
    field_name: str
    field_value: str | None
    page_number: int | None
    source_excerpt: str | None
    confidence: float
    needs_review: bool


def classify_document(text: str, filename: str = "") -> tuple[str, float]:
    """Classify document type using keyword scoring with filename tie-breaker."""
    combined = f"{filename} {text}".lower()
    best_type = "unknown"
    best_hits = 0
    for doc_type, keywords in DOC_TYPE_KEYWORDS:
        hits = sum(1 for kw in keywords if kw in combined)
        if hits > best_hits:
            best_hits = hits
            best_type = doc_type
    if best_hits == 0:
        return "unknown", 0.30
    confidence = min(0.98, 0.55 + 0.12 * best_hits)
    return best_type, round(confidence, 3)


FIELD_PATTERNS: dict[str, list[re.Pattern[str]]] = {
    "patient_name": [
        re.compile(r"(?:Patient\s*Name|Name\s*of\s*Patient|Pt\.?\s*Name)\s*[:\-]?\s*([A-Za-z .]{3,60})", re.IGNORECASE),
        re.compile(r"\bName\s*[:\-]\s*(?:Mr\.?|Mrs\.?|Ms\.?|Master|Baby)?\s*([A-Za-z .]{3,50}?)(?=\s{2,}|\s+(?:Age|Sex|Gender|DOB|Date|ID|Ref)|\n|$)", re.IGNORECASE),
    ],
    "hospital_name": [
        re.compile(r"(?:Hospital|Centre|Center|Clinic|Diagnostic|Laboratory)\s*Name\s*[:\-]\s*([A-Za-z0-9 &.,'-]{3,80})", re.IGNORECASE),
        re.compile(r"([A-Z][A-Za-z0-9 &.,'-]{2,60}\s+(?:Hospital|Medical Centre|Medical Center|Clinic|Diagnostics?|Imaging|Scans?|Health\s*Care|Labs?))", re.IGNORECASE),
    ],
    "doctor_name": [
        re.compile(r"(?:Doctor|Consultant|Ref(?:erred)?\s*By|Radiologist|Dr\.?)\s*(?:Name)?\s*[:\-]?\s*(Dr\.?\s*[A-Za-z .]{3,50}?)(?=\s{2,}|\n|$)", re.IGNORECASE),
        re.compile(r"\b(Dr\.?\s+[A-Z][A-Za-z .]{3,40}?)(?=\s{2,}|,|\n|$)"),
    ],
    "invoice_number": [
        re.compile(r"(?:Invoice|Bill|Receipt|Report|Lab|UHID|Reg(?:istration)?)\s*(?:No\.?|Number|ID|#)\s*[:\-]?\s*([A-Z0-9/-]{3,32})", re.IGNORECASE),
    ],
    "invoice_date": [
        re.compile(r"(?:Invoice|Bill|Receipt|Report|Study|Scan|Collection)?\s*Date\s*[:\-]?\s*(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})", re.IGNORECASE),
    ],
    "admission_date": [
        re.compile(r"(?:Date\s*of\s*Admission|Admission\s*Date|DOA)\s*[:\-]\s*(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2})", re.IGNORECASE),
    ],
    "discharge_date": [
        re.compile(r"(?:Date\s*of\s*Discharge|Discharge\s*Date|DOD)\s*[:\-]\s*(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2})", re.IGNORECASE),
    ],
    "modality_or_test": [
        re.compile(r"(?:Study|Examination|Investigation|Test\s*Name|Procedure|Modality)\s*[:\-]\s*([^\n]{3,120})", re.IGNORECASE),
        re.compile(r"\b((?:NCCT|CECT|HRCT|CT\s*SCAN|MRI)\s+[A-Za-z0-9 &/()-]{3,80})", re.IGNORECASE),
    ],
    "diagnosis": [
        re.compile(r"(?:Final\s*Diagnosis|Diagnosis|Impression|Conclusion|Opinion)\s*[:\-]?\s*([^\n]{4,180})", re.IGNORECASE),
    ],
    "total_amount_inr": [
        re.compile(r"(?:Grand\s*Total|Total\s*Bill|Total\s*Amount|Net\s*Payable|Amount)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)", re.IGNORECASE),
    ],
    "paid_amount_inr": [
        re.compile(r"(?:Paid\s*Amount|Amount\s*Paid)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)", re.IGNORECASE),
    ],
    "policy_number": [
        re.compile(r"Policy\s*(?:No\.?|Number)\s*[:\-]?\s*([A-Z0-9/-]{5,32})", re.IGNORECASE),
    ],
}


def extract_structured_fields(parse_result: DocumentParseResult) -> list[ExtractedFieldItem]:
    """Extract key healthcare/billing fields with page provenance and confidence."""
    extracted: list[ExtractedFieldItem] = []
    seen_fields: set[str] = set()

    for page in parse_result.pages:
        text = page.raw_text
        base_conf = page.ocr_confidence if page.ocr_confidence is not None else 0.85

        for field_name, patterns in FIELD_PATTERNS.items():
            if field_name in seen_fields:
                continue
            for pat in patterns:
                m = pat.search(text)
                if m:
                    val = m.group(1).strip().rstrip(".,;")
                    if field_name.endswith("_inr"):
                        val = val.replace(",", "")
                    conf = round(min(0.98, max(0.35, float(base_conf) * 0.95)), 3)
                    start_idx = max(0, m.start() - 20)
                    end_idx = min(len(text), m.end() + 30)
                    excerpt = text[start_idx:end_idx].replace("\n", " ").strip()
                    extracted.append(
                        ExtractedFieldItem(
                            field_name=field_name,
                            field_value=val,
                            page_number=page.page_number,
                            source_excerpt=excerpt,
                            confidence=conf,
                            needs_review=conf < 0.75,
                        )
                    )
                    seen_fields.add(field_name)
                    break

    return extracted


def extract_bill_line_items(parse_result: DocumentParseResult) -> list[dict[str, Any]]:
    """Parse bill line items from extracted tables or text lines."""
    items: list[dict[str, Any]] = []
    for page in parse_result.pages:
        for table in page.tables:
            if len(table) < 2:
                continue
            headers = [h.lower() for h in table[0]]
            if any(k in " ".join(headers) for k in ("description", "item", "particular", "service", "amount")):
                for row in table[1:]:
                    if len(row) >= 2 and any(cell.strip() for cell in row):
                        items.append(
                            {
                                "page_number": page.page_number,
                                "raw_row": row,
                                "description": row[0],
                                "amount_str": row[-1].replace(",", "").replace("₹", "").replace("Rs.", "").strip(),
                            }
                        )
    return items
