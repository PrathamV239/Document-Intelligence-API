import os
import httpx
from langchain_ollama import OllamaEmbeddings
from langchain_chroma import Chroma

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nomic-embed-text")
VECTORSTORE_DIR = os.getenv("VECTORSTORE_DIR", "./vectorstore")


class VectorStoreError(Exception):
    """Raised for any recoverable vector store / embedding failure."""
    pass


_embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL, base_url=OLLAMA_BASE_URL)


def check_ollama_available() -> bool:
    try:
        response = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=3)
        return response.status_code == 200
    except httpx.RequestError:
        return False


def get_vector_store(collection_name: str = "documents") -> Chroma:
    return Chroma(
        collection_name=collection_name,
        embedding_function=_embeddings,
        persist_directory=VECTORSTORE_DIR,
    )


def delete_by_source(source: str) -> None:
    """Delete all existing chunks tagged with this source filename, if any."""
    store = get_vector_store()
    existing = store.get(where={"source": source})
    if existing and existing.get("ids"):
        store.delete(ids=existing["ids"])


def add_chunks(chunks: list[str], source: str, user_id: str) -> None:
    if not check_ollama_available():
        raise VectorStoreError("Ollama is not reachable. Make sure it's running (`ollama serve`).")

    store = get_vector_store()
    try:
        where = {"$and": [{"source": source}, {"user_id": user_id}]}
        existing = store.get(where=where)
        existing_ids = existing.get("ids", []) if existing else []
        metadatas = [{"source": source, "user_id": user_id} for _ in chunks]
        store.add_texts(texts=chunks, metadatas=metadatas)
        if existing_ids:
            store.delete(ids=existing_ids)
    except Exception as exc:
        raise VectorStoreError("Failed to embed/store document chunks.") from exc


def query_similar(question: str, k: int = 4, user_id: str | None = None):
    if not check_ollama_available():
        raise VectorStoreError("Ollama is not reachable. Make sure it's running (`ollama serve`).")
    store = get_vector_store()
    try:
        where = {"user_id": user_id} if user_id else None
        return store.similarity_search(question, k=k, filter=where)
    except Exception as e:
        raise VectorStoreError(f"Failed to search vector store: {e}")


def list_documents(user_id: str) -> list[dict]:
    """Return distinct source filenames currently indexed, with chunk counts."""
    if not check_ollama_available():
        raise VectorStoreError("Ollama is not reachable. Make sure it's running (`ollama serve`).")
    store = get_vector_store()
    try:
        all_items = store.get(where={"user_id": user_id})
    except Exception as e:
        raise VectorStoreError(f"Failed to list documents: {e}")

    counts: dict[str, int] = {}
    for meta in all_items.get("metadatas", []):
        source = meta.get("source", "unknown")
        counts[source] = counts.get(source, 0) + 1

    return [{"filename": name, "chunks": count} for name, count in counts.items()]


def delete_document(source: str, user_id: str) -> bool:
    """Delete a document's chunks entirely. Returns True if anything was deleted."""
    if not check_ollama_available():
        raise VectorStoreError("Ollama is not reachable. Make sure it's running (`ollama serve`).")
    store = get_vector_store()
    existing = store.get(where={"$and": [{"source": source}, {"user_id": user_id}]})
    if not existing or not existing.get("ids"):
        return False
    store.delete(ids=existing["ids"])
    return True