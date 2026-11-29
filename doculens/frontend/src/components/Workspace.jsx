import { useState } from 'react'
import { SummaryTab, AskTab } from './tabs/SummaryAsk.jsx'
import Reader from './tabs/Reader.jsx'
import GlossaryTab from './tabs/Glossary.jsx'
import { ResearchTab, ActionsTab } from './tabs/ResearchActions.jsx'
import ToolsTab from './tabs/Tools.jsx'
import Icon from './icons.jsx'

const TABS = [
  ['summary', 'Summary', 'sparkles'], ['ask', 'Ask', 'message'], ['reader', 'Reader', 'book'],
  ['glossary', 'Glossary', 'vocab'], ['research', 'Research', 'flask'], ['actions', 'ActionLens', 'list'], ['tools', 'Tools', 'wrench'],
]

export default function Workspace({ doc }) {
  const [tab, setTab] = useState('summary')
  return (
    <div>
      <div className="wshead">
        <div style={{ minWidth: 0 }}>
          <h2>{doc.filename}</h2>
          <div className="wsmeta">
            <span className="badge neutral">{doc.page_count} page{doc.page_count === 1 ? '' : 's'}</span>
            {doc.used_ocr && <span className="badge neutral">OCR used</span>}
          </div>
        </div>
      </div>
      <div className="tabs" role="tablist" aria-label="Document tools">
        {TABS.map(([id, label, icon]) => (
          <button key={id} role="tab" aria-selected={tab === id} className={tab === id ? 'on' : ''} onClick={() => setTab(id)}>
            <Icon name={icon} size={16} />{label}</button>))}
      </div>
      <div className="tabpane" key={tab} role="tabpanel">
        {tab === 'summary' && <SummaryTab doc={doc} />}
        {tab === 'ask' && <AskTab doc={doc} />}
        {tab === 'reader' && <Reader doc={doc} />}
        {tab === 'glossary' && <GlossaryTab doc={doc} />}
        {tab === 'research' && <ResearchTab doc={doc} />}
        {tab === 'actions' && <ActionsTab doc={doc} />}
        {tab === 'tools' && <ToolsTab doc={doc} />}
      </div>
    </div>
  )
}
