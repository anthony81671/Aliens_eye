"""Document upload and (Phase 4) AI extraction/search endpoints.

Upload stores the file to local disk for the MVP (swap for S3/MinIO signed
URLs in production). Extraction and semantic search are stubbed with HTTP 501
until the core valuation workflow is validated — see the roadmap in README.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..audit import log_action
from ..auth import get_current_user
from ..database import get_db
from ..models import Document, Property, User

router = APIRouter(prefix="/api/documents", tags=["documents"])

UPLOADS_DIR = Path("uploaded_documents")
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "text/csv",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@router.post("/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    document_type: str = Form("market_report"),
    property_id: uuid.UUID | None = Form(None),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(status_code=415, detail=f"Unsupported file type: {file.content_type}")
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="File exceeds 50 MB limit")

    if property_id is not None:
        prop = db.get(Property, property_id)
        if prop is None or prop.organization_id != user.organization_id:
            raise HTTPException(status_code=404, detail="Property not found")

    doc_id = uuid.uuid4()
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename or "upload").name
    stored_path = UPLOADS_DIR / f"{doc_id}_{safe_name}"
    stored_path.write_bytes(content)

    doc = Document(
        id=doc_id,
        organization_id=user.organization_id,
        property_id=property_id,
        document_type=document_type,
        file_name=safe_name,
        storage_url=str(stored_path),
        mime_type=file.content_type,
    )
    db.add(doc)
    log_action(db, user, "document", doc_id, "upload", new_value={"file_name": safe_name})
    db.commit()
    return {"id": str(doc_id), "file_name": safe_name}


@router.post("/{document_id}/extract", status_code=501)
def extract_document(
    document_id: uuid.UUID,
    user: User = Depends(get_current_user),
):
    raise HTTPException(
        status_code=501,
        detail="AI document extraction ships in Phase 4 (see README roadmap). "
               "The documents/document_chunks tables and pgvector index are ready.",
    )


@router.get("/{document_id}/search", status_code=501)
def search_document(
    document_id: uuid.UUID,
    q: str = "",
    user: User = Depends(get_current_user),
):
    raise HTTPException(
        status_code=501,
        detail="Semantic document search ships in Phase 4 (see README roadmap).",
    )
