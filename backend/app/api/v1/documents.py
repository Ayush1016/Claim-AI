from __future__ import annotations

from app.api.deps import assert_owner_or_privileged, get_current_user, record_audit_log
from app.core.database import get_db
from app.core.storage import get_storage
from app.models.document import Document, DocumentPage, ExtractedField
from app.models.user import User
from app.rag.retriever import retrieval_cache
from app.services.document_service import ingest_and_process_document, reprocess_existing_document
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel
from sqlalchemy.orm import Session

router = APIRouter(prefix="/documents", tags=["Documents"])


class FieldUpdateRequest(BaseModel):
    field_value: str
    is_verified: bool = True


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    document_type_override: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = await file.read()
    try:
        doc, _, is_dup = ingest_and_process_document(
            db,
            user_id=current_user.id,
            filename=file.filename or "upload.pdf",
            data=data,
            document_type_override=document_type_override,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    record_audit_log(
        db,
        user_id=current_user.id,
        action="document.upload",
        resource_type="document",
        resource_id=doc.id,
        details={"filename": doc.original_filename, "duplicate": is_dup},
    )
    return {
        "id": doc.id,
        "original_filename": doc.original_filename,
        "document_type": doc.document_type,
        "page_count": doc.page_count,
        "is_scanned": doc.is_scanned,
        "ocr_engine": doc.ocr_engine,
        "ocr_confidence": float(doc.ocr_confidence) if doc.ocr_confidence is not None else None,
        "processing_status": doc.processing_status,
        "is_duplicate": is_dup,
        "created_at": doc.created_at,
    }


@router.get("")
def list_documents(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    docs = (
        db.query(Document)
        .filter(Document.user_id == current_user.id)
        .order_by(Document.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [
        {
            "id": d.id,
            "original_filename": d.original_filename,
            "mime_type": d.mime_type,
            "document_type": d.document_type,
            "page_count": d.page_count,
            "is_scanned": d.is_scanned,
            "ocr_confidence": float(d.ocr_confidence) if d.ocr_confidence is not None else None,
            "processing_status": d.processing_status,
            "created_at": d.created_at,
        }
        for d in docs
    ]


@router.get("/{document_id}")
def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    assert_owner_or_privileged(doc.user_id, current_user, allow_reviewer=True)

    pages = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == doc.id)
        .order_by(DocumentPage.page_number.asc())
        .all()
    )
    fields = db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).all()

    return {
        "id": doc.id,
        "original_filename": doc.original_filename,
        "mime_type": doc.mime_type,
        "document_type": doc.document_type,
        "page_count": doc.page_count,
        "is_scanned": doc.is_scanned,
        "ocr_engine": doc.ocr_engine,
        "ocr_confidence": float(doc.ocr_confidence) if doc.ocr_confidence is not None else None,
        "metadata_json": doc.metadata_json,
        "pages": [
            {
                "page_number": p.page_number,
                "raw_text": p.raw_text,
                "ocr_applied": p.ocr_applied,
                "ocr_confidence": float(p.ocr_confidence) if p.ocr_confidence is not None else None,
                "tables": p.tables_json,
            }
            for p in pages
        ],
        "extracted_fields": [
            {
                "id": f.id,
                "field_name": f.field_name,
                "field_value": f.field_value,
                "original_value": f.original_value,
                "page_number": f.page_number,
                "source_excerpt": f.source_excerpt,
                "confidence": float(f.confidence),
                "needs_review": f.needs_review,
                "is_verified": f.is_verified,
            }
            for f in fields
        ],
    }


@router.get("/{document_id}/file")
def download_document_file(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    assert_owner_or_privileged(doc.user_id, current_user, allow_reviewer=True)
    storage = get_storage()
    try:
        content = storage.read(doc.storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found in storage") from exc
    return Response(content=content, media_type=doc.mime_type)


@router.get("/{document_id}/extractions")
def list_extractions(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    assert_owner_or_privileged(doc.user_id, current_user, allow_reviewer=True)
    fields = db.query(ExtractedField).filter(ExtractedField.document_id == doc.id).all()
    return [
        {
            "id": f.id,
            "field_name": f.field_name,
            "field_value": f.field_value,
            "original_value": f.original_value,
            "page_number": f.page_number,
            "source_excerpt": f.source_excerpt,
            "confidence": float(f.confidence),
            "needs_review": f.needs_review,
            "is_verified": f.is_verified,
        }
        for f in fields
    ]


@router.patch("/{document_id}/extractions/{field_id}")
def update_extraction_field(
    document_id: str,
    field_id: str,
    payload: FieldUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    assert_owner_or_privileged(doc.user_id, current_user, allow_reviewer=True)

    field = (
        db.query(ExtractedField)
        .filter(ExtractedField.id == field_id, ExtractedField.document_id == doc.id)
        .first()
    )
    if not field:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Extracted field not found")

    old_val = field.field_value
    field.field_value = payload.field_value
    field.is_verified = payload.is_verified
    field.needs_review = False
    field.corrected_by_user_id = current_user.id
    db.commit()

    record_audit_log(
        db,
        user_id=current_user.id,
        action="extraction.correct",
        resource_type="extracted_field",
        resource_id=field.id,
        details={"field_name": field.field_name, "old": old_val, "new": payload.field_value},
    )
    return {
        "id": field.id,
        "field_name": field.field_name,
        "field_value": field.field_value,
        "original_value": field.original_value,
        "is_verified": field.is_verified,
    }


@router.post("/{document_id}/reprocess")
def reprocess_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    assert_owner_or_privileged(doc.user_id, current_user, allow_reviewer=True)
    updated = reprocess_existing_document(db, doc)
    return {
        "id": updated.id,
        "original_filename": updated.original_filename,
        "document_type": updated.document_type,
        "page_count": updated.page_count,
        "is_scanned": updated.is_scanned,
        "ocr_engine": updated.ocr_engine,
        "ocr_confidence": float(updated.ocr_confidence) if updated.ocr_confidence is not None else None,
    }


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    assert_owner_or_privileged(doc.user_id, current_user)

    storage = get_storage()
    storage.delete(doc.storage_key)
    db.delete(doc)
    db.commit()
    retrieval_cache.invalidate_user(current_user.id)
