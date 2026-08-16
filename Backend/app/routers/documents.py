from fastapi import APIRouter, HTTPException
from app.services.vector_store import list_documents, delete_document, VectorStoreError

router = APIRouter()


@router.get("/documents")
async def get_documents():
    try:
        docs = list_documents()
    except VectorStoreError as e:
        raise HTTPException(status_code=503, detail=str(e))
    return {"documents": docs}


@router.delete("/documents/{filename}")
async def remove_document(filename: str):
    try:
        deleted = delete_document(filename)
    except VectorStoreError as e:
        raise HTTPException(status_code=503, detail=str(e))

    if not deleted:
        raise HTTPException(status_code=404, detail=f"No document found with filename '{filename}'.")

    return {"filename": filename, "status": "deleted"}