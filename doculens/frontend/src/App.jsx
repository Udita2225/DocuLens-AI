import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, auth } from './api.js'
import { AppContext } from './context.js'
import { BrandMark, ConfirmDialog, PageViewer, Spinner } from './components/ui.jsx'
import Icon from './components/icons.jsx'
import Login from './pages/Login.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Documents from './pages/Documents.jsx'
import MultiDoc from './pages/MultiDoc.jsx'
import Vocabulary from './pages/Vocabulary.jsx'

const NAV = [
  ['dashboard', 'Dashboard', 'dashboard'], ['documents', 'Documents', 'file'],
  ['multi', 'Compare', 'files'], ['vocab', 'Vocabulary', 'vocab'],
]
const safeGet = (k) => { try { return localStorage.getItem(k) } catch { return null } }
const safeSet = (k, v) => { try { localStorage.setItem(k, v) } catch { /* ignore */ } }

function useTheme() {
  const [theme, setTheme] = useState(() => safeGet('doculens_theme'))   // 'light' | 'dark' | null (system)
  useEffect(() => {
    const el = document.documentElement
    if (theme) el.setAttribute('data-theme', theme); else el.removeAttribute('data-theme')
  }, [theme])
  const isDark = theme ? theme === 'dark' : window.matchMedia?.('(prefers-color-scheme: dark)').matches
  const toggle = () => { const next = isDark ? 'light' : 'dark'; setTheme(next); safeSet('doculens_theme', next) }
  return [isDark, toggle]
}

export default function App() {
  const [user, setUser] = useState(null)
  const [checking, setChecking] = useState(auth.hasToken())
  const [view, setView] = useState('dashboard')
  const [docs, setDocs] = useState([])
  const [selected, setSelected] = useState(null)
  const [languages, setLanguages] = useState(['English'])
  const [language, setLanguage] = useState(() => safeGet('doculens_lang') || 'English')
  const [health, setHealth] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [toasts, setToasts] = useState([])
  const [viewer, setViewer] = useState(null)
  const [confirm, setConfirm] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [tick, setTick] = useState(0)
  const [hidePrivacy, setHidePrivacy] = useState(() => safeGet('doculens_privacy_ok') === '1')
  const [isDark, toggleTheme] = useTheme()

  const toast = useCallback((message, kind = 'ok') => {
    const id = Math.random().toString(36).slice(2)
    setToasts((t) => [...t, { id, message, kind }])
    if (kind === 'ok') setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3500)
  }, [])
  const dismiss = (id) => setToasts((t) => t.filter((x) => x.id !== id))

  const logout = useCallback(() => { auth.clear(); setUser(null); setDocs([]); setSelected(null); setView('dashboard') }, [])
  useEffect(() => { auth.onFail(logout) }, [logout])
  useEffect(() => { api.languages().then((r) => setLanguages(r.languages)).catch(() => {}); api.health().then(setHealth).catch(() => {}) }, [])
  useEffect(() => {
    if (!auth.hasToken()) return
    api.me().then((r) => setUser(r.user)).catch(() => auth.clear()).finally(() => setChecking(false))
  }, [])

  const refresh = useCallback(async () => { setDocs((await api.listDocuments()).documents); setTick((t) => t + 1) }, [])
  useEffect(() => { if (user) refresh().catch((e) => toast(e.message, 'err')) }, [user, refresh, toast])
  useEffect(() => { safeSet('doculens_lang', language) }, [language])

  const upload = async (file) => {
    if (!file) return
    setUploading(true)
    try {
      const doc = await api.upload(file)
      await refresh()
      setSelected(doc.id); setView('documents')
      toast(`Uploaded ${doc.filename || file.name}`)
    } catch (e) { toast(e.message, 'err') } finally { setUploading(false) }
  }
  const remove = async () => {
    const { id } = confirm
    setDeleting(true)
    try { await api.remove(id); if (selected === id) setSelected(null); await refresh(); toast('Document deleted') } catch (e) { toast(e.message, 'err') }
    setDeleting(false); setConfirm(null)
  }
  const openDoc = (id) => { setSelected(id); setView('documents') }
  const ctx = useMemo(() => ({ language, docs, openPage: (docId, page) => docId && setViewer({ docId, page }) }), [language, docs])

  if (checking) return <div className="loginpage" style={{ placeItems: 'center', display: 'grid' }}><Spinner /></div>
  if (!user) return <Login onAuthed={setUser} />

  const closeViewer = () => setViewer(null)
  return (
    <AppContext.Provider value={ctx}>
      <div className="shell">
        <aside className="rail">
          <div className="brand">
            <BrandMark />
            <div><div className="brand-name">DocuLens AI</div><div className="brand-sub">Turn documents into clear insights</div></div>
          </div>
          <nav className="rail-nav" aria-label="Main">
            {NAV.map(([id, label, icon]) => (
              <button key={id} className={view === id ? 'on' : ''} aria-current={view === id ? 'page' : undefined} onClick={() => setView(id)}>
                <Icon name={icon} size={18} />{label}</button>))}
          </nav>
          <div className="rail-foot">
            <label className="rail-field"><span>Response language</span>
              <select value={language} onChange={(e) => setLanguage(e.target.value)} aria-label="Response language">{languages.map((l) => <option key={l}>{l}</option>)}</select></label>
            <div className="rail-user">
              <span className="avatar" aria-hidden="true">{user.email[0]}</span>
              <span className="email" title={user.email}>{user.email}</span>
              <span className="rail-tools">
                <button className="ghost iconbtn" onClick={toggleTheme} aria-label={isDark ? 'Switch to light theme' : 'Switch to dark theme'} title="Toggle theme"><Icon name={isDark ? 'sun' : 'moon'} size={17} /></button>
                <button className="ghost iconbtn" onClick={() => api.logout().catch(() => {}).finally(logout)} aria-label="Sign out" title="Sign out"><Icon name="logout" size={17} /></button>
              </span>
            </div>
          </div>
        </aside>

        <main className="content">
          {health && !health.ai_configured && (
            <div className="notice warnbox" role="alert"><Icon name="alert" size={17} />
              <span><strong>The AI API key is not configured yet.</strong> Uploading and reading work, but AI features need a key (see the README).</span></div>)}
          {!hidePrivacy && (
            <div className="notice"><Icon name="shield" size={17} />
              <span>Your PDFs are stored on this server and visible only to you. When you use an AI feature, the relevant document text is sent to the configured external AI service.</span>
              <button className="ghost iconbtn sm" aria-label="Dismiss privacy notice" onClick={() => { setHidePrivacy(true); safeSet('doculens_privacy_ok', '1') }}><Icon name="x" size={15} /></button></div>)}
          {view === 'dashboard' && <Dashboard onOpenDoc={openDoc} onUpload={upload} uploading={uploading} refreshKey={tick} />}
          {view === 'documents' && <Documents docs={docs} selected={selected} onSelect={setSelected} onUpload={upload} onDelete={(d) => setConfirm(d)} uploading={uploading} />}
          {view === 'multi' && <MultiDoc docs={docs} />}
          {view === 'vocab' && <Vocabulary />}
        </main>
      </div>

      {viewer && <PageViewer docId={viewer.docId} page={viewer.page} onClose={closeViewer} onPage={(p) => p >= 1 && setViewer({ ...viewer, page: p })} />}
      {confirm && (
        <ConfirmDialog title="Delete this document?" confirmLabel="Delete document" danger busy={deleting} onConfirm={remove} onCancel={() => !deleting && setConfirm(null)}>
          <p><strong>{confirm.filename}</strong> and everything derived from it (summaries, glossary, bookmarks, chat history) will be permanently removed.</p>
        </ConfirmDialog>)}
      <div className="toasts" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`} role={t.kind === 'err' ? 'alert' : 'status'}>
            <Icon name={t.kind === 'err' ? 'alert' : 'checkCircle'} size={18} /><span>{t.message}</span>
            <button onClick={() => dismiss(t.id)} aria-label="Dismiss"><Icon name="x" size={15} /></button></div>))}
      </div>
    </AppContext.Provider>
  )
}
