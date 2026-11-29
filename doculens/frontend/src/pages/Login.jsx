import { useState } from 'react'
import { api, auth } from '../api.js'
import { BrandMark, ErrorBox, useRun } from '../components/ui.jsx'
import Icon from '../components/icons.jsx'

const FEATURES = [
  ['message', 'Ask and get cited answers', 'Every answer links to the pages it came from.'],
  ['book', 'Read with a guide', 'Progress, key pages and word explanations as you read.'],
  ['files', 'Compare documents', 'See exactly what changed between versions or papers.'],
]

export default function Login({ onAuthed }) {
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const { loading, error, run, clear } = useRun()

  const submit = (e) => {
    e.preventDefault()
    run(async () => {
      const r = mode === 'login' ? await api.login(email, password) : await api.register(email, password)
      auth.set(r.token)
      onAuthed(r.user)
    })
  }
  const login = mode === 'login'
  return (
    <div className="loginpage">
      <section className="loginside">
        <div className="brand" style={{ padding: 0 }}><BrandMark size={36} /><div className="brand-name">DocuLens AI</div></div>
        <div>
          <h2>Turn documents into clear insights.</h2>
          <p>Upload a PDF and understand it faster, with answers you can check against the source.</p>
          <ul className="featlist">
            {FEATURES.map(([icon, title, text]) => (
              <li key={title}><Icon name={icon} size={18} /><span><strong>{title}</strong>{text}</span></li>))}
          </ul>
        </div>
        <span className="muted" style={{ color: '#7f89a8', position: 'relative' }}>AI-generated content can contain mistakes. Verify it against the document.</span>
      </section>

      <section className="loginmain">
        <form className="login" onSubmit={submit}>
          <div className="brand"><BrandMark size={34} /><div className="brand-name">DocuLens AI</div></div>
          <div>
            <h1>{login ? 'Welcome back' : 'Create your account'}</h1>
            <p className="muted" style={{ marginTop: 6 }}>{login ? 'Sign in to continue to your documents.' : 'Start with your email and a password.'}</p>
          </div>
          <label className="field">Email
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" placeholder="you@example.com" autoFocus /></label>
          <label className="field">Password
            <span className="pwwrap">
              <input type={show ? 'text' : 'password'} value={password} onChange={(e) => setPassword(e.target.value)} required minLength={login ? 1 : 8}
                autoComplete={login ? 'current-password' : 'new-password'} placeholder={login ? 'Your password' : 'At least 8 characters'} />
            <button
  type="button"
  className="password-toggle"
  onClick={() => setShow(prev => !prev)}
  aria-label={show ? 'Hide password' : 'Show password'}
>
  <Icon name={show ? 'eyeOff' : 'eye'} size={20} />
</button>
            </span></label>
          <ErrorBox error={error} onClose={clear} />
          <button className="primary" disabled={loading}>{loading && <span className="spinner" />}{loading ? 'Please wait…' : login ? 'Sign in' : 'Create account'}</button>
          <button type="button" className="linkbtn" onClick={() => { clear(); setMode(login ? 'register' : 'login') }}>
            {login ? 'New here? Create an account' : 'Already registered? Sign in'}</button>
          <p className="fine"><Icon name="shield" size={15} />Your PDFs are stored on this server and visible only to your account. When you use an AI feature, the relevant document text is sent to the configured external AI service.</p>
        </form>
      </section>
    </div>
  )
}
