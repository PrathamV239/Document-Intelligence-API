import asyncio
import logging
import os
from fastapi.responses import StreamingResponse
from io import BytesIO

from fastapi import APIRouter, HTTPException
from app.services.vector_store import list_documents, delete_document, VectorStoreError
from app.services.document_processor import sanitize_filename, DocumentProcessingError, uploaded_user_file_path
from app.auth import AuthenticatedUser
from app.services import supabase_store

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/documents")
async def get_documents(user: AuthenticatedUser):
    try:
        docs = await asyncio.to_thread(list_documents, user["sub"])
    except VectorStoreError:
        logger.exception("Failed to list documents")
        raise HTTPException(status_code=503, detail="Document list is temporarily unavailable.")
    return {"documents": docs}


@router.delete("/documents/{identifier}")
async def remove_document(identifier: str, user: AuthenticatedUser):
    if os.getenv("PERSISTENCE_BACKEND", "local").lower() == "supabase":
        try:
            deleted = await asyncio.to_thread(
                supabase_store.delete_document_by_id,
                identifier,
                user["sub"],
            )
        except supabase_store.SupabasePersistenceError:
            raise HTTPException(status_code=404, detail="Document not found.")
        if deleted:
            return {"document_id": identifier, "status": "deleted"}

    filename = identifier
    try:
        filename = sanitize_filename(filename)
    except DocumentProcessingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    try:
        deleted = await asyncio.to_thread(delete_document, filename, user["sub"])
    except VectorStoreError:
        logger.exception("Failed to delete document")
        raise HTTPException(status_code=503, detail="Document deletion is temporarily unavailable.")

    if not deleted:
        raise HTTPException(status_code=404, detail=f"No document found with filename '{filename}'.")

    if os.getenv("PERSISTENCE_BACKEND", "local").lower() != "supabase":
        file_path = uploaded_user_file_path(user["sub"], filename)
        if os.path.exists(file_path):
            await asyncio.to_thread(os.unlink, file_path)

    return {"filename": filename, "status": "deleted"}


@router.get("/documents/{document_id}/download")
async def download_document(document_id: str, user: AuthenticatedUser):
    if os.getenv("PERSISTENCE_BACKEND", "local").lower() != "supabase":
        raise HTTPException(status_code=404, detail="Document download is unavailable.")
    try:
        filename, content = await asyncio.to_thread(
            supabase_store.download_document,
            document_id,
            user["sub"],
        )
    except supabase_store.SupabasePersistenceError:
        raise HTTPException(status_code=404, detail="Document not found.")
    return StreamingResponse(
        BytesIO(content),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )