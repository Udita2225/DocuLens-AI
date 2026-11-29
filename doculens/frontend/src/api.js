// API client. Sends the session token, turns backend errors into Error objects that carry a `retryable` flag.
const KEY = 'doculens_token'
let token = null
try { token = localStorage.getItem(KEY) } catch { /* storage unavailable */ }
let onAuthFail = () => {}

export const auth = {
  hasToken: () => !!token,
  set(t) { token = t; try { localStorage.setItem(KEY, t) } catch { /* ignore */ } },
  clear() { token = null; try { localStorage.removeItem(KEY) } catch { /* ignore */ } },
  onFail(fn) { onAuthFail = fn },
}

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) }
  if (token) headers.Authorization = `Bearer ${token}`
  let res
  try {
    res = await fetch(`/api${path}`, { ...options, headers })
  } catch {
    const e = new Error('Connection error. Is the backend running?')
    e.retryable = true
    throw e
  }
  if (!res.ok) {
    let body = {}
    try { body = await res.json() } catch { /* non-JSON error */ }
    if (res.status === 401 && token && !path.startsWith('/auth/')) { auth.clear(); onAuthFail() }
    const detail = Array.isArray(body.detail) ? 'Please check the values you entered.' : body.detail
    const e = new Error(detail || `Request failed (${res.status})`)
    e.retryable = !!body.retryable
    e.status = res.status
    throw e
  }
  return res
}

const post = (body) => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})
const j = async (p, o) => (await request(p, o)).json()

async function download(path, fallbackName) {
  const res = await request(path)
  const blob = await res.blob()
  const cd = res.headers.get('Content-Disposition') || ''
  const name = (cd.match(/filename="?([^";]+)"?/) || [])[1] || fallbackName
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = name
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const api = {
  health: () => j('/health'),
  languages: () => j('/languages'),
  // auth
  register: (email, password) => j('/auth/register', post({ email, password })),
  login: (email, password) => j('/auth/login', post({ email, password })),
  logout: () => j('/auth/logout', { method: 'POST' }),
  me: () => j('/auth/me'),
  dashboard: () => j('/dashboard'),
  // documents
  listDocuments: () => j('/documents'),
  upload: (file) => { const f = new FormData(); f.append('file', file); return j('/documents', { method: 'POST', body: f }) },
  remove: (id) => j(`/documents/${id}`, { method: 'DELETE' }),
  page: (id, page) => j(`/documents/${id}/pages/${page}`),
  summary: (id, language, refresh = false) => j(`/documents/${id}/summary`, post({ language, refresh })),
  ask: (id, question, language) => j(`/documents/${id}/ask`, post({ question, language })),
  messages: (id) => j(`/documents/${id}/messages`),
  // navigator
  navigator: (id) => j(`/documents/${id}/navigator`),
  progress: (id, page) => j(`/documents/${id}/progress`, post({ page })),
  recommend: (id, goal) => j(`/documents/${id}/recommend`, post({ goal })),
  addBookmark: (id, page, note) => j(`/documents/${id}/bookmarks`, post({ page, note })),
  deleteBookmark: (bid) => j(`/bookmarks/${bid}`, { method: 'DELETE' }),
  // glossary and vocabulary
  glossary: (id, language, refresh = false) => j(`/documents/${id}/glossary`, post({ language, refresh })),
  explain: (id, term, language) => j(`/documents/${id}/explain`, post({ term, language })),
  vocab: () => j('/vocab'),
  saveVocab: (body) => j('/vocab', post(body)),
  deleteVocab: (vid) => j(`/vocab/${vid}`, { method: 'DELETE' }),
  quiz: (count, language) => j('/vocab/quiz', post({ count, language })),
  // analysis
  compare: (document_ids, language) => j('/compare', post({ document_ids, language })),
  comparisons: () => j('/comparisons'),
  comparison: (id) => j(`/comparisons/${id}`),
  research: (id, language, refresh = false) => j(`/documents/${id}/research`, post({ language, refresh })),
  researchCompare: (document_ids, language) => j('/research/compare', post({ document_ids, language })),
  askMulti: (document_ids, question, language) => j('/ask-multi', post({ document_ids, question, language })),
  // tools
  actions: (id, language, refresh = false) => j(`/documents/${id}/actions`, post({ language, refresh })),
  translate: (id, language, start_page, end_page) => j(`/documents/${id}/translate`, post({ language, start_page, end_page })),
  downloadTables: (id) => download(`/documents/${id}/tables/export`, `tables-${id}.xlsx`),
  downloadSummary: (id, language) => download(`/documents/${id}/export/summary?language=${encodeURIComponent(language)}`, `summary-${id}.md`),
  downloadReport: (id, language) => download(`/documents/${id}/export/report?language=${encodeURIComponent(language)}`, `report-${id}.md`),
}
