import os
import httpx
import time
from langchain_ollama import OllamaEmbeddings
from langchain_chroma import Chroma
from google import genai
from app.services.supabase_store import SupabasePersistenceError
from app.services import supabase_store

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nomic-embed-text")
VECTORSTORE_DIR = os.getenv("VECTORSTORE_DIR", "./vectorstore")
AI_PROVIDER = os.getenv("AI_PROVIDER", "ollama").lower()
GEMINI_EMBEDDING_MODEL = os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
PERSISTENCE_BACKEND = os.getenv("PERSISTENCE_BACKEND", "local").lower()


class VectorStoreError(Exception):
    """Raised for any recoverable vector store / embedding failure."""
    pass


class GeminiEmbeddings:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise VectorStoreError("GEMINI_API_KEY is not configured.")
        self._client = genai.Client(api_key=api_key)

    def _embed(self, texts: list[str]) -> list[list[float]]:
        batch_size = int(os.getenv("GEMINI_EMBEDDING_BATCH_SIZE", "20"))
        vectors: list[list[float]] = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start:start + batch_size]
            for attempt in range(5):
                try:
                    result = self._client.models.embed_content(
                        model=GEMINI_EMBEDDING_MODEL,
                        contents=batch,
                        config={
                            "output_dimensionality": 768,
                            "task_type": "RETRIEVAL_DOCUMENT",
                        },
                    )
                    vectors.extend([item.values for item in result.embeddings])
                    break
                except Exception as exc:
                    if attempt == 4:
                        raise
                    time.sleep(min(30, 2 ** attempt))
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts)

    def embed_query(self, text: str) -> list[float]:
        result = self._client.models.embed_content(
            model=GEMINI_EMBEDDING_MODEL,
            contents=[text],
            config={
                "output_dimensionality": 768,
                "task_type": "RETRIEVAL_QUERY",
            },
        )
        vector = list(result.embeddings[0].values)
        if len(vector) != 768:
            raise VectorStoreError("Gemini returned an embedding with an unexpected dimension.")
        return vector


if AI_PROVIDER == "gemini":
    _embeddings = GeminiEmbeddings()
else:
    _embeddings = OllamaEmbeddings(model=EMBEDDING_MODEL, base_url=OLLAMA_BASE_URL)


def check_ollama_available() -> bool:
    try:
        response = httpx.get(f"{OLLAMA_BASE_URL}/api/tags", timeout=3)
        return response.status_code == 200
    except httpx.RequestError:
        return False


def get_vector_store(collection_name: str = "documents") -> Chroma:
    if AI_PROVIDER == "gemini":
        collection_name = f"gemini_{GEMINI_EMBEDDING_MODEL}_{collection_name}"
    else:
        collection_name = f"ollama_{EMBEDDING_MODEL}_{collection_name}"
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


def add_chunks(chunks: list[str], source: str, user_id: str, page_numbers: list[int] | None = None) -> None:
    if PERSISTENCE_BACKEND == "supabase":
        try:
            embeddings = _embeddings.embed_documents(chunks)
            if embeddings and len(embeddings[0]) != 768:
                raise VectorStoreError("Embedding dimension must be 768.")
            provider = AI_PROVIDER
            model = GEMINI_EMBEDDING_MODEL if provider == "gemini" else EMBEDDING_MODEL
            supabase_store.replace_chunks(
                chunks,
                source,
                user_id,
                provider,
                model,
                embeddings,
                page_numbers,
            )
        except SupabasePersistenceError as exc:
            raise VectorStoreError("Failed to persist document.") from exc
        except VectorStoreError:
            raise
        except Exception as exc:
            raise VectorStoreError("Failed to embed/store document chunks.") from exc
        return

    if AI_PROVIDER == "ollama" and not check_ollama_available():
        raise VectorStoreError("Ollama is not reachable. Make sure it's running (`ollama serve`).")

    store = get_vector_store()
    try:
        where = {"$and": [{"source": source}, {"user_id": user_id}]}
        existing = store.get(where=where)
        existing_ids = existing.get("ids", []) if existing else []
        metadatas = [
            {
                "source": source,
                "user_id": user_id,
                "page": page_numbers[index] if page_numbers else 0,
                "chunk_index": index,
            }
            for index, _ in enumerate(chunks)
        ]
        store.add_texts(texts=chunks, metadatas=metadatas)
        if existing_ids:
            store.delete(ids=existing_ids)
    except Exception as exc:
        raise VectorStoreError("Failed to embed/store document chunks.") from exc


def query_similar(
    question: str,
    k: int = 8,
    user_id: str | None = None,
    document_id: str | None = None,
):
    if PERSISTENCE_BACKEND == "supabase":
        if not user_id:
            return []
        try:
            query_embedding = _embeddings.embed_query(question)
            if document_id:
                rows = supabase_store.query_document_chunks(
                    query_embedding,
                    k,
                    user_id,
                    document_id,
                    AI_PROVIDER,
                )
            else:
                rows = supabase_store.query_similar(query_embedding, k, user_id, AI_PROVIDER)
            from langchain_core.documents import Document
            return [
                Document(
                    page_content=row["content"],
                    metadata={
                        "source": row["filename"],
                        "page": row["page"],
                        "chunk_index": row["chunk_index"],
                    },
                )
                for row in rows
            ]
        except SupabasePersistenceError as exc:
            raise VectorStoreError("Failed to search persisted documents.") from exc

    if AI_PROVIDER == "ollama" and not check_ollama_available():
        raise VectorStoreError("Ollama is not reachable. Make sure it's running (`ollama serve`).")
    store = get_vector_store()
    try:
        where = {"user_id": user_id} if user_id else None
        results = store.similarity_search(question, k=k, filter=where)
        if not user_id:
            return results

        expanded = list(results)
        seen = {(doc.metadata.get("source"), doc.metadata.get("chunk_index")) for doc in results}
        for result in results:
            source = result.metadata.get("source")
            chunk_index = result.metadata.get("chunk_index")
            if source is None or chunk_index is None:
                continue
            neighbors = store.get(
                where={
                    "$and": [
                        {"user_id": user_id},
                        {"source": source},
                    ]
                }
            )
            documents = neighbors.get("documents") or []
            metadatas = neighbors.get("metadatas") or []
            for document, metadata in zip(documents, metadatas):
                neighbor_index = metadata.get("chunk_index")
                if neighbor_index is not None and abs(neighbor_index - chunk_index) <= 1:
                    key = (source, neighbor_index)
                    if key not in seen:
                        from langchain_core.documents import Document
                        expanded.append(Document(page_content=document, metadata=metadata))
                        seen.add(key)
        return expanded
    except Exception as e:
        raise VectorStoreError(f"Failed to search vector store: {e}")


def list_documents(user_id: str) -> list[dict]:
    """Return distinct source filenames currently indexed, with chunk counts."""
    if PERSISTENCE_BACKEND == "supabase":
        try:
            return supabase_store.list_documents(user_id, AI_PROVIDER)
        except SupabasePersistenceError as exc:
            raise VectorStoreError("Failed to list persisted documents.") from exc

    if AI_PROVIDER == "ollama" and not check_ollama_available():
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
    if PERSISTENCE_BACKEND == "supabase":
        try:
            return supabase_store.delete_document(source, user_id, AI_PROVIDER)
        except SupabasePersistenceError as exc:
            raise VectorStoreError("Failed to delete persisted document.") from exc

    if AI_PROVIDER == "ollama" and not check_ollama_available():
        raise VectorStoreError("Ollama is not reachable. Make sure it's running (`ollama serve`).")
    store = get_vector_store()
    existing = store.get(where={"$and": [{"source": source}, {"user_id": user_id}]})
    if not existing or not existing.get("ids"):
        return False
    store.delete(ids=existing["ids"])
    return True