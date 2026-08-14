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


def add_chunks(chunks: list[str], source: str) -> None:
    if not check_ollama_available():
        raise VectorStoreError("Ollama is not reachable. Make sure it's running (`ollama serve`).")
    store = get_vector_store()
    metadatas = [{"source": source} for _ in chunks]
    try:
        store.add_texts(texts=chunks, metadatas=metadatas)
    except Exception as e:
        raise VectorStoreError(f"Failed to embed/store document chunks: {e}")


def query_similar(question: str, k: int = 4):
    if not check_ollama_available():
        raise VectorStoreError("Ollama is not reachable. Make sure it's running (`ollama serve`).")
    store = get_vector_store()
    try:
        return store.similarity_search(question, k=k)
    except Exception as e:
        raise VectorStoreError(f"Failed to search vector store: {e}")