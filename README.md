<div align="center">

# 📄 Document Intelligence

**Ask your PDFs questions in plain English and get answers with page citations.**

A full-stack Retrieval-Augmented Generation (RAG) app with Google sign-in and private, per-user document libraries.

[![Live Demo](https://img.shields.io/badge/🚀_Live_Demo-doc--intelli.vercel.app-ff5a5f?style=for-the-badge)](https://doc-intelli.vercel.app)

![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=flat-square&logo=react&logoColor=61DAFB)
![Vite](https://img.shields.io/badge/Vite-646CFF?style=flat-square&logo=vite&logoColor=white)
![Tailwind CSS](https://img.shields.io/badge/Tailwind_CSS-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white)
![Supabase](https://img.shields.io/badge/Supabase-3FCF8E?style=flat-square&logo=supabase&logoColor=white)
![Gemini](https://img.shields.io/badge/Gemini-8E75B2?style=flat-square&logo=googlegemini&logoColor=white)

<br />

![Document Intelligence demo](demo.gif)

</div>

> **Note:** the backend runs on a free tier, so the first request after a quiet period can take a minute while it wakes up.

---

## ✨ Features

| | Feature | Description |
|---|---|---|
| 🔐 | **Google sign-in** | Every API request for your documents is verified with a Google ID token |
| 🗂️ | **Private libraries** | Documents, vectors and files are scoped to the signed-in user |
| 💬 | **Grounded answers** | Responses are built from your documents, with source and page citations |
| 📚 | **Multi-document search** | Ask one question across everything you've uploaded |
| 🧠 | **Two AI providers** | Google Gemini in the cloud, or Ollama for local models |
| 💾 | **Persistent storage** | Supabase Storage and pgvector keep data across restarts |
| 🔄 | **Clean re-uploads** | Uploading the same file again replaces its old data |
| 🛡️ | **Usage limits** | Rate limiting, a 20 MB file cap and a per-user document limit |

## 🏗️ Architecture

```mermaid
flowchart LR
    U([User]) --> F[React + Vite<br/>Vercel]
    F -->|Google ID token| B[FastAPI<br/>Render]
    B -->|PDF files| S[(Supabase Storage)]
    B -->|Vectors| V[(pgvector)]
    B -->|Embeddings and answers| G[Gemini API]
```

**Indexing:** PDF → page-by-page text extraction → chunking → 768-dimension embeddings → vector store

**Answering:** question → embedding → similarity search (your chunks only) → LLM → answer with citations

## 🧰 Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React, Vite, Tailwind CSS, react-markdown |
| Backend | FastAPI, LangChain, pypdf |
| AI | Gemini API or Ollama (Llama 3.1, nomic-embed-text) |
| Data | Supabase (Postgres + pgvector, Storage), ChromaDB for local mode |
| Auth | Google OAuth |
| Hosting | Vercel (frontend), Render (backend) |

## 🚀 Run Locally

### Prerequisites

- Python 3.11+
- Node.js 20.19+ or 22.12+
- A [Google OAuth Client ID](https://console.cloud.google.com/auth/clients) with `http://localhost:5173` as an authorized JavaScript origin
- [Ollama](https://ollama.com) for local models, or a Gemini API key

### 1. Clone

```bash
git clone https://github.com/PrathamV239/Document-Intelligence-API.git
cd Document-Intelligence-API
```

### 2. Backend

```bash
cd Backend
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
copy .env.example .env         # macOS / Linux: cp .env.example .env
```

Set `GOOGLE_OAUTH_CLIENT_ID` in `.env`, then choose a provider:

- **Ollama (default):** run `ollama pull llama3.1` and `ollama pull nomic-embed-text`
- **Gemini:** set `AI_PROVIDER=gemini` and `GEMINI_API_KEY`

```bash
uvicorn app.main:app --reload
```

The API runs at `http://localhost:8000`, with interactive docs at `/docs`.

### 3. Frontend

In a new terminal:

```bash
cd Frontend
npm install
copy .env.example .env         # macOS / Linux: cp .env.example .env
```

Set `VITE_GOOGLE_OAUTH_CLIENT_ID`, and set `VITE_AI_PROVIDER` to match the backend. Then:

```bash
npm run dev
```

Open `http://localhost:5173`.

### Optional: Supabase persistence

Run [`Backend/supabase/schema.sql`](Backend/supabase/schema.sql) in your Supabase SQL Editor, create a private Storage bucket, and set `PERSISTENCE_BACKEND=supabase`, `SUPABASE_URL` and `SUPABASE_SECRET_KEY` in the backend `.env`.

> Keep the secret key on the server. Never add it to the frontend.

## 📡 API Reference

| Method | Endpoint | Auth | Description |
|---|---|:---:|---|
| `GET` | `/` | | Health check |
| `GET` | `/me` | ✅ | Current user |
| `POST` | `/upload` | ✅ | Upload and index a PDF |
| `POST` | `/ask` | ✅ | Ask a question (server-sent events) |
| `GET` | `/documents` | ✅ | List your documents |
| `GET` | `/documents/{document_id}/download` | ✅ | Download a PDF (Supabase mode) |
| `DELETE` | `/documents/{identifier}` | ✅ | Delete a document |

## 🧪 Tests

```bash
cd Backend
python -m unittest discover tests
```

Covers chunking quality and blocking cross-account document access.

## ⚠️ Limitations

- PDF only, and scanned (image-only) PDFs aren't supported
- In Gemini mode, document text is sent to Google's API

## 👤 Author

**Pratham Vidhani**

[![LinkedIn](https://img.shields.io/badge/LinkedIn-0A66C2?style=flat-square)](https://linkedin.com/in/prathamvidhani)
[![GitHub](https://img.shields.io/badge/GitHub-181717?style=flat-square&logo=github)](https://github.com/PrathamV239)

---

<div align="center">

⭐ **If you found this project useful, consider giving it a star.**

</div>
