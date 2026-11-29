import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../../api.js'
import { Empty, ErrorBox, ExplainCard, Skeleton, useRun } from '../ui.jsx'
import Icon from '../icons.jsx'

/** Smart Reading Navigator (Module 4): page reader with progress, bookmarks, sections, key pages, goal search,
 *  and select-text-to-explain (Module 3). */
export default function Reader({ doc }) {
  const [nav, setNav] = useState(null)
  const [page, setPage] = useState(1)
  const [text, setText] = useState(null)
  const [selection, setSelection] = useState('')
  const [explain, setExplain] = useState(null)
  const [goal, setGoal] = useState('')
  const [recs, setRecs] = useState(null)
  const [note, setNote] = useState('')
  const { error, run, retry } = useRun()
  const textRef = useRef(null)

  const loadNav = useCallback(() => run(async () => {
    const n = await api.navigator(doc.id)
    setNav(n)
    return n
  }), [doc.id]) // eslint-disable-line

  useEffect(() => {
    loadNav().then((n) => n && setPage(Math.min(n.progress.last_page || 1, doc.page_count)))
  }, [doc.id]) // eslint-disable-line

  useEffect(() => {
    let cancelled = false
    setSelection('')
    setText(null)
    api.page(doc.id, page).then((r) => !cancelled && setText(r.text)).catch((e) => !cancelled && setText(e.message))
    // FR-34: viewing a page counts it as read
    const t = setTimeout(() => {
      api.progress(doc.id, page).then((p) => setNav((n) => (n ? { ...n, progress: p } : n))).catch(() => {})
    }, 800)
    return () => { cancelled = true; clearTimeout(t) }
  }, [doc.id, page])

  const goto = (p) => { setPage(Math.max(1, Math.min(doc.page_count, p))); textRef.current?.scrollTo?.({ top: 0 }) }

  // Arrow keys turn pages (ignored while typing in a field)
  useEffect(() => {
    const onKey = (e) => {
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName) || e.metaKey || e.ctrlKey || e.altKey) return
      if (e.key === 'ArrowLeft') goto(page - 1)
      if (e.key === 'ArrowRight') goto(page + 1)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }) // eslint-disable-line

  const onSelect = () => {
    const s = window.getSelection()?.toString().trim() || ''
    if (s && s.length <= 100 && textRef.current?.contains(window.getSelection().anchorNode)) setSelection(s)
  }
  const bookmark = nav?.bookmarks.find((b) => b.page_number === page)
  const toggleBookmark = () => run(async () => {
    if (bookmark) await api.deleteBookmark(bookmark.id)
    else await api.addBookmark(doc.id, page, note || null)
    setNote('')
    setNav(await api.navigator(doc.id))
  })
  const recommend = (e) => {
    e.preventDefault()
    if (goal.trim().length < 2) return
    run(async () => setRecs((await api.recommend(doc.id, goal.trim())).recommendations))
  }

  if (!nav) return <div><ErrorBox error={error} onRetry={retry} /><Skeleton lines={8} /></div>
  const p = nav.progress
  return (
    <div className="reader">
      <div className="readmain">
        <div className="readtools">
          <button className="iconbtn" onClick={() => goto(page - 1)} disabled={page <= 1} aria-label="Previous page"><Icon name="chevLeft" size={17} /></button>
          <label className="pageinput">Page
            <input type="number" min={1} max={doc.page_count} value={page}
              onChange={(e) => e.target.value && goto(Number(e.target.value))} aria-label="Page number" />
            of {doc.page_count}</label>
          <button className="iconbtn" onClick={() => goto(page + 1)} disabled={page >= doc.page_count} aria-label="Next page"><Icon name="chevRight" size={17} /></button>
          <span className="spacer" />
          <button className={bookmark ? 'on' : ''} onClick={toggleBookmark}>
            <Icon name="bookmark" size={15} fill={!!bookmark} />{bookmark ? 'Bookmarked' : 'Bookmark page'}</button>
          {!bookmark && <input className="notein" placeholder="Add a note to the bookmark (optional)" value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} aria-label="Bookmark note" />}
        </div>
        <ErrorBox error={error} />
        <div className="paper">
          <div className="paperhead"><span>Page {page}</span><span>Select a word or phrase to explain it</span></div>
          {text === null
            ? <div style={{ padding: '22px 28px' }}><Skeleton lines={9} /></div>
            : <pre className="pagetext" ref={textRef} onMouseUp={onSelect} onKeyUp={onSelect} tabIndex={0} aria-label={`Text of page ${page}`}>{text}</pre>}
        </div>
        {selection && (
          <div className="selbar">
            <button className="primary" onClick={() => { setExplain(selection); setSelection('') }}>
              <Icon name="sparkles" size={15} />Explain “{selection.length > 30 ? selection.slice(0, 30) + '…' : selection}”</button>
          </div>
        )}
        {explain && <ExplainCard docId={doc.id} term={explain} onClose={() => setExplain(null)} />}
      </div>

      <aside className="readside">
        <div className="card">
          <strong><Icon name="clock" size={16} />{nav.reading_time.minutes} min read <span className="muted" style={{ fontWeight: 400 }}>· {nav.reading_time.words.toLocaleString()} words</span></strong>
          <div className="bar" role="progressbar" aria-valuenow={p.percent} aria-valuemin={0} aria-valuemax={100} aria-label="Reading progress"><div style={{ width: `${p.percent}%` }} /></div>
          <span className="muted">{p.pages_read} of {nav.page_count} pages read ({p.percent}%)</span>
        </div>

        <div className="card">
          <strong><Icon name="target" size={16} />Find what to read</strong>
          <form className="askbar" onSubmit={recommend}>
            <input value={goal} onChange={(e) => setGoal(e.target.value)} placeholder="e.g. methodology, deadlines" maxLength={300} aria-label="Reading goal" />
            <button className="primary">Go</button>
          </form>
          {recs && (recs.length === 0 ? <Empty>No matching pages.</Empty> : recs.map((r) => (
            <button key={r.page} className="linkrow" onClick={() => goto(r.page)}>
              <strong>p. {r.page}</strong>{r.section && <span className="muted"> · {r.section}</span>}
              <span className="snip">{r.snippet}</span></button>
          )))}
        </div>

        <div className="card">
          <strong><Icon name="list" size={16} />Sections</strong>
          {nav.sections.length === 0 ? <Empty>No section headings detected.</Empty> : (
            <ul className="toc">{nav.sections.map((s, i) => (
              <li key={i} style={{ paddingLeft: (s.level - 1) * 12 }}>
                <button className="linkbtn" onClick={() => goto(s.page_number)}>{s.title} <span className="muted">p. {s.page_number}</span></button></li>))}</ul>
          )}
        </div>

        <div className="card">
          <strong><Icon name="sparkles" size={16} />Key pages</strong>
          {nav.important_pages.map((ip) => (
            <button key={ip.page} className="linkrow" onClick={() => goto(ip.page)}>
              <strong>p. {ip.page}</strong> <span className="muted">· {ip.reason}</span><span className="snip">{ip.snippet}</span></button>))}
        </div>

        <div className="card">
          <strong><Icon name="file" size={16} />Important paragraphs</strong>
          {nav.important_paragraphs.map((ip, i) => (
            <button key={i} className="linkrow" onClick={() => goto(ip.page)}>
              <strong>p. {ip.page}</strong><span className="snip">{ip.text.slice(0, 160)}…</span></button>))}
        </div>

        <div className="card">
          <strong><Icon name="bookmark" size={16} />Bookmarks</strong>
          {nav.bookmarks.length === 0 ? <Empty>No bookmarks yet.</Empty> : nav.bookmarks.map((b) => (
            <button key={b.id} className="linkrow" onClick={() => goto(b.page_number)}>
              <strong>p. {b.page_number}</strong>{b.note && <span className="muted"> · {b.note}</span>}</button>))}
        </div>
      </aside>
    </div>
  )
}
