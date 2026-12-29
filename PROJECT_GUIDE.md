# Document Intelligence Project Guide

This guide explains the repository for interview preparation and project review. It uses only information visible in the code and documents in this repository. No API keys, passwords, or `.env` values are included.

## Status legend

- **Done**: implemented in the current code.
- **In progress**: partly implemented or has an important implementation gap.
- **Planned**: described in the upgrade plan or future work, but not implemented here.

## 1. Project, problem and pitches

### What the project does

Document Intelligence is a full-stack application for asking questions about uploaded PDF documents. A user signs in, uploads a PDF, and receives natural-language answers based on relevant parts of that PDF. The backend extracts text, splits it into chunks, creates embeddings, searches for relevant chunks, sends that context to an LLM, and streams the result to the React interface. It can show source filenames and PDF page citations.

### Problem it solves

Reading long PDFs manually is slow, and normal keyword search may miss concepts expressed with different words. This project turns document text into searchable semantic representations and uses retrieval plus generation to answer questions with document context. It is intended to reduce search time and help users locate supporting pages.

### 30-second interview pitch

> Document Intelligence is a full-stack RAG application for PDF question answering. Users sign in with Google, upload PDFs, and receive answers grounded in retrieved document chunks. I built the FastAPI and React application, added Google token verification and per-user document isolation, and implemented Ollama and Gemini providers. The system extracts PDF text by page, creates overlapping chunks, stores embeddings in ChromaDB, retrieves semantically relevant and neighbouring chunks, and streams answers with source and page citations. The project also covers PDF size/path protection, provider/model namespace separation, retry handling, and deployment planning for persistent storage.

### 2-minute interview pitch

> The problem was to make large PDF documents searchable by meaning rather than only by exact keywords. I created a React/Vite/Tailwind frontend and a FastAPI backend. Google sign-in provides an identity to the frontend, and the backend verifies the Google ID token instead of trusting the browser alone.

> When a PDF is uploaded, the backend enforces PDF type and size limits, streams the file to a temporary file, extracts text separately for each page, and creates chunks. The application has Ollama as a local option and Gemini as an online option. Depending on the provider, embeddings are sent to Ollama or Gemini and stored in provider/model-specific Chroma collections. Metadata includes the source filename, Google subject identifier, page number and chunk index.

> A question is embedded and used for vector similarity search. The code over-fetches candidates and adds adjacent chunks for better context. The backend builds a prompt that allows only document context and asks the model to cite pages and say when information is missing. Answers are sent through a Server-Sent Events-style response to the React UI. It has timings for PDF reading, chunking, embedding, retrieval and generation.

> I added path sanitisation, a 20 MB limit while reading, logging instead of internal error text, non-blocking calls for expensive work, re-upload staging, and per-user filtering for list/query/delete operations. I also fixed practical problems: Ollama could be slow locally, incomplete retrieval needed heading/list handling and neighbours, and an unsupported Gemini thinking setting caused failures. Two-account backend isolation was tested with simulated identities.

> A remaining important area is deployment: local uploads and Chroma are currently local and not yet guaranteed persistent in hosted environments. Supabase pgvector and storage and managed hosting are planned, and deployment should not happen until persistence is verified.

## 2. Tech stack and alternatives

| Technology | Status | Why it was chosen | Trade-off / alternative |
|---|---|---|---|
| React | Done | Component-based UI for login, upload, documents and chat. | Larger framework/learning overhead than plain HTML/JS; Next.js could add routing/SSR but is unnecessary for this SPA. |
| Vite | Done | Fast local development and a simple React build setup. | CRA was older/heavier; Vite is appropriate for this SPA. |
| Tailwind CSS | Done | Utility classes and fast responsive UI styling. | A component library could give more ready-made components, but may add abstractions and bundle weight. |
| ReactMarkdown | Done | Renders model output as Markdown safely as React components. | Raw `dangerouslySetInnerHTML` would be unsafe and require sanitisation. |
| FastAPI | Done | Typed Python APIs, OpenAPI docs and async support. | Django/Flask are alternatives, but FastAPI fits a small API and async upload/streaming needs. |
| Pydantic | Done | Request validation for questions and configuration of data shapes. | Manual validation is possible but less structured and easier to get wrong. |
| pypdf | Done | Extract PDF text in Python. | OCR tools are needed for scanned PDFs; pypdf text extraction does not OCR. |
| LangChain | Done | Integrates text splitters, Ollama, Chroma and document abstractions. | Direct SDK calls are lighter, but LangChain provides familiar RAG building blocks. |
| Ollama | Done | Local, open-source LLM and embedding option with no API key. | Local speed depends on machine resources and setup; hosted providers are easier to scale. |
| Gemini | Done (code) | Hosted free-tier-capable answer and embedding option. | API limits, privacy, network dependence and possible model availability changes. |
| ChromaDB | Done | Simple persistent local vector database for this project. | Supabase pgvector or Qdrant would be better for managed deployment; local Chroma needs persistent hosted storage. |
| Google OAuth/ID tokens | Done | Familiar sign-in; backend verifies Google ID tokens. | Firebase Auth/Auth0 would add features/services but more setup/cost. |
| Server-Sent Events | In progress | Streams answer text to the frontend. | WebSockets are more complex for one-way answer streaming. |
| Supabase pgvector/storage | Planned | Chosen for Phase 3's managed database/vector and file persistence plan. | Supabase free projects can pause and have quotas. |
| Vercel / Render | Planned | Vercel is a simple frontend host and Render is a simple Python backend host. | Free services sleep or have limits; local filesystem persistence is not guaranteed. |

## 3. Architecture and flow

### Architecture diagram

```mermaid
flowchart LR
    U[User browser] -->|Google sign-in| G[Google OAuth]
    G -->|ID credential| U
    U -->|Bearer ID token + requests| F[React + Vite + Tailwind]
    F -->|REST/SSE| A[FastAPI]
    A -->|Verify token| V[Google token verification]
    A -->|PDF and metadata| P[PDF processor]
    P -->|Pages and chunks| E[Embedding provider]
    E -->|Ollama or Gemini| C[ChromaDB collection]
    C -->|Similar and neighbour chunks| A
    A -->|Prompt/context| L[Ollama or Gemini]
    L -->|Answer stream| A
    A -->|SSE| F
```

### Login flow

1. The React app requests Google sign-in through `@react-oauth/google`.
2. Google returns an ID credential.
3. The frontend stores it in `sessionStorage` and sends it as `Authorization: Bearer <credential>`.
4. FastAPI checks for the header and configured OAuth client ID.
5. `google.oauth2.id_token.verify_oauth2_token` verifies issuer/audience/signature as implemented by the Google auth library.
6. The backend uses the `sub` claim as the internal user key.
7. `/me` returns selected claims such as email/name for display.
8. Logout clears the Google credential, session storage, chat, document list and Google auto-select state.

### Upload flow

1. Frontend sends multipart PDF data to `/upload`.
2. Backend checks PDF filename and extension.
3. The upload is read in chunks while total bytes are checked against 20 MB.
4. A temporary `.part` file is written.
5. `pypdf` reads text page by page.
6. Chunks are created per page with the configured text splitter.
7. Provider/model-specific collection names keep Ollama and Gemini vectors separate.
8. Chunk metadata includes source, user ID, page and chunk index.
9. New chunks are added before old same-source/same-user chunks are deleted, so re-upload is staged for vector replacement.
10. After successful indexing, the temporary file is moved to a per-user local upload directory.

One caveat: if saving the final file fails after indexing, the code may report a save failure while vectors may already have been updated. This is a trade-off/known improvement area.

### Chunking flow

- Default chunk size: 1000 characters.
- Default overlap: 150 characters.
- Separators prefer paragraph breaks, line breaks and sentence-like separators.
- Text is split per PDF page.
- Heading-plus-list blocks are rewritten to keep the heading attached to following list text.
- Metadata keeps the source page number and chunk position.

### Embedding and retrieval flow

1. The question or chunk text is sent to the configured embedding provider.
2. Gemini embeddings are batched and retried; Ollama embeddings use the configured Ollama embedding model.
3. Chroma performs similarity search.
4. The query is scoped to `user_id`.
5. The code requests 8 candidates and adds adjacent chunks within `chunk_index ± 1` for the same source/document.
6. Retrieved text is passed to the prompt with page labels.

### Answering and streaming flow

1. FastAPI builds a prompt that instructs the model to use only uploaded-document context.
2. The prompt asks for page citations and for a clear “not enough information” response.
3. Ollama or Gemini generates answer text.
4. Gemini answer chunks are collected from the SDK stream inside `generate_answer_chunks`, then FastAPI sends Server-Sent Events.
5. React reads SSE events and appends answer text.
6. Metadata events provide sources, page citations and timings.

**Status: In progress** for end-to-end streaming. The frontend and SSE API are implemented, but provider streaming is collected before the FastAPI SSE loop rather than being forwarded incrementally at every provider event.

## 4. Folder structure and important files

### Repository folders

| Path | Purpose |
|---|---|
| `Backend/app/` | FastAPI application code. |
| `Backend/app/auth.py` | Google token verification and in-process rate limiting. |
| `Backend/app/main.py` | App creation, CORS, routers and `/`, `/me` endpoints. |
| `Backend/app/routers/` | Upload, ask, and document API routes. |
| `Backend/app/services/` | PDF processing and vector store/provider code. |
| `Backend/tests/` | Document chunk/page tests and sample questions. |
| `Frontend/src/` | React application, styles and entrypoint. |
| `Frontend/public/` | Static assets/icons. |
| `Backend/.env.example` | Example variable names; no usable secrets. |
| `Frontend/.env.example` | Example frontend variable names. |
| `README.md` | Setup and original project overview; some sections are now stale because Gemini/auth changes were added. |
| `UPGRADE_PLAN.md` | Four-phase upgrade plan and rules. |

### Important backend files

- `main.py`: loads environment configuration, sets CORS, includes routers and exposes `/` and `/me`.
- `auth.py`: validates bearer Google ID tokens and enforces in-memory, per-user/action rate windows.
- `routers/upload.py`: validates, streams and limits uploads; extracts pages; chunks; embeds; saves per-user file.
- `routers/ask.py`: retrieves context and streams answers.
- `routers/documents.py`: lists/deletes current-user documents and per-user files.
- `document_processor.py`: filename sanitisation, PDF page extraction, chunking and local upload paths.
- `vector_store.py`: Ollama/Gemini embeddings, Chroma collections, add/query/list/delete operations and neighbour expansion.

### Important frontend files

- `src/main.jsx`: Google OAuth provider and React root.
- `src/App.jsx`: login, logout, upload, document list/delete, question chat and SSE reading.
- `src/index.css`: Tailwind import and visual theme variables.
- `vite.config.js`: React and Tailwind Vite plugins.

### API endpoints

| Method | Endpoint | Status | Purpose |
|---|---|---|---|
| GET | `/` | Done | Health check. |
| GET | `/me` | Done | Return selected verified identity claims. |
| POST | `/upload` | Done | Authenticated PDF upload/indexing. |
| GET | `/documents` | Done | Authenticated current-user document list. |
| DELETE | `/documents/{filename}` | Done | Authenticated current-user document delete. |
| POST | `/ask` | Done | Authenticated streaming RAG answer. |

## 5. RAG concepts in this project

- **Chunk size**: default 1000 characters. This controls how much text enters one embedding/search unit. Larger chunks give more context but can dilute relevance; smaller chunks are precise but may lose context.
- **Overlap**: default 150 characters. Adjacent chunks share text so concepts near boundaries are less likely to be lost.
- **Paragraph/sentence-aware splitting**: the text splitter uses separators including paragraph and sentence-like boundaries, although exact splitting still depends on text and chunk limits.
- **Embeddings**: numeric vectors that represent text meaning. Ollama's configured embedding model or Gemini embedding requests create vectors.
- **Similarity search**: Chroma compares the question vector to chunk vectors and returns nearest candidates.
- **Neighbour chunks**: after top candidates are found, chunks with `chunk_index ± 1` from the same source and user can be added to preserve surrounding context.
- **Page citations**: chunk metadata stores page number, and prompt context includes `[Page N]`.
- **Source citations**: answer responses include source filenames and page/filename pairs for retrieved chunks.
- **Grounding**: the prompt says to use only supplied document context and say when information is missing.

Limit: citations are not guaranteed to prove every sentence. The model can still misattribute or omit sources, so answer citations should be treated as support rather than a formal proof.

## 6. Security

### Done

- Google ID credential is sent in a bearer header.
- Backend verifies a Google OAuth 2.0 token against a configured Google OAuth client ID.
- Backend expects `sub` to exist and uses it as the internal user key.
- Vector store operations filter or delete with user ID.
- Upload and file paths use per-user directories.
- Filename path traversal characters/path separators are handled and filenames are sanitised.
- PDF type and a 20 MB streamed limit are enforced.
- Internal vector-store and LLM exception text is not returned directly in most routes; server logs retain details.
- CORS origins come from environment configuration.
- Provider/API keys are kept in environment configuration and `.env` is git-ignored.
- Provider/model-specific Chroma collection names reduce cross-provider vector mixing.

### In progress / limitations

- Rate limits are process-memory structures; they reset/reproduce inconsistently across multiple backend processes or restarts.
- Per-user document count limit and upload/ask limits exist, but should be backed by persistent/configured infrastructure for deployed guarantees.
- Local files and Chroma need persistent deployed storage.
- Session credential is in browser session storage; revocation/session security and stronger deployment controls can be improved.
- Legacy pre-login documents: the chosen policy was to keep them inaccessible rather than delete or automatically assign. **Planned/operationally undecided** until an ownership migration procedure is implemented.

### Upload protection

The code checks PDF filename/extension, streams and counts bytes, rejects oversized/empty files and uses a temporary random filename. It sanitises names and uses per-user directories. Encrypted or unreadable PDF states are handled as document processing errors.

## 7. Real problems and fixes

### Slow Ollama

**Problem:** Ollama/PDF embeddings and generation depend heavily on local CPU/GPU and model startup. A fully local setup can feel slow.

**Fix:** moved expensive PDF, embedding and LLM work off the FastAPI event loop with worker threads/background async boundaries, added timings, and added Gemini as an hosted-provider option selected by environment. Ollama remains supported for local use.

**Do not claim a measured speed improvement** because no reproducible benchmark is stored in the repository.

### Incomplete retrieval

**Problem:** relevant lists could be cut off or headings could become detached from following items.

**Fix:** page-aware chunks, heading/list block attachment logic, over-fetching (8 candidates in ask), and neighbouring chunk expansion. A generic heading/list regression test was added.

**In progress:** retrieval quality still needs real evaluation across more documents and queries.

### Unsupported Gemini thinking setting

**Problem:** a streaming/thinking change used `thinking_budget=0`, then `thinking_level="low"` in a GenerateContent configuration. The installed SDK rejected `thinking_level` as unsupported in that configuration.

**Fix:** removed the unsupported setting and used a real Gemini streaming request successfully with default thinking behavior in the GenerateContent API available to the installed SDK.

**Important:** Gemini Helium documentation in the repository session indicated newer thinking controls in an Interactions API. This guide should not assume those controls are available through every SDK/version; SDK and API compatibility must be verified again before configuring a low thinking level.

### Re-upload replacement

**Problem:** re-uploading could remove old data before replacement success.

**Fix:** for vector replacement, new chunks are added before old same-source/same-user chunks are deleted. The upload file is moved to final storage only after processing/indexing.

**Known gap:** all-or-nothing file/vector/final-save handling could be improved; a transaction or rollback design is not present.

### Internal exception leakage

**Problem:** internal text may be useful for operators but unsafe/confusing for users.

**Fix:** routes generally return friendly HTTP 503/422 messages and log detailed server exceptions.

## 8. Limitations, future work and trade-offs

### Current limitations

- README “fully local/free/no external API” claims are stale if Gemini/provider or Google auth is enabled.
- Local uploads and Chroma are not guaranteed persistent on hosted ephemeral filesystems.
- No Phase 3 managed deployment is implemented.
- Streaming provider chunks are collected before SSE, as noted above.
- In-memory rate limiting is not distributed.
- Legacy documents need an explicit ownership migration policy.
- Scanned/image-only PDFs generally need OCR.
- Retrieval quality is not measured with a documented evaluation dataset.
- No formal end-to-end test suite or CI configuration is visible.
- Google OAuth and Gemini configuration require setup and may depend on account/project settings.
- Free-tier limits and model availability can change.
- Browser session storage is weaker than a carefully designed refresh-token/cookie session.
- Delete is based on filename and user, which can have collision/rename semantics.
- Answer generation can hallucinate even with grounding instructions.

### Planned / future

- Supabase Storage and pgvector or Qdrant Cloud.
- Persistent deployed uploads and vectors.
- Document selection for questions.
- Chat history and follow-up questions.
- Matching snippets and better citation evidence.
- OCR.
- Better mobile/loading/error states.
- More tests and sample-question quality evaluation.
- Distributed rate limits and stronger per-user quotas.
- Re-indexing workflow for embedding-model changes.
- Stronger replacement/rollback transactions.
- Provider health/fallback and user-facing quota messages.
- README update for mixed Ollama/Gemini and deployment.

### Trade-offs

- Ollama: privacy/local control vs setup and hardware speed.
- Gemini: easier hosted speed vs API/network/privacy/free-tier limits.
- Chroma: simple local setup vs deployment persistence and scale.
- pgvector/Qdrant: managed deployment vs service setup and quotas.
- 1000-character chunks: good general starting point vs less ideal for each PDF layout.
- Neighbour chunks: more context vs more prompt cost/noise.
- Google OAuth: familiar sign-in vs account/provider and OAuth configuration.

## 9. Interview questions and answers

1. **What is RAG?**  
   Retrieval-Augmented Generation combines document retrieval with an LLM. Relevant chunks are found and supplied as context so the model can answer with document evidence.

2. **Why not send the whole PDF to the model?**  
   PDFs can exceed context limits and cost/memory can grow. Retrieval sends only likely relevant chunks.

3. **What happens during upload?**  
   The PDF is validated and streamed to temporary storage, text is extracted by page, chunks are embedded, metadata is stored and the file is saved per user.

4. **What is an embedding?**  
   A numeric vector representing text meaning for semantic comparison.

5. **Why can embeddings find semantically similar text?**  
   Similar concepts tend to have similar vectors under a trained embedding model; similarity search compares vector positions.

6. **What is cosine similarity?**  
   It compares the angle/direction of vectors. It is commonly used for semantic similarity, although the exact similarity implementation depends on the vector database.

7. **What is chunk size?**  
   The target maximum text length for a chunk. Here it defaults to 1000 characters.

8. **What is overlap and why use it?**  
   Overlap repeats text across neighbouring chunks so context near boundaries is less likely to disappear. This project uses 150 characters by default.

9. **Why page-aware chunking?**  
   It preserves page provenance for citations.

10. **What are neighbour chunks?**  
    Adjacent chunks added around search hits to give more surrounding context.

11. **Why might retrieval miss the right content?**  
    Poor chunking, embedding mismatch, ambiguous queries, layout/heading problems or insufficient candidates can miss relevant passages.

12. **How does the project reduce cross-user leaks?**  
    Backend queries filter vector metadata by `user_id`, and delete/list operations use the verified subject.

13. **Can frontend-only checks protect data?**  
    No. The backend must verify identity and enforce isolation for every operation.

14. **How is the Google token verified?**  
    The backend uses Google's ID-token verification library with the configured OAuth client ID and checks that `sub` exists.

15. **What does `sub` represent?**  
    Google's stable subject identifier for the account in the OAuth context.

16. **Why not trust email alone?**  
    Identity and account mapping should use stable verified claims and backend policy; email can change and should not replace careful identity design.

17. **How is a 20 MB file limit enforced?**  
    Bytes are counted as the multipart upload is streamed and the request is stopped when the limit is exceeded.

18. **How is path traversal reduced?**  
    Filenames are reduced to a basename and unsafe characters are replaced/removed.

19. **Why not read the whole file for size checking?**  
    Reading in memory may be wasteful and can allow uncontrolled memory use. Streaming checks size while data arrives.

20. **Why are blocking PDF/embedding/LLM operations offloaded?**  
    FastAPI's event loop should not be blocked by slow CPU/network work.

21. **Why provider/model-specific collections?**  
    Vectors from different embedding spaces/models should not be mixed because similarity distances may not be comparable.

22. **What happens if embedding models change?**  
    Existing vectors should be re-indexed or isolated; a stored index made with another model is not necessarily compatible.

23. **Why stage re-uploading?**  
    It avoids deleting old vectors before a replacement embedding succeeds.

24. **What is a limitation of re-upload staging?**  
    File/vector/final-save operations are not one database transaction, so crashes or save failures can leave partial state.

25. **What is Server-Sent Events?**  
    A one-way HTTP streaming mechanism for server-to-browser events, suitable for answer text.

26. **Is the current streaming fully incremental?**  
    In the code, not fully: provider chunks are collected in `generate_answer_chunks`, then FastAPI sends SSE events. The frontend receives SSE, but provider events are not forwarded immediately end-to-end.

27. **What is Gemini?**  
    Google's hosted AI model/API option used in this code for embeddings and answers.

28. **Why keep Ollama?**  
    Local Ollama preserves a no-hosted-provider/local-first option for users who set up and run Ollama themselves.

29. **What are the main deployment risks?**  
    Ephemeral hosted filesystems, sleep/cold starts, persistent vector storage, provider quotas, OAuth origins and secret management.

30. **What would you improve first?**  
    Persistent deployed storage (object store plus managed vector database), real end-to-end streaming, transactional re-index/re-upload handling, an evaluation dataset and distributed rate limiting.

## 10. Resume bullets and summary

### Resume bullets

- Built a full-stack PDF RAG application with React/Vite, FastAPI, LangChain, ChromaDB and Ollama/Gemini, including page-aware chunking and streamed answers.
- Implemented Google OAuth ID-token verification and per-user document/vector isolation for upload, list, query and delete operations.
- Designed a PDF upload pipeline with streamed 20 MB enforcement, filename sanitisation, temporary files and re-upload staging.
- Improved retrieval with heading/list preservation, 8-candidate over-fetching and neighbouring chunk expansion, plus source and page citations.
- Added provider/model-specific vector namespaces, Gemini batching/retries, server timings, privacy/rate-limit handling and focused chunk-quality tests.

### 2-line project summary

Document Intelligence is a full-stack PDF question-answering application that uses RAG to retrieve relevant document sections and generate grounded streamed answers with source and page citations. It supports local Ollama or Gemini and includes Google sign-in, per-user data isolation and PDF upload protections.
