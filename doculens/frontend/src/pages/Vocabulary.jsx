import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { useApp } from '../context.js'
import { EmptyState, ErrorBox, PageHeader, Skeleton, useRun } from '../components/ui.jsx'
import Icon from '../components/icons.jsx'

function Quiz({ questions, onDone }) {
  const [i, setI] = useState(0)
  const [picked, setPicked] = useState(null)
  const [score, setScore] = useState(0)
  const q = questions[i]
  const finished = i >= questions.length
  const choose = (idx) => { if (picked === null) { setPicked(idx); if (idx === q.answer_index) setScore((s) => s + 1) } }
  if (finished) return (
    <div className="card" style={{ textAlign: 'center', padding: '32px 18px' }}>
      <div className="emptystate" style={{ padding: 0 }}><div className="eicon"><Icon name="checkCircle" size={24} /></div>
        <h2>Quiz complete</h2><p>You scored <strong>{score} / {questions.length}</strong>.</p></div>
      <button className="primary" onClick={onDone}>Done</button></div>)
  return (
    <div className="card">
      <div className="row"><span className="muted">Question {i + 1} of {questions.length}</span><span className="spacer" /><button className="ghost sm" onClick={onDone}>Close quiz</button></div>
      <div className="quizbar" aria-hidden="true"><div style={{ width: `${((i + (picked !== null ? 1 : 0)) / questions.length) * 100}%` }} /></div>
      <h3 style={{ marginTop: 0 }}>{q.question}</h3>
      {q.options.map((o, idx) => (
        <button key={idx} className={`opt ${picked !== null ? (idx === q.answer_index ? 'right' : idx === picked ? 'wrong' : '') : ''}`}
          onClick={() => choose(idx)} disabled={picked !== null}>{o}</button>))}
      {picked !== null && (<>
        <div className={`verdict ${picked === q.answer_index ? 'good' : 'bad'}`}>
          <Icon name={picked === q.answer_index ? 'checkCircle' : 'info'} size={18} />
          <span><strong>{picked === q.answer_index ? 'Correct.' : 'Not quite.'}</strong> {q.explanation}</span></div>
        <button className="primary" onClick={() => { setI(i + 1); setPicked(null) }}>{i + 1 === questions.length ? 'Finish' : 'Next question'}</button></>)}
    </div>
  )
}

export default function Vocabulary() {
  const { language, openPage } = useApp()
  const [terms, setTerms] = useState(null)
  const [quiz, setQuiz] = useState(null)
  const [filter, setFilter] = useState('')
  const { loading, error, run, retry } = useRun()
  const load = () => run(async () => setTerms((await api.vocab()).terms))
  useEffect(() => { load() /* eslint-disable-next-line */ }, [])

  const remove = (id) => run(async () => { await api.deleteVocab(id); setTerms((t) => t.filter((x) => x.id !== id)) })
  const startQuiz = () => run(async () => setQuiz((await api.quiz(5, language)).questions))
  const shown = (terms || []).filter((t) => !filter || t.term.toLowerCase().includes(filter.toLowerCase()) || t.meaning.toLowerCase().includes(filter.toLowerCase()))

  return (
    <div className="main">
      <PageHeader title="My vocabulary" subtitle="Words you saved while reading, with a quick quiz to help them stick.">
        <button className="primary" onClick={startQuiz} disabled={loading || !terms?.length}>
          {loading ? <><span className="spinner" />Working…</> : <><Icon name="sparkles" size={15} />Practice quiz ({language})</>}</button>
      </PageHeader>
      <ErrorBox error={error} onRetry={retry} />
      {quiz && <Quiz questions={quiz} onDone={() => setQuiz(null)} />}
      {!terms && !error && <Skeleton lines={5} />}
      {terms && terms.length > 0 && (
        <div className="searchbox" style={{ maxWidth: 420 }}><Icon name="search" size={16} />
          <input type="search" placeholder="Filter saved terms" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Filter saved terms" /></div>)}
      {terms && terms.length === 0 && (
        <div className="panel"><EmptyState icon="vocab" title="No saved terms yet">In a document, select a word in the Reader (or use the Glossary), choose Explain, then Save to vocabulary.</EmptyState></div>)}
      {terms && terms.length > 0 && shown.length === 0 && <p className="muted">No saved term matches “{filter}”.</p>}
      {shown.map((t) => (
        <div key={t.id} className="card">
          <div className="row"><strong>{t.term}</strong>
            {t.filename && <span className="badge neutral">{t.filename}</span>}<span className="spacer" />
            <button className="ghost sm" onClick={() => remove(t.id)} aria-label={`Remove ${t.term}`}><Icon name="trash" size={14} />Remove</button></div>
          <p style={{ margin: '6px 0' }}>{t.meaning}</p>
          {t.data?.expansion && <div className="muted">Full form: {t.data.expansion}</div>}
          {t.data?.translation && <div className="muted">Translation: {t.data.translation}</div>}
          {t.document_id && t.data?.pages?.length > 0 && (
            <span className="chips" style={{ marginTop: 6 }}>{t.data.pages.map((p) => <button key={p} className="pill" onClick={() => openPage(t.document_id, p)}>p. {p}</button>)}</span>)}
        </div>))}
    </div>
  )
}
