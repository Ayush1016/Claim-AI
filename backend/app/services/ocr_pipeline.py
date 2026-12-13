from __future__ import annotations

import hashlib
import io
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import fitz  # PyMuPDF
import numpy as np
import pdfplumber
import pytesseract
from PIL import Image

from app.core.config import get_settings
from app.core.logging import get_logger
from app.core.metrics import OCR_DURATION_SECONDS

logger = get_logger("claimai.ocr")

ALLOWED_MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}

MAX_IMAGE_PIXELS = 50_000_000


@dataclass
class ValidatedUpload:
    filename: str
    mime_type: str
    size_bytes: int
    sha256_hash: str
    extension: str


@dataclass
class PageResult:
    page_number: int
    raw_text: str
    ocr_applied: bool
    ocr_confidence: float | None
    tables: list[list[list[str]]] = field(default_factory=list)


@dataclass
class DocumentParseResult:
    page_count: int
    is_scanned: bool
    ocr_engine: str
    average_confidence: float
    pages: list[PageResult]


@dataclass
class ExtractedFieldItem:
    field_name: str
    field_value: str | None
    page_number: int | None
    source_excerpt: str | None
    confidence: float
    needs_review: bool


def validate_upload_bytes(filename: str, data: bytes) -> ValidatedUpload:
    """Validate file extension, magic bytes, size, and decompression bomb limits."""
    settings = get_settings()
    if not data:
        raise ValueError("Uploaded file is empty")

    if len(data) > settings.max_upload_bytes:
        raise ValueError(
            f"File exceeds maximum allowed size of {settings.max_upload_size_mb} MB"
        )

    safe_name = Path(filename.replace("\\", "/")).name.strip()
    if not safe_name or safe_name in {".", ".."}:
        raise ValueError("Invalid filename")

    lower_name = safe_name.lower()
    ext = ""
    for allowed_ext in ALLOWED_MIME_BY_EXT:
        if lower_name.endswith(allowed_ext):
            ext = allowed_ext
            break
    if not ext:
        raise ValueError("Unsupported file type. Allowed: PDF, PNG, JPG, JPEG, TIFF")

    mime_type = ALLOWED_MIME_BY_EXT[ext]

    if ext == ".pdf":
        if not data.startswith(b"%PDF"):
            raise ValueError("Invalid PDF file signature")
    elif ext == ".png":
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("Invalid PNG file signature")
    elif ext in {".jpg", ".jpeg"}:
        if not data.startswith(b"\xff\xd8\xff"):
            raise ValueError("Invalid JPEG file signature")
    elif ext in {".tif", ".tiff"}:
        if not (data.startswith(b"II*\x00") or data.startswith(b"MM\x00*")):
            raise ValueError("Invalid TIFF file signature")

    if ext != ".pdf":
        Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.verify()
        except Exception as exc:
            raise ValueError(f"Corrupted or unsafe image file: {exc}") from exc

    sha256 = hashlib.sha256(data).hexdigest()
    return ValidatedUpload(
        filename=safe_name,
        mime_type=mime_type,
        size_bytes=len(data),
        sha256_hash=sha256,
        extension=ext,
    )


@lru_cache(maxsize=1)
def _get_rapid_ocr():
    try:
        from rapidocr_onnxruntime import RapidOCR

        return RapidOCR()
    except Exception as exc:
        logger.warning("rapidocr_unavailable", error=str(exc))
        return None


def preprocess_image_for_ocr(image_bytes: bytes) -> Image.Image:
    """Apply grayscale conversion, denoising, and adaptive thresholding via OpenCV."""
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        return Image.open(io.BytesIO(image_bytes)).convert("L")
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    denoised = cv2.medianBlur(gray, 3)
    thresh = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11
    )
    return Image.fromarray(thresh)


def run_rapid_ocr(image_bytes: bytes) -> tuple[str, float, str]:
    """Run local ONNX neural OCR (RapidOCR) directly on image bytes."""
    engine = _get_rapid_ocr()
    if engine is None:
        return "", 0.0, "unavailable"
    try:
        pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        if pil_img.width < 900:
            scale = 900 / max(1, pil_img.width)
            pil_img = pil_img.resize(
                (int(pil_img.width * scale), int(pil_img.height * scale)),
                Image.Resampling.LANCZOS,
            )
        img_np = np.array(pil_img)
        result, _ = engine(img_np)
        if not result:
            return "", 0.0, "rapidocr_onnx"

        lines_with_pos: list[tuple[float, float, str, float]] = []
        for item in result:
            box, text, score = item[0], str(item[1]).strip(), float(item[2])
            if not text:
                continue
            y_top = float(min(pt[1] for pt in box))
            x_left = float(min(pt[0] for pt in box))
            lines_with_pos.append((y_top, x_left, text, score))

        lines_with_pos.sort(key=lambda r: (round(r[0] / 14.0), r[1]))

        assembled_lines: list[str] = []
        current_row_bucket: int | None = None
        current_row_parts: list[str] = []
        confs: list[float] = []

        for y_top, _, txt, sc in lines_with_pos:
            bucket = round(y_top / 14.0)
            confs.append(sc)
            if current_row_bucket is None or bucket == current_row_bucket:
                current_row_bucket = bucket
                current_row_parts.append(txt)
            else:
                assembled_lines.append("  ".join(current_row_parts))
                current_row_bucket = bucket
                current_row_parts = [txt]
        if current_row_parts:
            assembled_lines.append("  ".join(current_row_parts))

        mean_conf = round(sum(confs) / len(confs), 3) if confs else 0.0
        return "\n".join(assembled_lines), mean_conf, "rapidocr_onnx"
    except Exception as exc:
        logger.warning("rapidocr_execution_error", error=str(exc))
        return "", 0.0, "unavailable"


def run_ocr_on_image_bytes(image_bytes: bytes) -> tuple[str, float, str]:
    """Run local OCR: prefers RapidOCR ONNX, falls back to Tesseract."""
    text, conf, engine_name = run_rapid_ocr(image_bytes)
    if text:
        return text, conf, engine_name

    settings = get_settings()
    pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
    try:
        pil_image = preprocess_image_for_ocr(image_bytes)
        data = pytesseract.image_to_data(pil_image, output_type=pytesseract.Output.DICT)
        words: list[str] = []
        confs: list[float] = []
        for w_text, w_conf in zip(data.get("text", []), data.get("conf", []), strict=False):
            t = (w_text or "").strip()
            if t:
                words.append(t)
            try:
                c = float(w_conf)
                if c >= 0:
                    confs.append(c / 100.0)
            except (TypeError, ValueError):
                continue
        mean_conf = round(sum(confs) / len(confs), 3) if confs else 0.0
        if words:
            return " ".join(words), mean_conf, "tesseract"
    except Exception:
        pass

    return "", 0.0, "unavailable"


def parse_document_bytes(data: bytes, mime_type: str) -> DocumentParseResult:
    """Parse PDF or image bytes into page-level text, tables, and OCR provenance."""
    start = time.perf_counter()
    settings = get_settings()

    if mime_type != "application/pdf":
        text, conf, engine_used = run_ocr_on_image_bytes(data)
        OCR_DURATION_SECONDS.observe(time.perf_counter() - start)
        return DocumentParseResult(
            page_count=1,
            is_scanned=True,
            ocr_engine=engine_used,
            average_confidence=conf,
            pages=[
                PageResult(
                    page_number=1,
                    raw_text=text,
                    ocr_applied=True,
                    ocr_confidence=conf,
                    tables=[],
                )
            ],
        )

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        raise ValueError(f"Corrupted or unreadable PDF: {exc}") from exc

    if doc.page_count == 0:
        raise ValueError("PDF contains zero pages")
    if doc.page_count > settings.max_pdf_pages:
        raise ValueError(f"PDF exceeds maximum page limit of {settings.max_pdf_pages}")

    tables_by_page: dict[int, list[list[list[str]]]] = {}
    try:
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for idx, page in enumerate(pdf.pages, start=1):
                extracted_tables = page.extract_tables() or []
                clean_tables: list[list[list[str]]] = []
                for tbl in extracted_tables:
                    clean_rows = [[str(cell or "").strip() for cell in row] for row in tbl if row]
                    if clean_rows:
                        clean_tables.append(clean_rows)
                tables_by_page[idx] = clean_tables
    except Exception as exc:
        logger.warning("pdfplumber_table_extraction_failed", error=str(exc))

    pages: list[PageResult] = []
    scanned_pages = 0
    confidences: list[float] = []
    ocr_engine_used = "pymupdf_native"

    for idx in range(doc.page_count):
        page = doc[idx]
        page_num = idx + 1
        native_text = (page.get_text("text") or "").strip()

        if len(native_text) >= 40:
            pages.append(
                PageResult(
                    page_number=page_num,
                    raw_text=native_text,
                    ocr_applied=False,
                    ocr_confidence=0.98,
                    tables=tables_by_page.get(page_num, []),
                )
            )
            confidences.append(0.98)
        else:
            scanned_pages += 1
            pix = page.get_pixmap(dpi=200)
            img_bytes = pix.tobytes("png")
            ocr_text, ocr_conf, eng = run_ocr_on_image_bytes(img_bytes)
            ocr_engine_used = f"pymupdf+{eng}"
            final_text = ocr_text or native_text
            pages.append(
                PageResult(
                    page_number=page_num,
                    raw_text=final_text,
                    ocr_applied=True,
                    ocr_confidence=ocr_conf,
                    tables=tables_by_page.get(page_num, []),
                )
            )
            confidences.append(ocr_conf)

    doc.close()
    OCR_DURATION_SECONDS.observe(time.perf_counter() - start)
    avg_conf = round(sum(confidences) / len(confidences), 3) if confidences else 0.0
    return DocumentParseResult(
        page_count=len(pages),
        is_scanned=scanned_pages > 0,
        ocr_engine=ocr_engine_used,
        average_confidence=avg_conf,
        pages=pages,
    )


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
    """Parse bill line items from extracted tables."""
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
