import asyncio
import logging
import os
import uuid
import time

from fastapi import APIRouter, UploadFile, File, HTTPException
from app.services.document_processor import (
    extract_text_by_page,
    chunk_text_by_page,
    DocumentProcessingError,
    sanitize_filename,
    ensure_upload_dir,
    uploaded_user_file_path,
    MAX_FILE_SIZE_BYTES,
)
from app.services.vector_store import add_chunks, VectorStoreError
from app.auth import AuthenticatedUser, enforce_rate_limit
from app.services.vector_store import list_documents
from app.services import supabase_store

router = APIRouter()
logger = logging.getLogger(__name__)
PERSISTENCE_BACKEND = os.getenv("PERSISTENCE_BACKEND", "local").lower()


async def write_upload_to_temp(file: UploadFile) -> tuple[str, str]:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported right now.")

    filename = sanitize_filename(file.filename)
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported right now.")

    ensure_upload_dir()
    temp_path = os.path.join(
        os.getenv("UPLOAD_DIR", "./uploads"),
        f".upload-{uuid.uuid4().hex}.part",
    )
    output = await asyncio.to_thread(open, temp_path, "wb")
    total_size = 0
    try:
        while chunk := await file.read(1024 * 1024):
            total_size += len(chunk)
            if total_size > MAX_FILE_SIZE_BYTES:
                await asyncio.to_thread(output.close)
                await asyncio.to_thread(os.unlink, temp_path)
                raise HTTPException(
                    status_code=413,
                    detail=f"File too large. Max allowed is 20MB.",
                )
            await asyncio.to_thread(output.write, chunk)
    finally:
        await asyncio.to_thread(output.close)

    if total_size == 0:
        await asyncio.to_thread(os.unlink, temp_path)
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    return temp_path, filename


@router.post("/upload")
async def upload_document(user: AuthenticatedUser, file: UploadFile = File(...)):
    user_id = user["sub"]
    enforce_rate_limit(user_id, "upload", int(os.getenv("UPLOAD_RATE_LIMIT", "5")), int(os.getenv("UPLOAD_RATE_WINDOW_SECONDS", "3600")))
    existing_documents = await asyncio.to_thread(list_documents, user_id)
    if len(existing_documents) >= int(os.getenv("MAX_DOCUMENTS_PER_USER", "10")):
        raise HTTPException(status_code=429, detail="Per-user document limit reached.")

    temp_path = None
    try:
        temp_path, filename = await write_upload_to_temp(file)
        pdf_started = time.perf_counter()
        pages = await asyncio.to_thread(extract_text_by_page, temp_path)
        pdf_seconds = time.perf_counter() - pdf_started
    except DocumentProcessingError as e:
        logger.exception("Document processing failed")
        if temp_path and os.path.exists(temp_path):
            await asyncio.to_thread(os.unlink, temp_path)
        raise HTTPException(status_code=422, detail=str(e))
    except HTTPException:
        raise
    finally:
        if temp_path and os.path.exists(temp_path):
            # The temp file is kept until indexing succeeds; cleanup happens below.
            pass

    if not any(text.strip() for _, text in pages):
        await asyncio.to_thread(os.unlink, temp_path)
        raise HTTPException(
            status_code=422,
            detail="No extractable text found — this may be a scanned/image-only PDF."
        )

    chunk_started = time.perf_counter()
    chunk_records = await asyncio.to_thread(chunk_text_by_page, pages)
    chunk_seconds = time.perf_counter() - chunk_started
    chunks = [record["text"] for record in chunk_records]
    page_numbers = [record["page"] for record in chunk_records]

    pending_name = None
    if PERSISTENCE_BACKEND == "supabase":
        try:
            pending_name = await asyncio.to_thread(
                supabase_store.upload_pending,
                user_id,
                filename,
                temp_path,
            )
        except supabase_store.SupabasePersistenceError:
            logger.exception("Failed to stage persisted PDF")
            await asyncio.to_thread(os.unlink, temp_path)
            raise HTTPException(status_code=503, detail="Failed to persist the uploaded document.")

    try:
        embedding_started = time.perf_counter()
        await asyncio.to_thread(add_chunks, chunks, filename, user_id, page_numbers)
        embedding_seconds = time.perf_counter() - embedding_started
    except VectorStoreError:
        logger.exception("Failed to index uploaded document")
        if pending_name:
            try:
                await asyncio.to_thread(supabase_store.delete_storage_object, user_id, pending_name)
            except supabase_store.SupabasePersistenceError:
                logger.exception("Failed to clean pending persisted PDF")
        await asyncio.to_thread(os.unlink, temp_path)
        raise HTTPException(status_code=503, detail="Failed to index the document.")

    if PERSISTENCE_BACKEND == "supabase":
        try:
            await asyncio.to_thread(supabase_store.finalize_upload, user_id, filename, temp_path, pending_name)
        except supabase_store.SupabasePersistenceError:
            logger.exception("Failed to finalize persisted PDF")
            raise HTTPException(status_code=503, detail="Failed to persist the uploaded document.")
        await asyncio.to_thread(os.unlink, temp_path)
        return {
            "filename": filename,
            "chunks_created": len(chunks),
            "status": "uploaded and indexed",
            "timings_seconds": {
                "pdf_read": round(pdf_seconds, 3),
                "chunking": round(chunk_seconds, 3),
                "embedding": round(embedding_seconds, 3),
            },
        }

    try:
        await asyncio.to_thread(
            os.replace,
            temp_path,
            uploaded_user_file_path(user_id, filename),
        )
    except OSError:
        logger.exception("Failed to finalize uploaded document")
        raise HTTPException(status_code=500, detail="Failed to save the uploaded document.")

    return {
        "filename": filename,
        "chunks_created": len(chunks),
        "status": "uploaded and indexed",
        "timings_seconds": {
            "pdf_read": round(pdf_seconds, 3),
            "chunking": round(chunk_seconds, 3),
            "embedding": round(embedding_seconds, 3),
        },
    }