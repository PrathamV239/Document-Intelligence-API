import { useState } from 'react';

const API_BASE = 'http://127.0.0.1:8000';

function App() {
  const [file, setFile] = useState(null);
  const [uploadStatus, setUploadStatus] = useState(null);
  const [uploading, setUploading] = useState(false);

  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [asking, setAsking] = useState(false);

  const handleUpload = async () => {
    if (!file) return;
    setUploading(true);
    setUploadStatus(null);

    const formData = new FormData();
    formData.append('file', file);

    try {
      const res = await fetch(`${API_BASE}/upload`, {
        method: 'POST',
        body: formData,
      });
      const data = await res.json();

      if (!res.ok) {
        setUploadStatus({ ok: false, detail: data.detail || 'Upload failed.' });
      } else {
        setUploadStatus({ ok: true, detail: `Indexed "${data.filename}" into ${data.chunks_created} chunks.` });
      }
    } catch (err) {
      setUploadStatus({ ok: false, detail: 'Could not reach the server.' });
    } finally {
      setUploading(false);
    }
  };

  const handleAsk = async () => {
    if (!question.trim()) return;
    const q = question;
    setQuestion('');
    setMessages((prev) => [...prev, { role: 'user', text: q }]);
    setAsking(true);

    try {
      const res = await fetch(`${API_BASE}/ask`, {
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

  return (
    <div className="min-h-screen bg-slate-900 text-slate-100 flex flex-col items-center p-6">
      <h1 className="text-2xl font-semibold mb-6">Document Intelligence</h1>

      {/* Upload section */}
      <div className="w-full max-w-xl bg-slate-800 rounded-lg p-4 mb-6">
        <h2 className="text-sm font-medium text-slate-300 mb-3">Upload a document</h2>
        <div className="flex gap-3 items-center">
          <input
            type="file"
            accept=".pdf"
            onChange={(e) => setFile(e.target.files[0])}
            className="text-sm text-slate-300 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:bg-slate-700 file:text-slate-100 file:text-sm hover:file:bg-slate-600"
          />
          <button
            onClick={handleUpload}
            disabled={!file || uploading}
            className="bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-700 disabled:text-slate-500 text-white text-sm px-4 py-1.5 rounded"
          >
            {uploading ? 'Uploading...' : 'Upload'}
          </button>
        </div>
        {uploadStatus && (
          <p className={`text-sm mt-3 ${uploadStatus.ok ? 'text-green-400' : 'text-red-400'}`}>
            {uploadStatus.detail}
          </p>
        )}
      </div>

      {/* Chat section */}
      <div className="w-full max-w-xl bg-slate-800 rounded-lg p-4 flex flex-col">
        <h2 className="text-sm font-medium text-slate-300 mb-3">Ask a question</h2>

        <div className="flex-1 min-h-[200px] max-h-[400px] overflow-y-auto space-y-3 mb-4">
          {messages.length === 0 && (
            <p className="text-sm text-slate-500">Upload a document, then ask something about it.</p>
          )}
          {messages.map((m, i) => (
            <div key={i} className={m.role === 'user' ? 'text-right' : 'text-left'}>
              <div
                className={`inline-block px-3 py-2 rounded-lg text-sm max-w-[85%] ${m.role === 'user'
                    ? 'bg-indigo-600 text-white'
                    : m.role === 'error'
                      ? 'bg-red-900 text-red-200'
                      : 'bg-slate-700 text-slate-100'
                  }`}
              >
                <p>{m.text}</p>
                {m.sources && m.sources.length > 0 && (
                  <p className="text-xs text-slate-400 mt-1">Source: {m.sources.join(', ')}</p>
                )}
              </div>
            </div>
          ))}
          {asking && <p className="text-sm text-slate-500">Thinking...</p>}
        </div>

        <div className="flex gap-2">
          <input
            type="text"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleAsk()}
            placeholder="Ask something about the document..."
            className="flex-1 bg-slate-700 text-sm text-slate-100 placeholder-slate-500 rounded px-3 py-2 outline-none focus:ring-2 focus:ring-indigo-500"
          />
          <button
            onClick={handleAsk}
            disabled={!question.trim() || asking}
            className="bg-indigo-600 hover:bg-indigo-500 disabled:bg-slate-700 disabled:text-slate-500 text-white text-sm px-4 py-2 rounded"
          >
            Ask
          </button>
        </div>
      </div>
    </div>
  );
}

export default App;