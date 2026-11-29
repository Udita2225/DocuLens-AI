import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { api } from '../../api.js'
import { useApp } from '../../context.js'
import { Badge, ErrorBox, Generator, PageChips, useRun } from '../ui.jsx'
import Icon from '../icons.jsx'

export function SummaryTab({ doc }) {
  const { language } = useApp()
  const { error, run, loading } = useRun()
  return (
    <div>
      <Generator label={`Generate summary in ${language}`} resetKey={`${doc.id}-${language}`} icon="sparkles"
        title="Summarise this document" hint="Get an overview, the key points and, for longer files, a summary of each page range."
        load={(refresh) => api.summary(doc.id, language, refresh)}>
        {(d) => (
          <div className="card">
            <div className="row">
              <Badge>{d.category}</Badge><span className="spacer" />
              <button className="sm" disabled={loading} onClick={() => run(() => api.downloadSummary(doc.id, language))}><Icon name="download" size={14} />Download .md</button>
            </div>
            <ErrorBox error={error} />
            <h3>Summary</h3>
            <ReactMarkdown>{d.summary}</ReactMarkdown>
            {d.key_points?.length > 0 && <><h3>Key points</h3><ul>{d.key_points.map((p, i) => <li key={i}>{p}</li>)}</ul></>}
            {d.sections?.length > 0 && (
              <><h3>Section-wise summaries</h3>
                {d.sections.map((s) => <p key={s.pages}><strong>Pages {s.pages}:</strong> {s.summary}</p>)}</>
            )}
            {d.note && <p className="muted">{d.note}</p>}
            <p className="muted">AI-generated; verify important details against the source document.</p>
          </div>
        )}
      </Generator>
    </div>
  )
}

export function Chat({ messagesLoader, asker, placeholder, multi, suggestions = [] }) {
  const { language, openPage } = useApp()
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const endRef = useRef(null)

  useEffect(() => { messagesLoader?.().then((r) => setMessages(r.messages)).catch(() => {}) /* eslint-disable-next-line */ }, [])
  useEffect(() => { endRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' }) }, [messages, busy])

  const send = async (q) => {
    setBusy(true); setError(null)
    setMessages((m) => [...m, { role: 'user', content: q }])
    try {
      const r = await asker(q, language)
      setMessages((m) => [...m, { role: 'assistant', content: r.answer, sources: r.sources }])
    } catch (e) { e.q = q; setError(e) } finally { setBusy(false) }
  }
  const submit = (e) => {
    e.preventDefault()
    const q = question.trim()
    if (q.length < 2 || busy) return
    setQuestion(''); send(q)
  }
  const empty = messages.length === 0 && !busy
  return (
    <div className="chat">
      <div className="messages" aria-live="polite">
        {empty && (
          <div className="chat-empty">
            <div className="eicon"><Icon name="message" size={22} /></div>
            <h3>{multi?.docId ? 'Ask anything about this document' : 'Ask across the selected documents'}</h3>
            <p className="muted">Answers come only from the document text and cite their pages. If the document doesn’t say, you’ll be told.</p>
            {suggestions.length > 0 && <div className="suggest">{suggestions.map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}</div>}
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            <ReactMarkdown>{m.content}</ReactMarkdown>
            {m.sources?.length > 0 && (
              <div className="sources"><span>Sources</span>{m.sources.map((s) => (
                <button key={`${s.document_id}-${s.page}`} className="pill" title={s.snippet}
                  onClick={() => openPage(s.document_id ?? multi?.docId, s.page)}>
                  {s.filename ? `${s.filename} · ` : ''}p. {s.page}</button>
              ))}</div>
            )}
          </div>
        ))}
        {busy && <div className="msg assistant" aria-label="Thinking"><span className="typing"><i /><i /><i /></span></div>}
        <ErrorBox error={error} onRetry={() => send(error.q)} />
        <div ref={endRef} />
      </div>
      <form className="askbar" onSubmit={submit}>
        <input value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={1000}
          placeholder={placeholder || `Ask a question (answer in ${language})…`} aria-label="Question" />
        <button className="primary" disabled={busy || question.trim().length < 2}><Icon name="send" size={15} />Ask</button>
      </form>
    </div>
  )
}

export function AskTab({ doc }) {
  return <Chat key={doc.id} messagesLoader={() => api.messages(doc.id)} asker={(q, lang) => api.ask(doc.id, q, lang)} multi={{ docId: doc.id }}
    suggestions={['What is this document about?', 'What are the main conclusions?', 'Are there any deadlines or requirements?']} />
}

export { PageChips }
