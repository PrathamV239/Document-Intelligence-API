import asyncio
import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from app.services.vector_store import query_similar, VectorStoreError
from langchain_ollama import ChatOllama
from app.auth import AuthenticatedUser, enforce_rate_limit
import os

router = APIRouter()
logger = logging.getLogger(__name__)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "llama3.1")

_llm = ChatOllama(model=LLM_MODEL, base_url=OLLAMA_BASE_URL)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="Question can't be empty")


@router.post("/ask")
async def ask_question(request: AskRequest, user: AuthenticatedUser):
    user_id = user["sub"]
    enforce_rate_limit(user_id, "ask", int(os.getenv("ASK_RATE_LIMIT", "30")), int(os.getenv("ASK_RATE_WINDOW_SECONDS", "60")))
    if not request.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    try:
        relevant_chunks = await asyncio.to_thread(query_similar, request.question, 4, user_id)
    except VectorStoreError:
        logger.exception("Vector search failed")
        raise HTTPException(status_code=503, detail="Document search is temporarily unavailable.")

    if not relevant_chunks:
        return {
            "answer": "No relevant documents found. Please upload a document first.",
            "sources": [],
        }

    context = "\n\n".join(doc.page_content for doc in relevant_chunks)
    sources = list({doc.metadata.get("source", "unknown") for doc in relevant_chunks})

    prompt = f"""You are a document analysis assistant. Answer the question using ONLY the information in the context below.

Rules:
- If the answer is fully supported by the context, answer clearly and directly.
- If the question involves any calculation (dates, durations, totals, counts), think step by step: list each relevant data point from the context, show the calculation explicitly, then state the final answer clearly.
- If the context does not contain enough information to answer, do not guess. Instead, briefly state what specific information is missing and, if possible, mention what related information IS available in the context.
- Never fabricate details that are not present in the context.

Context:
{context}

Question: {request.question}

Answer:"""

    try:
        response = await asyncio.to_thread(_llm.invoke, prompt)
    except Exception:
        logger.exception("LLM invocation failed")
        raise HTTPException(
            status_code=503,
            detail="Failed to generate an answer. Make sure Ollama is running and the model is available."
        )

    return {
        "answer": response.content,
        "sources": sources,
    }