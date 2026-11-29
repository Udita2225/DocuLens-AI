import { useState } from 'react'
import { api } from '../../api.js'
import { useApp } from '../../context.js'
import { Badge, Empty, Generator, List, PageChips } from '../ui.jsx'
import Icon from '../icons.jsx'

function Block({ title, children }) {
  if (children === null || children === undefined || children === '' || (Array.isArray(children) && children.length === 0)) return null
  return <div className="block"><h4>{title}</h4>{children}</div>
}

export function ResearchView({ doc, r }) {
  return (
    <div className="card">
      {!r.looks_like_research_paper && <div className="warn">This document may not be a research paper, so some sections below may be empty or approximate.</div>}
      <h3 style={{ marginTop: 0 }}>{r.title}</h3>
      {r.structure.length > 0 && (
        <Block title="Detected structure">
          <div className="chips">{r.structure.map((s) => (
            <span key={s.section} className="pill static">{s.section} <PageChips docId={doc.id} pages={[s.page]} /></span>))}</div>
        </Block>)}
      <Block title="Research problem"><p>{r.research_problem}</p></Block>
      <Block title="Abstract"><p>{r.abstract}</p></Block>
      <Block title="Objectives"><List items={r.objectives} /></Block>
      <Block title="Literature review"><p>{r.literature_review}</p></Block>
      <Block title="Methodology"><p>{r.methodology}</p></Block>
      <Block title="Methodology in simple words"><p>{r.methodology_simple}</p></Block>
      <Block title="Datasets"><List items={r.datasets} /></Block>
      <Block title="Results"><p>{r.results}</p></Block>
      <Block title="Limitations"><List items={r.limitations} /></Block>
      <Block title="Future scope"><List items={r.future_scope} /></Block>
      <Block title="Research gaps stated by the authors"><List items={r.research_gaps_stated} empty="The authors do not explicitly state research gaps." /></Block>
      <Block title="AI-suggested research questions (not from the paper)"><List items={r.suggested_questions} /></Block>
      {r.understanding_questions.length > 0 && (
        <Block title="Test your understanding">
          {r.understanding_questions.map((q, i) => <Reveal key={i} q={q} />)}
        </Block>)}
      <Block title={`References (${r.references.length})`}>
        {r.references.length === 0 ? <Empty>No reference section was detected.</Empty> : (
          <ol className="refs">{r.references.map((x, i) => <li key={i}>{x.text} <PageChips docId={doc.id} pages={[x.page]} /></li>)}</ol>)}
      </Block>
      {r.note && <p className="muted">{r.note}</p>}
      <p className="muted">AI-generated; verify against the paper.</p>
    </div>
  )
}

function Reveal({ q }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="qa">
      <strong>{q.question}</strong>
      {open ? <p>{q.answer}</p> : <div style={{ marginTop: 8 }}><button className="sm" onClick={() => setOpen(true)}><Icon name="eye" size={14} />Show answer</button></div>}
    </div>
  )
}

export function ResearchTab({ doc }) {
  const { language } = useApp()
  return (
    <Generator label={`Analyse as research paper in ${language}`} resetKey={`${doc.id}-${language}`} icon="flask"
      title="Research paper analysis"
      hint="Extracts the problem, methodology, results, limitations, gaps and references."
      load={(refresh) => api.research(doc.id, language, refresh)}>
      {(r) => <ResearchView doc={doc} r={r} />}
    </Generator>
  )
}

export function ActionsTab({ doc }) {
  const { language } = useApp()
  const [done, setDone] = useState({})
  return (
    <Generator label={`Extract actions in ${language}`} resetKey={`${doc.id}-${language}`} icon="list"
      title="ActionLens"
      hint="Finds deadlines, requirements and tasks, flags unclear information and drafts an action plan."
      load={(refresh) => api.actions(doc.id, language, refresh)}>
      {(a) => a.empty ? <div className="card"><Empty>No deadlines, requirements or tasks were found in this document.</Empty></div> : (
        <div className="card">
          {a.note && <p className="muted">{a.note}</p>}
          <Block title="Deadlines">{a.deadlines.length > 0 && (
            <div className="tablewrap"><table className="tbl"><thead><tr><th>Date</th><th>What</th><th>Page</th></tr></thead><tbody>
              {a.deadlines.map((d, i) => <tr key={i}><td><strong>{d.date}</strong></td><td>{d.description}</td><td>{d.page && <PageChips docId={doc.id} pages={[d.page]} />}</td></tr>)}
            </tbody></table></div>)}</Block>
          <Block title="Requirements">{a.requirements.length > 0 && (
            <ul>{a.requirements.map((r, i) => <li key={i}>{r.text} {r.page && <PageChips docId={doc.id} pages={[r.page]} />}</li>)}</ul>)}</Block>
          <Block title="Checklist">{a.checklist.length > 0 && (
            <ul className="check">{a.checklist.map((c, i) => (
              <li key={i}><label><input type="checkbox" checked={!!done[i]} onChange={() => setDone((d) => ({ ...d, [i]: !d[i] }))} />
                <span className={done[i] ? 'struck' : ''}> {c.task}</span></label> {c.page && <PageChips docId={doc.id} pages={[c.page]} />}</li>))}</ul>)}</Block>
          <Block title="Unclear or possibly missing information">{a.unclear_or_missing.length > 0 && <List items={a.unclear_or_missing} />}</Block>
          <Block title="Action plan">{a.action_plan.length > 0 && (
            <ol>{a.action_plan.map((p, i) => <li key={i}>{p.task} {p.due && <span className="muted">— due {p.due}</span>} <Badge tone={p.priority}>{p.priority}</Badge></li>)}</ol>)}</Block>
          <p className="muted">AI-generated; confirm dates and requirements in the source document.</p>
        </div>
      )}
    </Generator>
  )
}
