import { useEffect, useRef, useState } from 'react'
import { api } from '../api.js'
import { useApp } from '../context.js'
import Icon from './icons.jsx'

export function BrandMark({ size = 32 }) {
  return <span className="brand-mark" style={{ width: size, height: size }}><Icon name="search" size={size * 0.56} strokeWidth={2.2} /></span>
}

export function Spinner() { return <span className="spinner" role="status" aria-label="Loading" /> }

export function ErrorBox({ error, onRetry, onClose }) {
  if (!error) return null
  return (
    <div className="error" role="alert">
      <Icon name="alert" size={17} />
      <span>{error.message}</span>
      <span className="row">
        {error.retryable && onRetry && <button onClick={onRetry}><Icon name="refresh" size={14} />Retry</button>}
        {onClose && <button onClick={onClose} aria-label="Dismiss">×</button>}
      </span>
    </div>
  )
}

/** Run an async action with loading + error state. */
export function useRun() {
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const last = useRef(null)
  const run = async (fn) => {
    last.current = fn
    setLoading(true); setError(null)
    try { return await fn() } catch (e) { setError(e); return undefined } finally { setLoading(false) }
  }
  return { loading, error, run, retry: () => last.current && run(last.current), clear: () => setError(null) }
}

export function Skeleton({ lines = 4 }) {
  return (
    <div aria-hidden="true">
      {Array.from({ length: lines }, (_, i) => <div key={i} className="skel" style={{ width: `${i === lines - 1 ? 55 : 100 - (i % 3) * 8}%` }} />)}
    </div>
  )
}

/** Centered empty state with an icon and an optional call to action. */
export function EmptyState({ icon = 'file', title, children, action }) {
  return (
    <div className="emptystate">
      <div className="eicon"><Icon name={icon} size={24} /></div>
      <h2>{title}</h2>
      {children && <p>{children}</p>}
      {action}
    </div>
  )
}

export function PageHeader({ title, subtitle, children }) {
  return (
    <div className="pagehead">
      <div><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>
      {children && <div className="row">{children}</div>}
    </div>
  )
}

/** Segmented control. options: [[id, label]] */
export function Segmented({ value, onChange, options, label }) {
  return (
    <div className="seg" role="tablist" aria-label={label}>
      {options.map(([id, text]) => (
        <button key={id} role="tab" aria-selected={value === id} className={value === id ? 'on' : ''} onClick={() => onChange(id)}>{text}</button>))}
    </div>
  )
}

/**
 * Button-triggered AI result. AI only runs when the user asks (SRS NFR-03). Resets when `resetKey` changes.
 * load(refresh) -> Promise<data>; children(data) renders the result.
 */
export function Generator({ label, busyLabel = 'Working…', load, resetKey, children, auto = false, hint, title, icon = 'sparkles' }) {
  const [data, setData] = useState(null)
  const { loading, error, run, retry } = useRun()
  const go = (refresh = false) => run(async () => setData(await load(refresh)))
  useEffect(() => { setData(null); if (auto) go() /* eslint-disable-next-line */ }, [resetKey])
  return (
    <div>
      {!data && (
        <div className="genstart">
          <div className="eicon"><Icon name={icon} size={22} /></div>
          {title && <h3>{title}</h3>}
          {hint && <p>{hint}</p>}
          <button className="primary" disabled={loading} onClick={() => go()}>
            {loading ? <><span className="spinner" />{busyLabel}</> : <><Icon name="sparkles" size={15} />{label}</>}
          </button>
          {loading && <p className="muted" style={{ marginTop: 12 }}>Long documents can take a minute.</p>}
        </div>
      )}
      <ErrorBox error={error} onRetry={retry} />
      {loading && !data && <div className="genload"><Skeleton lines={5} /></div>}
      {data && (
        <div>
          <div className="genbar">
            {data.cached && <span className="badge neutral"><Icon name="check" size={12} />Saved result</span>}
            <button className="sm" onClick={() => go(true)} disabled={loading}>
              {loading ? <><span className="spinner" />Regenerating…</> : <><Icon name="refresh" size={14} />Regenerate</>}
            </button>
          </div>
          {children(data)}
        </div>
      )}
    </div>
  )
}

/** Clickable "p. 3" citation chips that open the source page. */
export function PageChips({ docId, pages, snippets }) {
  const { openPage } = useApp()
  if (!pages || pages.length === 0) return null
  return (
    <span className="chips">
      {pages.map((p) => (
        <button key={p} className="pill" title={snippets?.[p] || `Open page ${p}`} onClick={() => openPage(docId, p)}>p. {p}</button>
      ))}
    </span>
  )
}

/** Modal dialog: Esc closes, focus moves inside, page scroll locked. */
export function Dialog({ title, onClose, children, footer, narrow, label }) {
  const box = useRef(null)
  useEffect(() => {
    const prev = document.activeElement
    box.current?.focus()
    const onKey = (e) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    const overflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { window.removeEventListener('keydown', onKey); document.body.style.overflow = overflow; prev?.focus?.() }
  }, [onClose])
  return (
    <div className="modal" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modalbox ${narrow ? 'narrow' : ''}`} role="dialog" aria-modal="true" aria-label={label || title} tabIndex={-1} ref={box}>
        <div className="modalhead">
          <h3>{title}</h3>
          <button className="ghost iconbtn" onClick={onClose} aria-label="Close"><Icon name="x" size={18} /></button>
        </div>
        <div className="modalbody">{children}</div>
        {footer && <div className="modalfoot">{footer}</div>}
      </div>
    </div>
  )
}

export function ConfirmDialog({ title, children, confirmLabel = 'Confirm', danger, busy, onConfirm, onCancel }) {
  return (
    <Dialog title={title} onClose={onCancel} narrow
      footer={<><button onClick={onCancel} disabled={busy}>Cancel</button>
        <button className={danger ? 'danger' : 'primary'} onClick={onConfirm} disabled={busy}>{busy && <span className="spinner" />}{confirmLabel}</button></>}>
      {children}
    </Dialog>
  )
}

export function PageViewer({ docId, page, onClose, onPage }) {
  const [text, setText] = useState(null)
  useEffect(() => { setText(null); api.page(docId, page).then((r) => setText(r.text)).catch((e) => setText(e.message)) }, [docId, page])
  return (
    <Dialog title={`Page ${page}`} onClose={onClose} label={`Page ${page}`}
      footer={onPage && <>
        <button onClick={() => onPage(page - 1)} disabled={page <= 1}><Icon name="chevLeft" size={16} />Previous</button>
        <button onClick={() => onPage(page + 1)}>Next<Icon name="chevRight" size={16} /></button></>}>
      {text === null ? <Skeleton lines={8} /> : <pre>{text}</pre>}
    </Dialog>
  )
}

/** PDF picker + drag-and-drop target. Validation stays on the server. */
export function Dropzone({ onFile, uploading, big }) {
  const [drag, setDrag] = useState(false)
  const pick = (f) => f && onFile(f)
  return (
    <label className={`upload ${big ? 'big' : ''} ${uploading ? 'busy' : ''} ${drag ? 'drag' : ''}`}
      onDragOver={(e) => { e.preventDefault(); if (!uploading) setDrag(true) }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); if (!uploading) pick(e.dataTransfer.files?.[0]) }}>
      <input type="file" accept="application/pdf,.pdf" disabled={uploading}
        onChange={(e) => { pick(e.target.files[0]); e.target.value = '' }} />
      {big ? (
        <>
          <span className="ubig">{uploading ? <span className="spinner" /> : <Icon name="upload" size={22} />}</span>
          <strong>{uploading ? 'Uploading and reading your PDF…' : drag ? 'Drop the PDF to upload' : 'Upload a PDF'}</strong>
          <span className="hint">{uploading ? 'Extracting text from every page' : 'Drag a file here or click to browse'}</span>
        </>
      ) : (
        <>{uploading ? <span className="spinner" /> : <Icon name="upload" size={17} />}{uploading ? 'Uploading…' : drag ? 'Drop to upload' : 'Upload a PDF'}</>
      )}
    </label>
  )
}

export function Empty({ children }) { return <p className="muted">{children}</p> }

export function Badge({ children, tone }) { return <span className={`badge ${tone || ''}`}>{children}</span> }

export function List({ items, empty }) {
  if (!items || items.length === 0) return empty ? <Empty>{empty}</Empty> : null
  return <ul>{items.map((x, i) => <li key={i}>{x}</li>)}</ul>
}

/** Explanation card for a term, with save-to-vocabulary (FR-23..FR-28). */
export function ExplainCard({ docId, term, onClose }) {
  const { language } = useApp()
  const [data, setData] = useState(null)
  const [saved, setSaved] = useState(false)
  const { loading, error, run, retry } = useRun()
  useEffect(() => { setData(null); setSaved(false); run(async () => setData(await api.explain(docId, term, language))) /* eslint-disable-next-line */ }, [docId, term, language])
  const save = () => run(async () => {
    await api.saveVocab({ term: data.term, meaning: data.contextual_meaning || data.meaning, document_id: docId,
      data: { expansion: data.expansion, translation: data.translation, synonyms: data.synonyms, pages: data.pages } })
    setSaved(true)
  })
  const Line = ({ label, children }) => <p><strong>{label}</strong> {children}</p>
  return (
    <div className="card explain">
      <div className="row"><h3 style={{ margin: 0 }}>{term}</h3><span className="spacer" />
        {onClose && <button className="ghost iconbtn" onClick={onClose} aria-label="Close explanation"><Icon name="x" size={17} /></button>}</div>
      {loading && !data && <Skeleton lines={3} />}
      <ErrorBox error={error} onRetry={retry} />
      {data && (
        <div>
          {!data.in_document && <p className="muted">This term was not found in the document, so only a general meaning is shown.</p>}
          <Line label="Meaning:">{data.meaning}</Line>
          {data.contextual_meaning && <Line label="In this document:">{data.contextual_meaning}</Line>}
          {data.expansion && <Line label="Full form:">{data.expansion}</Line>}
          {data.translation && <Line label={`In ${language}:`}>{data.translation}</Line>}
          {data.synonyms.length > 0 && <Line label="Synonyms:">{data.synonyms.join(', ')}</Line>}
          {data.antonyms.length > 0 && <Line label="Antonyms:">{data.antonyms.join(', ')}</Line>}
          {data.related_terms.length > 0 && <Line label="Related:">{data.related_terms.join(', ')}</Line>}
          {data.examples.length > 0 && <><strong>Examples:</strong><List items={data.examples} /></>}
          {data.pages.length > 0 && <p><strong>Pages:</strong> <PageChips docId={docId} pages={data.pages} /></p>}
          <button className="primary" onClick={save} disabled={saved || loading}>
            {saved ? <><Icon name="check" size={15} />Saved to vocabulary</> : <><Icon name="bookmark" size={15} />Save to vocabulary</>}</button>
        </div>
      )}
    </div>
  )
}
