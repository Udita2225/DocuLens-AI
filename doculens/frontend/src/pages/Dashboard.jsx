import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { Dropzone, Empty, ErrorBox, PageHeader, Skeleton, useRun } from '../components/ui.jsx'
import Icon from '../components/icons.jsx'

const STATS = [
  ['documents', 'Documents', 'file'], ['pages', 'Pages', 'files'], ['saved_terms', 'Saved terms', 'vocab'],
  ['bookmarks', 'Bookmarks', 'bookmark'], ['comparisons', 'Comparisons', 'list'],
]

export default function Dashboard({ onOpenDoc, onUpload, uploading, refreshKey }) {
  const [data, setData] = useState(null)
  const { error, run, retry } = useRun()
  useEffect(() => { run(async () => setData(await api.dashboard())) /* eslint-disable-next-line */ }, [refreshKey])
  return (
    <div>
      <PageHeader title="Dashboard" subtitle="Upload a PDF, then summarise it, ask questions or compare it with another." />
      <ErrorBox error={error} onRetry={retry} />
      <Dropzone big onFile={onUpload} uploading={uploading} />
      {!data && !error && <div style={{ marginTop: 18 }}><Skeleton lines={3} /></div>}
      {data && (
        <>
          <div className="stats">{STATS.map(([k, label, icon]) => (
            <div key={k} className="stat"><span className="sicon"><Icon name={icon} size={19} /></span>
              <div><div className="statnum">{data.stats[k]}</div><div className="muted">{label}</div></div></div>))}</div>
          <div className="two">
            <div className="card">
              <div className="cardhead"><Icon name="file" size={17} /><h3>Recent documents</h3></div>
              {data.recent_documents.length === 0 ? <Empty>No documents yet. Upload a PDF above to begin.</Empty> : data.recent_documents.map((d) => (
                <button key={d.id} className="listrow" onClick={() => onOpenDoc(d.id)}>
                  <span className="fileicon"><Icon name="file" size={16} /></span>
                  <span className="grow"><strong>{d.filename}</strong><span className="muted">{d.page_count} page{d.page_count === 1 ? '' : 's'}</span></span>
                  <Icon name="chevRight" size={16} className="chev" /></button>))}
            </div>
            <div className="card">
              <div className="cardhead"><Icon name="message" size={17} /><h3>Recent questions</h3></div>
              {data.recent_questions.length === 0 ? <Empty>Questions you ask about a document will appear here.</Empty> : data.recent_questions.map((q, i) => (
                <button key={i} className="listrow" onClick={() => onOpenDoc(q.document_id)}>
                  <span className="grow"><strong>{q.content}</strong><span className="muted">{q.filename}</span></span>
                  <Icon name="chevRight" size={16} className="chev" /></button>))}
            </div>
          </div>
        </>
      )}
    </div>
  )
}
