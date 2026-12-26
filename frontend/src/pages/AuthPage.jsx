import { useState } from 'react'
import { request } from '../services/api.js'

export default function AuthPage({ onLogin }) {
  const [register, setRegister] = useState(false)
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function submit(event) {
    event.preventDefault()
    setBusy(true); setError('')
    try {
      if (register) await request('/api/auth/register', { method: 'POST', body: { name, email, password } })
      const tokens = await request('/api/auth/login', { method: 'POST', body: { email, password } })
      const user = await request('/api/auth/me', { token: tokens.access_token })
      onLogin(tokens.access_token, user)
      setPassword('')
    } catch (err) { setError(err.message) }
    finally { setBusy(false) }
  }
  return <div className="auth-layout">
    <section className="auth-intro">
      <div className="brand"><span className="brand-mark">Q</span> QueryMind AI</div>
      <div><p className="eyebrow">Data analytics workspace</p><h1>Ask better questions.<br/>Understand your data.</h1><p>Connect databases or upload spreadsheets, ask questions in natural language, and turn your results into useful insights.</p></div>
      <div className="intro-footer">Read-only business database access</div>
    </section>
    <section className="auth-panel">
      <form className="auth-form" onSubmit={submit}>
        <h2>{register ? 'Create your account' : 'Welcome back'}</h2>
        <p>{register ? 'Set up your QueryMind workspace.' : 'Sign in to your analytics workspace.'}</p>
        {register && <label>Name<input value={name} onChange={e => setName(e.target.value)} maxLength={100} required autoComplete="name"/></label>}
        <label>Email<input type="email" value={email} onChange={e => setEmail(e.target.value)} required autoComplete="email"/></label>
        <label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} required minLength={register ? 12 : 1} maxLength={128} autoComplete={register ? 'new-password' : 'current-password'}/></label>
        {register && <small>Use at least 12 characters.</small>}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={busy}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</button>
        <button type="button" className="text-button" disabled={busy} onClick={() => { setRegister(!register); setError(''); setPassword('') }}>{register ? 'Already have an account? Sign in' : 'New here? Create an account'}</button>
      </form>
    </section>
  </div>
}
