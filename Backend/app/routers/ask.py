import asyncio
import logging
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from app.services.vector_store import query_similar, VectorStoreError
from langchain_ollama import ChatOllama
from app.auth import AuthenticatedUser, enforce_rate_limit
from google import genai
from app.services import supabase_store
import time
import os
import json

router = APIRouter()
logger = logging.getLogger(__name__)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "llama3.1")

_llm = ChatOllama(model=LLM_MODEL, base_url=OLLAMA_BASE_URL)
AI_PROVIDER = os.getenv("AI_PROVIDER", "ollama").lower()
GEMINI_ANSWER_MODEL = os.getenv("GEMINI_ANSWER_MODEL", "gemini-helium")


def generate_answer_chunks(prompt: str) -> list[str]:
    if AI_PROVIDER == "gemini":
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        client = genai.Client(api_key=api_key)
        for attempt in range(5):
            try:
                chunks = []
                for chunk in client.models.generate_content_stream(
                    model=GEMINI_ANSWER_MODEL,
                    contents=prompt,
                ):
                    if getattr(chunk, "text", None):
                        chunks.append(chunk.text)
                return chunks
            except Exception:
                if attempt == 4:
                    raise
                time.sleep(min(30, 2 ** attempt))
        raise RuntimeError("Gemini generation failed.")
    return [
        chunk.content if hasattr(chunk, "content") else str(chunk)
        for chunk in _llm.stream(prompt)
    ]


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Question can't be empty")
    document_id: str | None = Field(default=None, description="Optional persisted document ID")


@router.post("/ask")
async def ask_question(request: AskRequest, user: AuthenticatedUser):
    user_id = user["sub"]
    enforce_rate_limit(user_id, "ask", int(os.getenv("ASK_RATE_LIMIT", "30")), int(os.getenv("ASK_RATE_WINDOW_SECONDS", "60")))
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    if request.document_id:
        if os.getenv("PERSISTENCE_BACKEND", "local").lower() != "supabase":
            raise HTTPException(status_code=404, detail="Document not found.")
        try:
            owned_document = await asyncio.to_thread(
                supabase_store.get_document_by_id,
                request.document_id,
                user_id,
            )
        except supabase_store.SupabasePersistenceError:
            raise HTTPException(status_code=404, detail="Document not found.")
        if not owned_document:
            raise HTTPException(status_code=404, detail="Document not found.")

    retrieval_started = time.perf_counter()
    try:
        relevant_chunks = await asyncio.to_thread(
            query_similar,
            request.question,
            8,
            user_id,
            request.document_id,
        )
    except VectorStoreError:
        logger.exception("Vector search failed")
        raise HTTPException(status_code=503, detail="Document search is temporarily unavailable.")
    retrieval_seconds = time.perf_counter() - retrieval_started

    if not relevant_chunks:
        async def no_documents_stream():
            yield 'data: ' + json.dumps({"answer": "No relevant documents found. Please upload a document first."}) + '\n\n'
            yield 'data: ' + json.dumps({"meta": True, "sources": [], "page_citations": [], "timings_seconds": {"retrieval": round(retrieval_seconds, 3), "generation": 0}}) + '\n\n'
        return StreamingResponse(no_documents_stream(), media_type="text/event-stream")

    context = "\n\n".join(
        f"[Page {doc.metadata.get('page', 'unknown')}] {doc.page_content}"
        for doc in relevant_chunks
    )
    sources = list({doc.metadata.get("source", "unknown") for doc in relevant_chunks})
    page_citations = list({
        (doc.metadata.get("source", "unknown"), doc.metadata.get("page", 0))
        for doc in relevant_chunks
        if doc.metadata.get("page")
    })
    page_citations = [
        {"filename": filename, "page": page}
        for filename, page in page_citations
    ]

    prompt = f"""You are a document analysis assistant. Answer the question using ONLY the information in the context below.

Rules:
- If the answer is fully supported by the context, answer clearly and directly.
- Cite supporting information with page numbers from the context (for example: Page 3).
- Only use uploaded-document context. Do not use outside knowledge.
- If the context does not contain enough information, say that clearly instead of guessing.
- If the question involves any calculation (dates, durations, totals, counts), think step by step: list each relevant data point from the context, show the calculation explicitly, then state the final answer clearly.
- If the context does not contain enough information to answer, briefly state what specific information is missing and, if possible, mention what related information IS available in the context.
- Never fabricate details that are not present in the context.

Context:
{context}

Question: {request.question}

Answer:"""

    async def answer_stream():
        generation_started = time.perf_counter()
        try:
            chunks = await asyncio.to_thread(generate_answer_chunks, prompt)
        except Exception as exc:
            logger.exception("LLM invocation failed")
            error_text = str(exc).lower()
            if "429" in error_text or "resource exhausted" in error_text or "rate limit" in error_text:
                yield 'data: ' + json.dumps({"error": "The AI provider rate limit was reached. Please wait and try again."}) + '\n\n'
            else:
                yield 'data: ' + json.dumps({"error": "Failed to generate an answer. Make sure the configured provider is available."}) + '\n\n'
            return
        generation_seconds = time.perf_counter() - generation_started
        for chunk in chunks:
            yield 'data: ' + json.dumps({"answer": chunk}) + '\n\n'
            await asyncio.sleep(0)
        yield 'data: ' + json.dumps({
            "meta": True,
            "sources": sources,
            "page_citations": page_citations,
            "timings_seconds": {
                "retrieval": round(retrieval_seconds, 3),
                "generation": round(generation_seconds, 3),
            },
        }) + '\n\n'

    return StreamingResponse(answer_stream(), media_type="text/event-stream")