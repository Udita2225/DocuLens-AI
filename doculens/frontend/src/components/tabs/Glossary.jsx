import { useState } from 'react'
import { api } from '../../api.js'
import { useApp } from '../../context.js'
import { Badge, Empty, ExplainCard, Generator, PageChips } from '../ui.jsx'
import Icon from '../icons.jsx'

export default function GlossaryTab({ doc }) {
  const { language } = useApp()
  const [term, setTerm] = useState(null)
  const [lookup, setLookup] = useState('')
  const [kind, setKind] = useState('all')

  return (
    <div>
      <form className="askbar" onSubmit={(e) => { e.preventDefault(); lookup.trim() && setTerm(lookup.trim()) }}>
        <input value={lookup} onChange={(e) => setLookup(e.target.value)} placeholder="Look up any word or term…" maxLength={120} aria-label="Look up a term" />
        <button className="primary"><Icon name="search" size={15} />Explain</button>
      </form>
      {term && <ExplainCard docId={doc.id} term={term} onClose={() => setTerm(null)} />}
      <hr />
      <Generator label={`Build glossary in ${language}`} resetKey={`${doc.id}-${language}`} icon="vocab"
        title="Glossary of this document"
        hint="Finds difficult words, technical terms and abbreviations, with the pages where they appear."
        load={(refresh) => api.glossary(doc.id, language, refresh)}>
        {(g) => {
          const shown = g.terms.filter((t) => kind === 'all' || t.kind === kind)
          return (
            <div>
              <div className="row" style={{ marginBottom: 6 }}>
                <div className="seg">
                  {['all', 'abbreviation', 'technical', 'difficult'].map((k) => (
                    <button key={k} className={kind === k ? 'on' : ''} onClick={() => setKind(k)}>{k[0].toUpperCase() + k.slice(1)}</button>))}
                </div>
                <span className="muted">{shown.length} term{shown.length === 1 ? '' : 's'}</span>
              </div>
              {g.note && <p className="muted">{g.note}</p>}
              {shown.length === 0 && <Empty>No terms of this kind.</Empty>}
              {shown.map((t) => (
                <div key={t.term} className="card">
                  <div className="row"><strong>{t.term}</strong><Badge>{t.kind}</Badge>
                    {t.expansion && <span className="muted">= {t.expansion}</span>}<span className="spacer" />
                    <button className="sm" onClick={() => { setTerm(t.term); window.scrollTo?.({ top: 0, behavior: 'smooth' }) }}>Explain</button></div>
                  <p style={{ margin: '6px 0' }}>{t.meaning}</p>
                  <PageChips docId={doc.id} pages={t.pages} />
                </div>
              ))}
            </div>
          )
        }}
      </Generator>
    </div>
  )
}
