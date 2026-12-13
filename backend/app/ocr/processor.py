from __future__ import annotations

import io
import time
from dataclasses import dataclass, field
from functools import lru_cache

import cv2
import fitz  # PyMuPDF
import numpy as np
import pdfplumber
import pytesseract
from PIL import Image

from app.core.config import get_settings
from app.core.logging import get_logger
from app.observability.metrics import OCR_DURATION_SECONDS

logger = get_logger("claimai.ocr")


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


@lru_cache(maxsize=1)
def _get_rapid_ocr():
    try:
        from rapidocr_onnxruntime import RapidOCR

        return RapidOCR()
    except Exception as exc:
        logger.warning("rapidocr_unavailable", error=str(exc))
        return None


def preprocess_image_for_ocr(image_bytes: bytes) -> Image.Image:
    """Apply grayscale conversion, denoising, and adaptive thresholding via OpenCV (used for Tesseract)."""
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
    """Run local ONNX neural OCR (RapidOCR) directly on natural image bytes."""
    engine = _get_rapid_ocr()
    if engine is None:
        return "", 0.0, "unavailable"
    try:
        pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        # Upscale very small images for sharper recognition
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

        # Sort lines top-to-bottom (with 12px row grouping) then left-to-right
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
    """Run local OCR: prefers RapidOCR ONNX (works without system binaries), falls back to Tesseract."""
    text, conf, engine_name = run_rapid_ocr(image_bytes)
    if text:
        return text, conf, engine_name

    # Fallback to Tesseract if installed on host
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

    # PDF processing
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
