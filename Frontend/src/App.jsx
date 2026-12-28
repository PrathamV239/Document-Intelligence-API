import ReactMarkdown from 'react-markdown';
import { useState, useEffect, useCallback, useRef } from 'react';
import { GoogleLogin } from '@react-oauth/google';

const API_BASE = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

function App() {
  const [credential, setCredential] = useState(() => sessionStorage.getItem('google_credential'));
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
        setUploadStatus({ ok: true, detail: `Indexed into ${data.chunks_created} chunks.` });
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
    setAsking(true);

    try {
      const res = await authFetch(`${API_BASE}/ask`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q }),
      });
      const data = await res.json();

      if (!res.ok) {
        setMessages((prev) => [...prev, { role: 'error', text: data.detail || 'Something went wrong.' }]);
      } else {
        setMessages((prev) => [
          ...prev,
          { role: 'assistant', text: data.answer, sources: data.sources },
        ]);
      }
    } catch (err) {
      setMessages((prev) => [...prev, { role: 'error', text: 'Could not reach the server.' }]);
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
            local RAG engine
          </span>
        </div>
        <span className="font-mono text-[11px] text-[var(--muted)] border border-white/10 px-2 py-1">
          built by <span className="text-[var(--lime)]">Pratham Vidhani</span>
        </span>
      </header>
      <div className="h-px w-full bg-gradient-to-r from-[var(--coral)] via-transparent to-[var(--lime)]" />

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