import asyncio
import logging
import os

from fastapi import APIRouter, HTTPException
from app.services.vector_store import list_documents, delete_document, VectorStoreError
from app.services.document_processor import sanitize_filename, DocumentProcessingError, uploaded_user_file_path
from app.auth import AuthenticatedUser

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


@router.delete("/documents/{filename}")
async def remove_document(filename: str, user: AuthenticatedUser):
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

    file_path = uploaded_user_file_path(user["sub"], filename)
    if os.path.exists(file_path):
        await asyncio.to_thread(os.unlink, file_path)

    return {"filename": filename, "status": "deleted"}