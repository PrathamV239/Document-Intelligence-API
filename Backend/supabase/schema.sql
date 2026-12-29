-- Document Intelligence Supabase schema
-- REVIEW ONLY: do not run until approved.
-- The application will use the service_role key from the server only.

create extension if not exists vector with schema extensions;

-- Document metadata owned by the verified Google subject.
create table if not exists public.documents (
    id uuid primary key default gen_random_uuid(),
    user_id text not null,
    filename text not null,
    provider text not null
        constraint documents_provider_check check (provider in ('ollama', 'gemini')),
    embedding_model text not null,
    chunk_count integer not null default 0
        constraint documents_chunk_count_check check (chunk_count >= 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (user_id, filename, provider, embedding_model),
    unique (id, user_id)
);

alter table public.documents enable row level security;
alter table public.documents force row level security;

-- Ollama vectors. nomic-embed-text currently uses 768 dimensions.
create table if not exists public.document_chunks_ollama (
    id bigint generated always as identity primary key,
    document_id uuid not null references public.documents(id) on delete cascade,
    user_id text not null,
    filename text not null,
    chunk_index integer not null,
    page integer not null default 0,
    content text not null,
    embedding extensions.vector(768) not null,
    unique (document_id, chunk_index),
    foreign key (document_id, user_id)
        references public.documents (id, user_id)
        on delete cascade
);

alter table public.document_chunks_ollama enable row level security;
alter table public.document_chunks_ollama force row level security;

-- Gemini vectors are kept in a separate table so embedding spaces cannot mix.
-- The application must request 768 output dimensions for gemini-embedding-001.
create table if not exists public.document_chunks_gemini (
    id bigint generated always as identity primary key,
    document_id uuid not null references public.documents(id) on delete cascade,
    user_id text not null,
    filename text not null,
    chunk_index integer not null,
    page integer not null default 0,
    content text not null,
    embedding extensions.vector(768) not null,
    unique (document_id, chunk_index),
    foreign key (document_id, user_id)
        references public.documents (id, user_id)
        on delete cascade
);

alter table public.document_chunks_gemini enable row level security;
alter table public.document_chunks_gemini force row level security;

create index if not exists documents_user_provider_idx
    on public.documents (user_id, provider, embedding_model);

create index if not exists document_chunks_ollama_document_idx
    on public.document_chunks_ollama (document_id);

create index if not exists document_chunks_gemini_document_idx
    on public.document_chunks_gemini (document_id);

create index if not exists document_chunks_ollama_user_idx
    on public.document_chunks_ollama (user_id);

create index if not exists document_chunks_gemini_user_idx
    on public.document_chunks_gemini (user_id);

-- No RLS policies are intentionally created for these tables.
-- The server is the only application identity and uses service_role.
-- PostgreSQL service_role bypasses RLS, subject to table privileges below.

revoke all on table public.documents from public, anon, authenticated;
revoke all on table public.document_chunks_ollama from public, anon, authenticated;
revoke all on table public.document_chunks_gemini from public, anon, authenticated;

revoke all on sequence public.document_chunks_ollama_id_seq
    from public, anon, authenticated;

revoke all on sequence public.document_chunks_gemini_id_seq
    from public, anon, authenticated;

grant usage on schema public to service_role;

grant select, insert, update, delete
    on table public.documents to service_role;

grant select, insert, update, delete
    on table public.document_chunks_ollama to service_role;

grant select, insert, update, delete
    on table public.document_chunks_gemini to service_role;

grant usage, select
    on sequence public.document_chunks_ollama_id_seq to service_role;

grant usage, select
    on sequence public.document_chunks_gemini_id_seq to service_role;

create or replace function public.match_document_chunks_ollama(
    filter_user_id text,
    match_count integer,
    query_embedding extensions.vector(768)
)
returns table (
    id bigint,
    document_id uuid,
    user_id text,
    filename text,
    chunk_index integer,
    page integer,
    content text,
    similarity double precision
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
    select
        c.id,
        c.document_id,
        c.user_id,
        c.filename,
        c.chunk_index,
        c.page,
        c.content,
        1 - (c.embedding <=> query_embedding) as similarity
    from public.document_chunks_ollama c
    where c.user_id = filter_user_id
    order by c.embedding <=> query_embedding
    limit greatest(match_count, 0);
$$;

create or replace function public.match_document_chunks_gemini(
    filter_user_id text,
    match_count integer,
    query_embedding extensions.vector(768)
)
returns table (
    id bigint,
    document_id uuid,
    user_id text,
    filename text,
    chunk_index integer,
    page integer,
    content text,
    similarity double precision
)
language sql
stable
security invoker
set search_path = public, extensions
as $$
    select
        c.id,
        c.document_id,
        c.user_id,
        c.filename,
        c.chunk_index,
        c.page,
        c.content,
        1 - (c.embedding <=> query_embedding) as similarity
    from public.document_chunks_gemini c
    where c.user_id = filter_user_id
    order by c.embedding <=> query_embedding
    limit greatest(match_count, 0);
$$;

revoke all on function public.match_document_chunks_ollama(text, integer, extensions.vector)
    from public, anon, authenticated;
revoke all on function public.match_document_chunks_gemini(text, integer, extensions.vector)
    from public, anon, authenticated;

grant execute
    on function public.match_document_chunks_ollama(text, integer, extensions.vector)
    to service_role;

grant execute
    on function public.match_document_chunks_gemini(text, integer, extensions.vector)
    to service_role;
