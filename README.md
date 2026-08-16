# 📄 Document Intelligence

A local-first RAG (Retrieval-Augmented Generation) application that lets you upload documents and ask natural-language questions about them — powered entirely by open-source models running on your own machine, with zero API costs.

![Demo](demo.gif)

## What it does

Upload a PDF, then ask questions about its content in plain English. The app retrieves the most relevant sections of the document and generates a grounded, accurate answer — with full source attribution and no reliance on paid APIs.

## Features

- 📤 **Upload & index PDFs** — automatically chunked and embedded for retrieval
- 💬 **Natural-language Q&A** — ask questions and get context-grounded answers with source citations
- 📚 **Multi-document support** — search across all uploaded documents simultaneously
- 🔄 **Duplicate handling** — re-uploading a file replaces its old data instead of creating duplicates
- 🗑️ **Document management** — view and delete indexed documents
- 🧮 **Chain-of-thought prompting** — improved accuracy on calculation-heavy questions (e.g. date ranges, durations)
- ⚠️ **Robust error handling** — clean, informative responses for corrupt files, empty input, and service outages
- 🔒 **Fully local & free** — no OpenAI/Anthropic API keys required; runs entirely on local models via Ollama

## Tech Stack

**Backend**
- FastAPI — REST API framework
- LangChain — RAG orchestration
- Ollama — local LLM (Llama 3.1) and embedding model (nomic-embed-text)
- ChromaDB — vector store for semantic search
- pypdf — PDF text extraction

**Frontend**
- React + Vite
- Tailwind CSS
- react-markdown

## Architecture

Upload PDF → Extract Text → Chunk → Embed (Ollama) → Store (ChromaDB)
↓
User Question → Embed → Similarity Search → Retrieve Chunks → LLM (Ollama) → Answer


## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 18+
- [Ollama](https://ollama.com) installed locally

### 1. Clone the repo

```bash
git clone https://github.com/PrathamV239/Document-Intelligence-API.git
cd Document-Intelligence-API
```

### 2. Set up Ollama models

```bash
ollama pull llama3.1
ollama pull nomic-embed-text
```

### 3. Backend setup

```bash
cd Backend
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS/Linux

pip install -r requirements.txt
uvicorn app.main:app --reload
```

Backend runs at `http://localhost:8000` — API docs available at `http://localhost:8000/docs`.

### 4. Frontend setup

Open a new terminal:

```bash
cd Frontend
npm install
npm run dev
```

Frontend runs at `http://localhost:5173`.

### 5. Use it

Open `http://localhost:5173` in your browser, upload a PDF, and start asking questions.

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/upload` | Upload and index a PDF document |
| `POST` | `/ask` | Ask a question across all indexed documents |
| `GET` | `/documents` | List all indexed documents with chunk counts |
| `DELETE` | `/documents/{filename}` | Remove a document from the index |

## Notes

This project runs entirely on local, open-source models (no external API dependency), making it free to run and privacy-friendly — your documents never leave your machine.

## Author

**Pratham Vidhani**
[LinkedIn](https://linkedin.com/in/prathamvidhani) · [GitHub](https://github.com/PrathamV239)