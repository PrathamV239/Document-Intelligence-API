from fastapi import APIRouter, UploadFile, File, HTTPException
from app.services.document_processor import (
    save_uploaded_file,
    extract_text_from_pdf,
    chunk_text,
    DocumentProcessingError,
)
from app.services.vector_store import add_chunks, VectorStoreError

router = APIRouter()


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported right now.")

    file_bytes = await file.read()

    try:
        file_path = save_uploaded_file(file_bytes, file.filename)
        text = extract_text_from_pdf(file_path)
    except DocumentProcessingError as e:
        raise HTTPException(status_code=422, detail=str(e))

    if not text.strip():
        raise HTTPException(
            status_code=422,
            detail="No extractable text found — this may be a scanned/image-only PDF."
        )

    chunks = chunk_text(text)

    try:
        add_chunks(chunks, source=file.filename)
    except VectorStoreError as e:
        raise HTTPException(status_code=503, detail=str(e))

    return {
        "filename": file.filename,
        "chunks_created": len(chunks),
        "status": "uploaded and indexed",
    }