from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.services.ocr_pipeline import DocumentParseResult

SECTION_HEADER_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+[A-Z][^\n]{3,80}|[A-Z][A-Z\s&/-]{4,60})$",
    re.MULTILINE,
)


@dataclass
class ChunkItem:
    chunk_id: str
    parent_chunk_id: str | None
    chunk_index: int
    section_title: str | None
    page_number: int
    content: str
    token_count: int
    metadata: dict = field(default_factory=dict)


def _split_text_with_overlap(text: str, chunk_size: int, overlap: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    if len(words) <= chunk_size:
        return [" ".join(words)]
    chunks: list[str] = []
    step = max(1, chunk_size - overlap)
    for start in range(0, len(words), step):
        part = words[start : start + chunk_size]
        chunks.append(" ".join(part))
        if start + chunk_size >= len(words):
            break
    return chunks


def chunk_document_pages(
    parse_result: DocumentParseResult,
    *,
    chunk_size: int | None = None,
    overlap: int | None = None,
    document_type: str = "unknown",
) -> list[ChunkItem]:
    """Section-aware + parent-child chunking preserving page numbers."""
    settings = get_settings()
    c_size = chunk_size or settings.chunk_size
    c_overlap = overlap if overlap is not None else settings.chunk_overlap

    items: list[ChunkItem] = []
    chunk_idx = 0

    for page in parse_result.pages:
        text = page.raw_text.strip()
        if not text:
            continue

        # Identify section headers on this page
        matches = list(SECTION_HEADER_RE.finditer(text))
        sections: list[tuple[str | None, str]] = []
        if not matches:
            sections.append((None, text))
        else:
            if matches[0].start() > 0:
                preamble = text[: matches[0].start()].strip()
                if preamble:
                    sections.append((None, preamble))
            for i, m in enumerate(matches):
                title = m.group(0).strip()
                end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
                body = text[m.start() : end].strip()
                if body:
                    sections.append((title, body))

        for section_title, section_text in sections:
            parent_id = str(uuid.uuid4())
            sub_chunks = _split_text_with_overlap(section_text, c_size, c_overlap)
            if len(sub_chunks) > 1:
                # Store parent chunk for broader context
                items.append(
                    ChunkItem(
                        chunk_id=parent_id,
                        parent_chunk_id=None,
                        chunk_index=chunk_idx,
                        section_title=section_title,
                        page_number=page.page_number,
                        content=section_text[:4000],
                        token_count=len(section_text.split()),
                        metadata={"role": "parent", "document_type": document_type},
                    )
                )
                chunk_idx += 1
                parent_ref: str | None = parent_id
            else:
                parent_ref = None

            for sub in sub_chunks:
                items.append(
                    ChunkItem(
                        chunk_id=str(uuid.uuid4()),
                        parent_chunk_id=parent_ref,
                        chunk_index=chunk_idx,
                        section_title=section_title,
                        page_number=page.page_number,
                        content=sub,
                        token_count=len(sub.split()),
                        metadata={"role": "child", "document_type": document_type},
                    )
                )
                chunk_idx += 1

    return items
