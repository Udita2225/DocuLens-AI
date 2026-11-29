import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { useApp } from '../context.js'
import { Badge, Empty, EmptyState, ErrorBox, List, PageChips, PageHeader, Segmented, useRun } from '../components/ui.jsx'
import Icon from '../components/icons.jsx'
import { Chat } from '../components/tabs/SummaryAsk.jsx'

function DiffItem({ docId, item, kind }) {
  return <li className={`diff ${kind}`}>{item.requirement && <Badge tone="high">requirement</Badge>} {item.text} <PageChips docId={docId} pages={[item.page]} /></li>
}

function Comparison({ res }) {
  const [tab, setTab] = useState('changed')
  const baseId = res.base.id
  return (
    <div>
      <div className="card">
        <h3 style={{ marginTop: 0 }}>Base document: {res.base.filename}</h3>
        {res.ai && (<>
          <p>{res.ai.overall}</p>
          <List items={res.ai.key_differences} />
          {res.ai.conclusion_comparison && <p><strong>Conclusions:</strong> {res.ai.conclusion_comparison}</p>}
        </>)}
        {res.ai_error && <div className="warn">AI commentary unavailable: {res.ai_error} The exact differences below are still shown.</div>}
        {res.failures.map((f) => <div key={f.id} className="warn">{f.filename}: {f.reason}</div>)}
      </div>
      {res.comparisons.map((c) => {
        const cnt = c.counts
        const tabs = [['changed', `Changed (${cnt.changed})`], ['added', `Added (${cnt.added})`], ['removed', `Removed (${cnt.removed})`],
          ['numeric', `Numbers (${c.numeric_changes.length})`], ['req', `Requirements (${c.requirement_changes.length})`],
          ['sections', `Sections (${c.sections_added.length + c.sections_removed.length})`]]
        const otherId = c.document.id
        return (
          <div className="card" key={otherId}>
            <h3 style={{ marginTop: 0 }}>vs {c.document.filename} <span className="muted">· {Math.round(c.similarity * 100)}% similar</span></h3>
            <div className="tabs small">{tabs.map(([id, label]) => <button key={id} className={tab === id ? 'on' : ''} onClick={() => setTab(id)}>{label}</button>)}</div>
            {tab === 'changed' && (c.changed.length === 0 ? <Empty>No changed sentences.</Empty> : c.changed.map((x, i) => (
              <div key={i} className="chg">
                <div className="diff removed">− {x.before.text} <PageChips docId={baseId} pages={[x.before.page]} /></div>
                <div className="diff added">+ {x.after.text} <PageChips docId={otherId} pages={[x.after.page]} /></div></div>)))}
            {tab === 'added' && (c.added.length === 0 ? <Empty>Nothing added.</Empty> : <ul>{c.added.map((x, i) => <DiffItem key={i} docId={otherId} item={x} kind="added" />)}</ul>)}
            {tab === 'removed' && (c.removed.length === 0 ? <Empty>Nothing removed.</Empty> : <ul>{c.removed.map((x, i) => <DiffItem key={i} docId={baseId} item={x} kind="removed" />)}</ul>)}
            {tab === 'numeric' && (c.numeric_changes.length === 0 ? <Empty>No numeric, date or amount changes.</Empty> : (
              <div className="tablewrap"><table className="tbl"><thead><tr><th>Before</th><th>After</th><th>Sentence</th></tr></thead><tbody>
                {c.numeric_changes.map((x, i) => <tr key={i}><td>{x.numeric.before.join(', ') || '—'}</td><td>{x.numeric.after.join(', ') || '—'}</td><td>{x.after.text}</td></tr>)}</tbody></table></div>))}
            {tab === 'req' && (c.requirement_changes.length === 0 ? <Empty>No requirement-style changes detected.</Empty> : <ul>
              {c.requirement_changes.map((x, i) => <li key={i}><Badge>{x.type}</Badge> {x.text}{x.before_text && <div className="muted">was: {x.before_text}</div>}</li>)}</ul>)}
            {tab === 'sections' && <div>
              <strong>Added sections</strong><List items={c.sections_added.map((s) => `${s.title} (p. ${s.page})`)} empty="None." />
              <strong>Removed sections</strong><List items={c.sections_removed.map((s) => `${s.title} (p. ${s.page})`)} empty="None." /></div>}
          </div>
        )
      })}
    </div>
  )
}

function ResearchCompare({ res }) {
  const c = res.comparison
  const rows = (items) => items.length === 0 ? <Empty>Nothing to show.</Empty> : (
    <div className="tablewrap"><table className="tbl"><tbody>{items.map((r, i) => <tr key={i}><th>{r.paper}</th><td>{r.summary}</td></tr>)}</tbody></table></div>)
  return (
    <div className="card">
      <p>{c.overall}</p>
      <h4>Methodologies</h4>{rows(c.methodologies)}
      <h4>Datasets</h4>{rows(c.datasets)}
      <h4>Findings</h4>{rows(c.findings)}
      <h4>Similarities</h4><List items={c.similarities} empty="None noted." />
      <h4>Differences</h4><List items={c.differences} empty="None noted." />
      <h4>References shared between papers</h4>
      {res.matching_references.length === 0 ? <Empty>No shared references were found.</Empty> : (
        <ul>{res.matching_references.map((m, i) => (
          <li key={i}>{m.reference}<div className="muted">{m.papers.map((p) => `${p.filename} (p. ${p.page})`).join(' · ')}</div></li>))}</ul>)}
    </div>
  )
}

export default function MultiDoc({ docs }) {
  const { language } = useApp()
  const [mode, setMode] = useState('compare')
  const [picked, setPicked] = useState([])
  const [result, setResult] = useState(null)
  const [history, setHistory] = useState([])
  const { loading, error, run, retry } = useRun()

  const loadHistory = () => api.comparisons().then((r) => setHistory(r.comparisons)).catch(() => {})
  useEffect(() => { loadHistory() }, [])
  useEffect(() => { setResult(null) }, [mode])
  useEffect(() => { setPicked((p) => p.filter((id) => docs.some((d) => d.id === id))) }, [docs])

  const toggle = (id) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length >= 5 ? p : [...p, id]))
  const need = mode === 'ask' ? 1 : 2
  const ready = picked.length >= need
  const go = () => run(async () => {
    if (mode === 'compare') { setResult(await api.compare(picked, language)); loadHistory() }
    else setResult(await api.researchCompare(picked, language))
  })
  const names = (ids) => ids.map((id) => docs.find((d) => d.id === id)?.filename || `#${id}`).join(' vs ')

  return (
    <div className="main">
      <PageHeader title="Compare documents" subtitle="Find what changed, compare research papers, or ask one question across several documents.">
        <Segmented label="Mode" value={mode} onChange={setMode} options={[['compare', 'Compare documents'], ['research', 'Compare papers'], ['ask', 'Ask across documents']]} />
      </PageHeader>
      <div className="panel">
        <div className="row"><strong>Select documents</strong><span className="muted">{mode === 'ask' ? '1' : '2'}–5 documents{mode !== 'ask' && '; the first one you select is the base'}</span></div>
        {docs.length === 0 && <EmptyState icon="files" title="No documents yet">Upload PDFs from the Dashboard, then come back to compare them.</EmptyState>}
        <div className="picklist">{docs.map((d) => (
          <label key={d.id} className={`pick ${picked.includes(d.id) ? 'on' : ''}`}><input type="checkbox" checked={picked.includes(d.id)} onChange={() => toggle(d.id)} />
            <span className="pname" title={d.filename}>{d.filename}</span>
            {picked.includes(d.id) && <span className="badge">{picked.indexOf(d.id) + 1}</span>}</label>))}</div>
        {mode !== 'ask' && docs.length > 0 && (
          <div className="row"><button className="primary" disabled={!ready || loading} onClick={go}>
            {loading ? <><span className="spinner" />Comparing…</> : <><Icon name="files" size={15} />{mode === 'compare' ? 'Compare' : 'Compare papers'}</>}</button>
            {!ready && <span className="muted">Select at least 2 documents.</span>}</div>)}
        <ErrorBox error={error} onRetry={retry} />
      </div>

      {mode === 'compare' && (
        <>
          {result && <Comparison res={result} />}
          {history.length > 0 && !result && (
            <div className="card"><div className="cardhead"><Icon name="clock" size={17} /><h3>Previous comparisons</h3></div>
              {history.map((h) => <button key={h.id} className="listrow" onClick={() => run(async () => setResult(await api.comparison(h.id)))}>
                <span className="grow"><strong>{names(h.document_ids)}</strong><span className="muted">{h.created_at}</span></span><Icon name="chevRight" size={16} className="chev" /></button>)}</div>)}
        </>
      )}
      {mode === 'research' && result && <ResearchCompare res={result} />}
      {mode === 'ask' && ready && (
        <div className="panel" style={{ marginTop: 14 }}>
          <Chat key={picked.join('-')} asker={(q, lang) => api.askMulti(picked, q, lang)} multi={{}}
            suggestions={['What do these documents have in common?', 'Where do they differ?']}
            placeholder={`Ask across ${picked.length} document${picked.length > 1 ? 's' : ''}…`} />
        </div>)}
      {mode === 'ask' && !ready && docs.length > 0 && <Empty>Select one or more documents above, then ask a question.</Empty>}
    </div>
  )
}
