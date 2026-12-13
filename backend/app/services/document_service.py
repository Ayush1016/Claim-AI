from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy.orm import Session

from app.extraction.extractor import classify_document, extract_bill_line_items, extract_structured_fields
from app.ingestion.validator import validate_upload_bytes
from app.models.document import (
    Document,
    DocumentChunk,
    DocumentEmbedding,
    DocumentPage,
    ExtractedField,
)
from app.ocr.processor import DocumentParseResult, parse_document_bytes
from app.rag.chunker import chunk_document_pages
from app.rag.embeddings import get_embedding_service
from app.rag.retriever import retrieval_cache
from app.storage.local import get_storage


def ingest_and_process_document(
    db: Session,
    *,
    user_id: str,
    filename: str,
    data: bytes,
    policy_version_id: str | None = None,
    document_type_override: str | None = None,
) -> tuple[Document, DocumentParseResult, bool]:
    """Validate, deduplicate, store, OCR/parse, extract fields, and index chunks/embeddings."""
    validated = validate_upload_bytes(filename, data)

    existing = (
        db.query(Document)
        .filter(
            Document.user_id == user_id,
            Document.file_hash_sha256 == validated.sha256_hash,
        )
        .first()
    )
    if existing:
        # Return existing document with duplicate flag
        dummy_parse = DocumentParseResult(
            page_count=existing.page_count,
            is_scanned=existing.is_scanned,
            ocr_engine=existing.ocr_engine or "cached",
            average_confidence=float(existing.ocr_confidence or 0.9),
            pages=[],
        )
        return existing, dummy_parse, True

    doc_id = str(uuid.uuid4())
    storage_key = f"{user_id}/{doc_id}{validated.extension}"
    storage = get_storage()
    storage.save(storage_key, data)

    parse_res = parse_document_bytes(data, validated.mime_type)
    combined_text = "\n".join(p.raw_text for p in parse_res.pages)
    doc_type, cls_conf = classify_document(combined_text, filename)
    if document_type_override:
        doc_type = document_type_override

    line_items = extract_bill_line_items(parse_res)

    doc = Document(
        id=doc_id,
        user_id=user_id,
        original_filename=validated.filename,
        storage_key=storage_key,
        mime_type=validated.mime_type,
        file_size_bytes=validated.size_bytes,
        file_hash_sha256=validated.sha256_hash,
        document_type=doc_type,
        is_scanned=parse_res.is_scanned,
        page_count=parse_res.page_count,
        processing_status="completed",
        ocr_engine=parse_res.ocr_engine,
        ocr_confidence=Decimal(str(parse_res.average_confidence)),
        metadata_json={"classification_confidence": cls_conf, "line_items": line_items},
    )
    db.add(doc)
    db.flush()

    for page in parse_res.pages:
        db.add(
            DocumentPage(
                document_id=doc.id,
                page_number=page.page_number,
                raw_text=page.raw_text,
                ocr_applied=page.ocr_applied,
                ocr_confidence=(
                    Decimal(str(page.ocr_confidence)) if page.ocr_confidence is not None else None
                ),
                tables_json=page.tables,
            )
        )

    extracted_fields = extract_structured_fields(parse_res)
    for ef in extracted_fields:
        db.add(
            ExtractedField(
                document_id=doc.id,
                field_name=ef.field_name,
                field_value=ef.field_value,
                original_value=ef.field_value,
                page_number=ef.page_number,
                source_excerpt=ef.source_excerpt,
                confidence=Decimal(str(ef.confidence)),
                needs_review=ef.needs_review,
                is_verified=False,
            )
        )

    # Chunk and embed
    chunks = chunk_document_pages(parse_res, document_type=doc_type)
    if chunks:
        emb_service = get_embedding_service()
        vectors = emb_service.embed_texts([c.content for c in chunks])
        for chunk_item, vec in zip(chunks, vectors, strict=False):
            ch = DocumentChunk(
                id=chunk_item.chunk_id,
                document_id=doc.id,
                user_id=user_id,
                policy_version_id=policy_version_id,
                parent_chunk_id=chunk_item.parent_chunk_id,
                chunk_index=chunk_item.chunk_index,
                section_title=chunk_item.section_title,
                page_number=chunk_item.page_number,
                content=chunk_item.content,
                token_count=chunk_item.token_count,
                metadata_json=chunk_item.metadata,
            )
            db.add(ch)
            db.flush()
            db.add(
                DocumentEmbedding(
                    chunk_id=ch.id,
                    model_name=emb_service.model_name,
                    embedding=vec,
                )
            )

    db.commit()
    db.refresh(doc)
    retrieval_cache.invalidate_user(user_id)
    return doc, parse_res, False


def reprocess_existing_document(db: Session, doc: Document) -> Document:
    """Re-run OCR, classification, structured field extraction, and chunking on an existing stored document."""
    storage = get_storage()
    data = storage.read(doc.storage_key)
    parse_res = parse_document_bytes(data, doc.mime_type)
    combined_text = "\n".join(p.raw_text for p in parse_res.pages)
    doc_type, cls_conf = classify_document(combined_text, doc.original_filename)
    line_items = extract_bill_line_items(parse_res)

    doc.document_type = doc_type
    doc.is_scanned = parse_res.is_scanned
    doc.page_count = parse_res.page_count
    doc.ocr_engine = parse_res.ocr_engine
    doc.ocr_confidence = Decimal(str(parse_res.average_confidence))
    doc.processing_status = "completed"
    doc.metadata_json = {"classification_confidence": cls_conf, "line_items": line_items}

    db.query(DocumentPage).filter(DocumentPage.document_id == doc.id).delete()
    db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).delete()
    old_chunks = db.query(DocumentChunk).filter(DocumentChunk.document_id == doc.id).all()
    pol_ver_id = old_chunks[0].policy_version_id if old_chunks else None
    for ch in old_chunks:
        db.delete(ch)
    db.flush()

    for page in parse_res.pages:
        db.add(
            DocumentPage(
                document_id=doc.id,
                page_number=page.page_number,
                raw_text=page.raw_text,
                ocr_applied=page.ocr_applied,
                ocr_confidence=(
                    Decimal(str(page.ocr_confidence)) if page.ocr_confidence is not None else None
                ),
                tables_json=page.tables,
            )
        )

    for ef in extract_structured_fields(parse_res):
        db.add(
            ExtractedField(
                document_id=doc.id,
                field_name=ef.field_name,
                field_value=ef.field_value,
                original_value=ef.field_value,
                page_number=ef.page_number,
                source_excerpt=ef.source_excerpt,
                confidence=Decimal(str(ef.confidence)),
                needs_review=ef.needs_review,
                is_verified=False,
            )
        )

    chunks = chunk_document_pages(parse_res, document_type=doc_type)
    if chunks:
        emb_service = get_embedding_service()
        vectors = emb_service.embed_texts([c.content for c in chunks])
        for chunk_item, vec in zip(chunks, vectors, strict=False):
            ch = DocumentChunk(
                id=chunk_item.chunk_id,
                document_id=doc.id,
                user_id=doc.user_id,
                policy_version_id=pol_ver_id,
                parent_chunk_id=chunk_item.parent_chunk_id,
                chunk_index=chunk_item.chunk_index,
                section_title=chunk_item.section_title,
                page_number=chunk_item.page_number,
                content=chunk_item.content,
                token_count=chunk_item.token_count,
                metadata_json=chunk_item.metadata,
            )
            db.add(ch)
            db.flush()
            db.add(
                DocumentEmbedding(
                    chunk_id=ch.id,
                    model_name=emb_service.model_name,
                    embedding=vec,
                )
            )

    db.commit()
    db.refresh(doc)
    retrieval_cache.invalidate_user(doc.user_id)
    return doc

