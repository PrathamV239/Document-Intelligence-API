import os
from urllib.parse import quote

import httpx


class SupabasePersistenceError(Exception):
    pass


def _configured() -> tuple[str, str]:
    url = (os.getenv("SUPABASE_URL") or "").rstrip("/")
    secret_key = os.getenv("SUPABASE_SECRET_KEY")
    if not url or not secret_key:
        raise SupabasePersistenceError("Supabase persistence is not configured.")
    return url, secret_key


def _headers(secret_key: str) -> dict[str, str]:
    return {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
    }


def _request(method: str, path: str, **kwargs) -> httpx.Response:
    url, secret_key = _configured()
    headers = dict(_headers(secret_key))
    headers.update(kwargs.pop("headers", {}) or {})
    try:
        response = httpx.request(method, f"{url}{path}", headers=headers, timeout=30, **kwargs)
    except httpx.RequestError as exc:
        raise SupabasePersistenceError("Could not reach Supabase.") from exc
    if response.status_code >= 400:
        raise SupabasePersistenceError(f"Supabase request failed (HTTP {response.status_code}).")
    return response


def _user_url_segment(user_id: str) -> str:
    return quote(user_id, safe="-_.~")


def _filename_url_segment(filename: str) -> str:
    return quote(filename, safe="-_.~")


def _provider_model(provider: str) -> tuple[str, str]:
    if provider == "gemini":
        return provider, os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
    return "ollama", os.getenv("EMBEDDING_MODEL", "nomic-embed-text")


def upload_pending(user_id: str, filename: str, file_path: str) -> str:
    pending_name = f".pending-{os.path.basename(file_path)}-{filename}"
    object_path = f"{_user_url_segment(user_id)}/{_filename_url_segment(pending_name)}"
    url, secret_key = _configured()
    try:
        with open(file_path, "rb") as upload:
            response = httpx.put(
                f"{url}/storage/v1/object/documents/{object_path}",
                headers={
                    **_headers(secret_key),
                    "Content-Type": "application/pdf",
                    "x-upsert": "true",
                },
                content=upload,
                timeout=60,
            )
    except (OSError, httpx.RequestError) as exc:
        raise SupabasePersistenceError("Could not upload PDF to storage.") from exc
    if response.status_code >= 400:
        raise SupabasePersistenceError("Could not upload PDF to storage.")
    return pending_name


def finalize_upload(user_id: str, filename: str, file_path: str, pending_name: str) -> None:
    url, secret_key = _configured()
    object_path = f"{_user_url_segment(user_id)}/{_filename_url_segment(filename)}"
    try:
        with open(file_path, "rb") as upload:
            response = httpx.put(
                f"{url}/storage/v1/object/documents/{object_path}",
                headers={
                    **_headers(secret_key),
                    "Content-Type": "application/pdf",
                    "x-upsert": "true",
                },
                content=upload,
                timeout=60,
            )
    except (OSError, httpx.RequestError) as exc:
        raise SupabasePersistenceError("Could not finalize PDF storage.") from exc
    if response.status_code >= 400:
        raise SupabasePersistenceError("Could not finalize PDF storage.")
    delete_storage_object(user_id, pending_name)


def delete_storage_object(user_id: str, filename: str) -> None:
    object_path = f"{_user_url_segment(user_id)}/{_filename_url_segment(filename)}"
    raw_object_path = f"{user_id}/{filename}"
    try:
        _request(
            "DELETE",
            f"/storage/v1/object/documents/{object_path}",
            headers={"Content-Type": "application/json"},
        )
        return
    except SupabasePersistenceError:
        pass
    _request(
        "DELETE",
        "/storage/v1/object/documents",
        headers={"Content-Type": "application/json"},
        json={"prefixes": [raw_object_path]},
    )


def get_document_by_id(document_id: str, user_id: str) -> dict | None:
    provider, model = _provider_model(os.getenv("AI_PROVIDER", "ollama").lower())
    documents = _request(
        "GET",
        "/rest/v1/documents",
        params={
            "select": "id,filename,provider,embedding_model",
            "id": f"eq.{document_id}",
            "user_id": f"eq.{user_id}",
            "provider": f"eq.{provider}",
            "embedding_model": f"eq.{model}",
        },
    ).json()
    return documents[0] if documents else None


def download_document(document_id: str, user_id: str) -> tuple[str, bytes]:
    document = get_document_by_id(document_id, user_id)
    if not document:
        raise SupabasePersistenceError("Document not found.")
    filename = document["filename"]
    object_path = f"{_user_url_segment(user_id)}/{_filename_url_segment(filename)}"
    url, secret_key = _configured()
    try:
        response = httpx.get(
            f"{url}/storage/v1/object/documents/{object_path}",
            headers=_headers(secret_key),
            timeout=60,
        )
    except httpx.RequestError as exc:
        raise SupabasePersistenceError("Could not download PDF from storage.") from exc
    if response.status_code >= 400:
        raise SupabasePersistenceError("Could not download PDF from storage.")
    return filename, response.content


def delete_document_by_id(document_id: str, user_id: str) -> bool:
    document = get_document_by_id(document_id, user_id)
    if not document:
        return False
    filename = document["filename"]
    provider, model = _provider_model(os.getenv("AI_PROVIDER", "ollama").lower())
    table = "document_chunks_gemini" if provider == "gemini" else "document_chunks_ollama"
    _request(
        "DELETE",
        f"/rest/v1/{table}",
        params={"document_id": f"eq.{document_id}", "user_id": f"eq.{user_id}"},
        headers={"Prefer": "return=minimal"},
    )
    _request(
        "DELETE",
        "/rest/v1/documents",
        params={"id": f"eq.{document_id}", "user_id": f"eq.{user_id}"},
        headers={"Prefer": "return=minimal"},
    )
    delete_storage_object(user_id, filename)
    return True


def replace_chunks(
    chunks: list[str],
    source: str,
    user_id: str,
    provider: str,
    embedding_model: str,
    embeddings: list[list[float]],
    page_numbers: list[int] | None = None,
) -> None:
    if len(chunks) != len(embeddings):
        raise SupabasePersistenceError("Embedding count does not match chunk count.")

    documents = _request(
        "GET",
        "/rest/v1/documents",
        params={
            "select": "id",
            "user_id": f"eq.{user_id}",
            "filename": f"eq.{source}",
            "provider": f"eq.{provider}",
            "embedding_model": f"eq.{embedding_model}",
        },
    ).json()

    if documents:
        document_id = documents[0]["id"]
        _request(
            "PATCH",
            "/rest/v1/documents",
            params={"id": f"eq.{document_id}", "user_id": f"eq.{user_id}"},
            headers={"Content-Type": "application/json", "Prefer": "return=minimal"},
            json={"filename": source, "chunk_count": len(chunks), "updated_at": "now()"},
        )
    else:
        created = _request(
            "POST",
            "/rest/v1/documents",
            headers={"Content-Type": "application/json", "Prefer": "return=representation"},
            json={
                "user_id": user_id,
                "filename": source,
                "provider": provider,
                "embedding_model": embedding_model,
                "chunk_count": len(chunks),
            },
        ).json()
        if not created:
            raise SupabasePersistenceError("Could not create document metadata.")
        document_id = created[0]["id"]

    table = "document_chunks_gemini" if provider == "gemini" else "document_chunks_ollama"

    rows = [
        {
            "document_id": document_id,
            "user_id": user_id,
            "filename": source,
            "chunk_index": index,
            "page": page_numbers[index] if page_numbers else 0,
            "content": chunk,
            "embedding": embedding,
        }
        for index, (chunk, embedding) in enumerate(zip(chunks, embeddings))
    ]
    if rows:
        _request(
            "POST",
            f"/rest/v1/{table}",
            params={"on_conflict": "document_id,chunk_index"},
            headers={
                "Content-Type": "application/json",
                "Prefer": "resolution=merge-duplicates,return=minimal",
            },
            json=rows,
        )
        _request(
            "DELETE",
            f"/rest/v1/{table}",
            params={
                "document_id": f"eq.{document_id}",
                "user_id": f"eq.{user_id}",
                "chunk_index": f"gt.{len(chunks) - 1}",
            },
            headers={"Prefer": "return=minimal"},
        )
    else:
        _request(
            "DELETE",
            f"/rest/v1/{table}",
            params={"document_id": f"eq.{document_id}", "user_id": f"eq.{user_id}"},
            headers={"Prefer": "return=minimal"},
        )


def query_similar(question_embedding: list[float], k: int, user_id: str, provider: str) -> list[dict]:
    provider, model = _provider_model(provider)
    del model
    rpc = "match_document_chunks_gemini" if provider == "gemini" else "match_document_chunks_ollama"
    response = _request(
        "POST",
        f"/rest/v1/rpc/{rpc}",
        headers={"Content-Type": "application/json"},
        json={
            "filter_user_id": user_id,
            "match_count": k,
            "query_embedding": question_embedding,
        },
    )
    return response.json()


def query_document_chunks(
    question_embedding: list[float],
    k: int,
    user_id: str,
    document_id: str,
    provider: str,
) -> list[dict]:
    rows = query_similar(question_embedding, k, user_id, provider)
    return [row for row in rows if row.get("document_id") == document_id]


def list_documents(user_id: str, provider: str) -> list[dict]:
    provider, model = _provider_model(provider)
    response = _request(
        "GET",
        "/rest/v1/documents",
        params={
            "select": "filename,chunk_count",
            "user_id": f"eq.{user_id}",
            "provider": f"eq.{provider}",
            "embedding_model": f"eq.{model}",
            "order": "filename.asc",
        },
    )
    return [
        {"filename": item["filename"], "chunks": item["chunk_count"]}
        for item in response.json()
    ]


def delete_document(source: str, user_id: str, provider: str) -> bool:
    provider, model = _provider_model(provider)
    documents = _request(
        "GET",
        "/rest/v1/documents",
        params={
            "select": "id",
            "user_id": f"eq.{user_id}",
            "filename": f"eq.{source}",
            "provider": f"eq.{provider}",
            "embedding_model": f"eq.{model}",
        },
    ).json()
    if not documents:
        return False
    document_id = documents[0]["id"]
    _request(
        "DELETE",
        "/rest/v1/documents",
        params={"id": f"eq.{document_id}", "user_id": f"eq.{user_id}"},
        headers={"Prefer": "return=minimal"},
    )
    delete_storage_object(user_id, source)
    return True
