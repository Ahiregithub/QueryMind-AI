import { useState } from 'react'
import { request } from '../services/api.js'

export default function ConnectionsPage({ token, sources, selected, onSelect, onRefresh, onLogout }) {
  const endpoint = sources?.default
  const [fields, setFields] = useState({ label: '', database: '', username: '', password: '' })
  const [busy, setBusy] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [error, setError] = useState('')
  const update = (key, value) => {
    setFields(old => ({ ...old, [key]: value }))
    setFeedback(''); setError('')
  }
  const ready = endpoint && Object.values(fields).every(v => v.trim())
  async function submit(save) {
    if (!ready || busy) return
    setBusy(true); setFeedback(''); setError('')
    try {
      const data = await request(save ? '/api/connections' : '/api/connections/test', {
        token, method: 'POST', body: { ...fields, host: endpoint.host, port: endpoint.port }
      })
      if (save) {
        await onRefresh()
        onSelect(data.id)
        setFields({ label: '', database: '', username: '', password: '' })
        setFeedback('Connection saved. Open AI Chat or Schema Explorer to use it.')
      } else setFeedback('Connection successful. Read-only access verified.')
    } catch (err) {
      setError(err.message)
      if (err.status === 401) onLogout()
    } finally { setBusy(false) }
  }
  async function testSaved(source) {
    setBusy(true); setFeedback(''); setError('')
    try {
      const data = source.id === null
        ? (await request('/api/database/status', { token })).business
        : await request('/api/connections/' + source.id + '/test', { token, method: 'POST' })
      if (!data.connected) throw new Error('Unable to connect to the database.')
      setFeedback(source.label + ': connection successful.')
    } catch (err) {
      setError(err.message)
      if (err.status === 401) onLogout()
    } finally { setBusy(false) }
  }
  return <main className="connections-main">
    <header className="connections-header"><div><h1>Databases</h1><p className="muted">Manage your read-only MySQL connections.</p></div><button className="secondary" disabled={busy} onClick={onRefresh}>Refresh</button></header>
    {error && <p role="alert" className="error">{error}</p>}
    {feedback && <p role="status" className="connection-success">{feedback}</p>}
    <div className="connection-layout">
      <section className="data-panel">
        <h2>Available connections</h2>
        {sources ? [sources.default, ...sources.connections].map(source =>
          <article key={source.id ?? 'default'} className={'connection-card ' + (selected === source.id ? 'active-connection' : '')}>
            <div className="connection-name"><strong>{source.label}</strong>{selected === source.id && <span className="connection-success">Active</span>}</div>
            <span className="muted">{source.database} · MySQL</span>
            <small>{source.host}:{source.port}</small>
            <div className="connection-actions">
              <button className="secondary" disabled={busy} onClick={() => testSaved(source)}>Test connection</button>
              <button className="primary" disabled={busy || selected === source.id} onClick={() => onSelect(source.id)}>{selected === source.id ? 'Selected' : 'Use database'}</button>
            </div>
          </article>) : <p>Loading connections…</p>}
      </section>
      <section className="data-panel">
        <h2>Add MySQL database</h2>
        <p className="muted">Use a dedicated MySQL account with SELECT-only access to this database.</p>
        <form className="connection-form" onSubmit={e => { e.preventDefault(); submit(true) }}>
          <div className="connection-address"><label>Host<input value={endpoint?.host || ''} readOnly /></label><label>Port<input value={endpoint?.port || ''} readOnly /></label></div>
          <label>Connection name<input required maxLength={100} value={fields.label} onChange={e => update('label', e.target.value)} placeholder="e.g. College analytics"/></label>
          <label>Database name<input required maxLength={64} value={fields.database} onChange={e => update('database', e.target.value)} placeholder="college"/></label>
          <label>Read-only username<input required maxLength={32} autoComplete="off" value={fields.username} onChange={e => update('username', e.target.value)} placeholder="college_reader"/></label>
          <label>Password<input required type="password" maxLength={1024} autoComplete="new-password" value={fields.password} onChange={e => update('password', e.target.value)}/></label>
          <small>Host and port are set by the server administrator. Saved credentials are encrypted in the application database.</small>
          <div className="connection-actions"><button type="button" className="secondary" disabled={!ready || busy} onClick={() => submit(false)}>Test connection</button><button type="submit" className="primary" disabled={!ready || busy}>{busy ? 'Checking…' : 'Save connection'}</button></div>
        </form>
      </section>
    </div>
  </main>
}
