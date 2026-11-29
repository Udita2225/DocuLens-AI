import { useState } from 'react'
import { api } from '../../api.js'
import { useApp } from '../../context.js'
import { ErrorBox, useRun } from '../ui.jsx'
import Icon from '../icons.jsx'

export default function ToolsTab({ doc }) {
  const { language } = useApp()
  const [start, setStart] = useState(1)
  const [end, setEnd] = useState(Math.min(2, doc.page_count))
  const [result, setResult] = useState(null)
  const dl = useRun()
  const tr = useRun()

  const translate = () => tr.run(async () => setResult(await api.translate(doc.id, language, Number(start), Number(end))))

  return (
    <div>
      <div className="card">
        <div className="cardhead"><Icon name="download" size={17} /><h3>Downloads</h3></div>
        <div className="row">
          <button disabled={dl.loading} onClick={() => dl.run(() => api.downloadSummary(doc.id, language))}><Icon name="file" size={15} />Summary (.md)</button>
          <button disabled={dl.loading} onClick={() => dl.run(() => api.downloadReport(doc.id, language))}><Icon name="list" size={15} />Full analysis report (.md)</button>
          <button disabled={dl.loading} onClick={() => dl.run(() => api.downloadTables(doc.id))}><Icon name="table" size={15} />Tables to Excel (.xlsx)</button>
          {dl.loading && <span className="spinner" />}
        </div>
        <p className="muted">Summary and report include whatever you have already generated for {language}. Table extraction works best on text-based PDFs with ruled tables.</p>
        <ErrorBox error={dl.error} onClose={dl.clear} />
      </div>

      <div className="card">
        <div className="cardhead"><Icon name="globe" size={17} /><h3>Translate pages</h3></div>
        <div className="row">
          <label className="row">From page <input type="number" min={1} max={doc.page_count} value={start} onChange={(e) => setStart(e.target.value)} /></label>
          <label className="row">to <input type="number" min={1} max={doc.page_count} value={end} onChange={(e) => setEnd(e.target.value)} /></label>
          <button className="primary" onClick={translate} disabled={tr.loading}>
            {tr.loading ? <><span className="spinner" />Translating…</> : <><Icon name="globe" size={15} />Translate to {language}</>}</button>
        </div>
        <p className="muted">Up to 5 pages at a time.</p>
        <ErrorBox error={tr.error} onRetry={tr.retry} />
        {result && result.pages.map((p) => (
          <div key={p.page}><h4>Page {p.page} → {result.language}</h4><pre className="pagetext sm">{p.translation || '(no text on this page)'}</pre></div>))}
      </div>
    </div>
  )
}
