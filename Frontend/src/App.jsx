import ReactMarkdown from 'react-markdown';
import { useState, useEffect, useCallback, useRef } from 'react';
import { GoogleLogin, googleLogout } from '@react-oauth/google';

const API_BASE = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');
const AI_PROVIDER = (import.meta.env.VITE_AI_PROVIDER || 'ollama').toLowerCase();

function App() {
  const [credential, setCredential] = useState(() => sessionStorage.getItem('google_credential'));
  const [signedInEmail, setSignedInEmail] = useState('');
  const [file, setFile] = useState(null);
  const [uploadStatus, setUploadStatus] = useState(null);
  const [uploading, setUploading] = useState(false);

  const [documents, setDocuments] = useState([]);
  const [docsLoading, setDocsLoading] = useState(false);

  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [asking, setAsking] = useState(false);

  const chatEndRef = useRef(null);

  const authFetch = useCallback((url, options = {}) => {
    return fetch(url, {
      ...options,
      headers: {
        ...(options.headers || {}),
        Authorization: `Bearer ${credential}`,
      },
    });
  }, [credential]);

  const fetchDocuments = useCallback(async () => {
    setDocsLoading(true);
    try {
      const res = await authFetch(`${API_BASE}/documents`);
      const data = await res.json();
      if (res.ok) setDocuments(data.documents || []);
    } catch (err) {
      // silent — sources panel just stays empty
    } finally {
      setDocsLoading(false);
    }
  }, [authFetch]);

  useEffect(() => {
    if (credential) fetchDocuments();
  }, [credential, fetchDocuments]);

  useEffect(() => {
    if (!credential) {
      setSignedInEmail('');
      return;
    }

    authFetch(`${API_BASE}/me`)
      .then((res) => res.ok ? res.json() : null)
      .then((data) => setSignedInEmail(data?.email || ''))
      .catch(() => setSignedInEmail(''));
  }, [credential, authFetch]);

  const handleLogout = () => {
    googleLogout();
    if (window.google?.accounts?.id?.disableAutoSelect) {
      window.google.accounts.id.disableAutoSelect();
    }
    sessionStorage.removeItem('google_credential');
    setCredential(null);
    setSignedInEmail('');
    setMessages([]);
    setDocuments([]);
    setFile(null);
    setUploadStatus(null);
  };


  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, asking]);

  const handleUpload = async () => {
    if (!file) return;
    setUploading(true);
    setUploadStatus(null);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await authFetch(`${API_BASE}/upload`, {
        method: 'POST',
        body: formData,
      });
      const data = await res.json();

      if (!res.ok) {
        setUploadStatus({ ok: false, detail: data.detail || 'Upload failed.' });
      } else {
        const timings = data.timings_seconds;
        const timingText = timings
          ? ` PDF ${timings.pdf_read}s · chunking ${timings.chunking}s · embedding ${timings.embedding}s`
          : '';
        setUploadStatus({ ok: true, detail: `Indexed into ${data.chunks_created} chunks.${timingText}` });
        setFile(null);
        fetchDocuments();
      }
    } catch (err) {
      setUploadStatus({ ok: false, detail: 'Could not reach the server.' });
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (filename) => {
    try {
      const res = await authFetch(`${API_BASE}/documents/${encodeURIComponent(filename)}`, {
        method: 'DELETE',
      });
      if (res.ok) {
        setDocuments((prev) => prev.filter((d) => d.filename !== filename));
      }
    } catch (err) {
      // no-op — list stays as is
    }
  };

  const handleAsk = async () => {
    if (!question.trim()) return;
    const q = question;
    setQuestion('');
    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    setMessages((prev) => [...prev, { role: 'assistant', text: '' }]);
    setAsking(true);

    try {
      const res = await authFetch(`${API_BASE}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q }),
      });
      if (!res.ok) {
        const data = await res.json();
        setMessages((prev) => {
          const next = [...prev];
          next[next.length - 1] = { role: 'error', text: data.detail || 'Something went wrong.' };
          return next;
        });
        return;
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      while (true) {
        const { done, value } = await reader.read();
        buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
        const events = buffer.split('\n\n');
        buffer = events.pop() || '';
        for (const event of events) {
          const line = event.split('\n').find((item) => item.startsWith('data: '));
          if (!line) continue;
          const data = JSON.parse(line.slice(6));
          if (data.error) {
            setMessages((prev) => {
              const next = [...prev];
              next[next.length - 1] = { role: 'error', text: data.error };
              return next;
            });
          } else if (data.meta) {
            setMessages((prev) => {
              const next = [...prev];
              next[next.length - 1] = {
                ...next[next.length - 1],
                sources: data.sources,
                pageCitations: data.page_citations,
                timings: data.timings_seconds,
              };
              return next;
            });
          } else if (typeof data.answer === 'string') {
            setMessages((prev) => {
              const next = [...prev];
              next[next.length - 1] = {
                ...next[next.length - 1],
                text: (next[next.length - 1].text || '') + data.answer,
              };
              return next;
            });
          }
        }
        if (done) break;
      }
    } catch (err) {
      setMessages((prev) => {
        const next = [...prev];
        next[next.length - 1] = { role: 'error', text: 'Could not reach the server.' };
        return next;
      });
    } finally {
      setAsking(false);
    }
  };

  if (!credential) {
    return (
      <div className="min-h-screen text-[var(--text)] flex items-center justify-center">
        <div className="border border-white/10 p-8 bg-[var(--ink)] text-center">
          <h1 className="font-display text-2xl font-bold mb-2">DOC/INTEL</h1>
          <p className="font-mono text-xs text-[var(--muted)] mb-5">Sign in to access your documents.</p>
          <GoogleLogin
            onSuccess={(response) => {
              if (!response.credential) return;
              sessionStorage.setItem('google_credential', response.credential);
              setCredential(response.credential);
            }}
            onError={() => undefined}
          />
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen text-[var(--text)] flex flex-col">
      {/* Header */}
      <header className="border-b border-white/10 px-6 py-4 flex items-center justify-between">
        <div className="flex items-baseline gap-3">
          <span className="font-display text-xl font-bold tracking-tight">
            DOC<span className="text-[var(--coral)]">/</span>INTEL
          </span>
          <span className="font-mono text-[11px] text-[var(--muted)] hidden sm:inline">
            {AI_PROVIDER === 'gemini' ? 'RAG engine' : 'local RAG engine'}
          </span>
        </div>
        <div className="flex items-center gap-3">
          {signedInEmail && (
            <span className="font-mono text-[11px] text-[var(--muted)] hidden sm:inline">
              {signedInEmail}
            </span>
          )}
          <button
            onClick={handleLogout}
            className="font-mono text-[11px] text-[var(--coral)] border border-[var(--coral)] px-2 py-1 hover:bg-[var(--coral)] hover:text-[var(--ink)]"
          >
            Logout
          </button>
        </div>
      </header>
      <div className="h-px w-full bg-gradient-to-r from-[var(--coral)] via-transparent to-[var(--lime)]" />
      {AI_PROVIDER === 'gemini' && (
        <p className="bg-amber-500/10 border-b border-amber-500/30 px-6 py-2 font-mono text-[11px] text-amber-200">
          Gemini provider: do not upload private or confidential documents.
        </p>
      )}

      {/* Main */}
      <div className="flex-1 grid md:grid-cols-[320px_1fr] gap-px bg-white/10">
        {/* Sources panel */}
        <div className="bg-[var(--ink)] p-5 flex flex-col gap-5">
          <div>
            <p className="font-mono text-[11px] text-[var(--muted)] uppercase tracking-wider mb-3">
              01 — Upload
            </p>
            <input
              type="file"
              accept=".pdf"
              onChange={(e) => setFile(e.target.files[0])}
              className="w-full text-xs text-[var(--muted)] file:mr-3 file:py-1.5 file:px-3 file:border file:border-[var(--coral)] file:bg-transparent file:text-[var(--coral)] file:text-xs file:font-mono hover:file:bg-[var(--coral)] hover:file:text-[var(--ink)] file:transition-colors"
            />
            <button
              onClick={handleUpload}
              disabled={!file || uploading}
              className="mt-3 w-full bg-[var(--coral)] disabled:bg-white/10 disabled:text-[var(--muted)] text-[var(--ink)] font-mono text-xs font-medium py-2 uppercase tracking-wide transition-colors"
            >
              {uploading ? 'Indexing...' : 'Upload & Index'}
            </button>
            {uploadStatus && (
              <p className={`font-mono text-[11px] mt-2 ${uploadStatus.ok ? 'text-[var(--lime)]' : 'text-[var(--coral)]'}`}>
                {uploadStatus.ok ? '✓ ' : '✕ '}{uploadStatus.detail}
              </p>
            )}
          </div>

          <div className="flex-1">
            <p className="font-mono text-[11px] text-[var(--muted)] uppercase tracking-wider mb-3">
              02 — Indexed sources ({documents.length})
            </p>
            {docsLoading ? (
              <p className="font-mono text-[11px] text-[var(--muted)]">loading...</p>
            ) : documents.length === 0 ? (
              <p className="font-mono text-[11px] text-[var(--muted)]">No documents yet.</p>
            ) : (
              <ul className="space-y-2">
                {documents.map((doc) => (
                  <li
                    key={doc.filename}
                    className="border-l-2 border-[var(--lime)] bg-white/5 px-3 py-2 flex items-start justify-between gap-2 group"
                  >
                    <div className="min-w-0">
                      <p className="font-mono text-xs truncate">{doc.filename}</p>
                      <p className="font-mono text-[10px] text-[var(--muted)]">{doc.chunks} chunks</p>
                    </div>
                    <button
                      onClick={() => handleDelete(doc.filename)}
                      className="font-mono text-[10px] text-[var(--muted)] hover:text-[var(--coral)] transition-colors opacity-0 group-hover:opacity-100"
                      title="Delete document"
                    >
                      ✕
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {/* Query panel */}
        <div className="bg-[var(--ink)] p-5 flex flex-col">
          <p className="font-mono text-[11px] text-[var(--muted)] uppercase tracking-wider mb-3">
            03 — Query
          </p>

          <div className="flex-1 min-h-[300px] overflow-y-auto space-y-3 mb-4 pr-1">
            {messages.length === 0 && (
              <p className="font-mono text-xs text-[var(--muted)]">
                &gt; upload a document, then ask something about it.
              </p>
            )}
            {messages.map((m, i) => (
              <div key={i} className={m.role === 'user' ? 'flex justify-end' : 'flex justify-start'}>
                <div
                  className={`max-w-[85%] px-3 py-2 border-l-2 text-sm leading-relaxed ${m.role === 'user'
                    ? 'border-[var(--coral)] bg-[var(--coral)]/10'
                    : m.role === 'error'
                      ? 'border-red-500 bg-red-500/10 text-red-300'
                      : 'border-[var(--lime)] bg-[var(--lime)]/5'
                    }`}
                >
                  <div className="prose-sm prose-invert max-w-none [&_strong]:text-[var(--lime)] [&_ol]:pl-4 [&_ul]:pl-4 [&_li]:my-1">
                    <ReactMarkdown>{m.text}</ReactMarkdown>
                  </div>
                  {m.sources && m.sources.length > 0 && (
                    <p className="font-mono text-[10px] text-[var(--muted)] mt-2">
                      src: {m.sources.join(', ')}
                    </p>
                  )}
                  {m.pageCitations && m.pageCitations.length > 0 && (
                    <p className="font-mono text-[10px] text-[var(--muted)]">
                      pages: {m.pageCitations.map((citation) => `${citation.filename} p.${citation.page}`).join(', ')}
                    </p>
                  )}
                  {m.timings && (
                    <p className="font-mono text-[10px] text-[var(--muted)]">
                      retrieval {m.timings.retrieval}s · generation {m.timings.generation}s
                    </p>
                  )}
                </div>
              </div>
            ))}
            {asking && (
              <div className="flex items-center gap-1 font-mono text-xs text-[var(--lime)]">
                <span>&gt; processing</span>
                <span className="animate-pulse">_</span>
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          <div className="flex gap-2 border-t border-white/10 pt-4">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleAsk()}
              placeholder="ask something about the document..."
              className="flex-1 bg-white/5 border border-white/10 font-mono text-sm text-[var(--text)] placeholder-[var(--muted)] px-3 py-2 outline-none focus:border-[var(--coral)] transition-colors"
            />
            <button
              onClick={handleAsk}
              disabled={!question.trim() || asking}
              className="bg-[var(--lime)] disabled:bg-white/10 disabled:text-[var(--muted)] text-[var(--ink)] font-mono text-xs font-medium px-5 uppercase tracking-wide transition-colors"
            >
              Ask
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;