import { useState } from 'react'
import Workspace from '../components/Workspace.jsx'
import { Dropzone, EmptyState } from '../components/ui.jsx'
import Icon from '../components/icons.jsx'

export default function Documents({ docs, selected, onSelect, onUpload, onDelete, uploading }) {
  const [q, setQ] = useState('')
  const current = docs.find((d) => d.id === selected)
  const shown = docs.filter((d) => d.filename.toLowerCase().includes(q.trim().toLowerCase()))
  return (
    <div className={`docs-layout ${current ? 'has-doc' : ''}`}>
      <aside className="panel doclist-panel" aria-label="Your documents">
        <Dropzone onFile={onUpload} uploading={uploading} />
        {uploading && <div className="progress" style={{ marginTop: -6, marginBottom: 12 }} />}
        {docs.length > 0 && (
          <div className="searchbox"><Icon name="search" size={16} />
            <input type="search" placeholder="Search documents" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search documents" /></div>)}
        {docs.length === 0 && <p className="muted">No documents yet. Upload a PDF to get started.</p>}
        {docs.length > 0 && shown.length === 0 && <p className="muted">No document matches “{q}”.</p>}
        <ul className="doclist">
          {shown.map((d) => (
            <li key={d.id} className={d.id === selected ? 'active' : ''}>
              <button className="docbtn" onClick={() => onSelect(d.id)} aria-current={d.id === selected ? 'true' : undefined}>
                <span className="fileicon"><Icon name="file" size={17} /></span>
                <span className="doctext">
                  <span className="docname" title={d.filename}>{d.filename}</span>
                  <span className="muted small">{d.page_count} page{d.page_count === 1 ? '' : 's'}{d.used_ocr ? ' · OCR' : ''}</span>
                </span>
              </button>
              <button className="del" title="Delete document" aria-label={`Delete ${d.filename}`} onClick={() => onDelete(d)}><Icon name="trash" size={16} /></button>
            </li>
          ))}
        </ul>
      </aside>
      <section className="panel workspace">
        {current ? (
          <>
            <button className="ghost sm only-mobile" style={{ marginBottom: 8 }} onClick={() => onSelect(null)}><Icon name="arrowLeft" size={15} />All documents</button>
            <Workspace key={current.id} doc={current} />
          </>
        ) : (
          <EmptyState icon="file" title="Select or upload a PDF">Summarise it, ask questions with page references, read with a guide and more.</EmptyState>
        )}
      </section>
    </div>
  )
}
