import { useState } from 'react'
import { request, uploadDataset } from '../services/api.js'

export default function ConnectionsPage({ token, sources, selected, onSelect, onRefresh, onLogout }) {
  const [dialect, setDialect] = useState("mysql")
  const endpoint = dialect === "postgresql" ? sources?.postgresql : sources?.default
  const [fields, setFields] = useState({ label: '', database: '', username: '', password: '' })
  const [busy, setBusy] = useState(false)
  const [feedback, setFeedback] = useState('')
  const [error, setError] = useState('')
  const [file, setFile] = useState(null)
  const [uploadKey, setUploadKey] = useState(0)
  const [dragging, setDragging] = useState(false)
  function chooseFile(candidate) {
    setFeedback(''); setError(''); setFile(null)
    if (!candidate) return
    if (!/\.(csv|xlsx|sqlite|sqlite3|db)$/i.test(candidate.name) || candidate.size > 10 * 1024 * 1024 || candidate.size === 0) {
      setError('Select a CSV, XLSX or SQLite database file up to 10 MB.'); return
    }
    setFile(candidate)
  }
  async function upload(e) {
    e.preventDefault()
    if (!file || busy) return
    setBusy(true); setError(''); setFeedback('')
    try {
      const data = await uploadDataset(file, token)
      await onRefresh(); onSelect(data.id)
      setFile(null); setUploadKey(k => k + 1)
      setFeedback('Imported ' + data.tables.length + ' table(s). Open AI Chat to analyze your file.')
    } catch (err) { setError(err.message); if (err.status === 401) onLogout() }
    finally { setBusy(false) }
  }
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
        token, method: 'POST', body: { ...fields, dialect, host: endpoint.host, port: endpoint.port }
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
    <header className="connections-header"><div><h1>Databases</h1><p className="muted">Manage database connections and uploaded datasets.</p></div><button className="secondary" disabled={busy} onClick={onRefresh}>Refresh</button></header>
    {error && <p role="alert" className="error">{error}</p>}
    {feedback && <p role="status" className="connection-success">{feedback}</p>}
    <div className="connection-layout">
      <section className="data-panel">
        <h2>Available connections</h2>
        {sources ? [sources.default, ...sources.connections].map(source =>
          <article key={source.id ?? 'default'} className={'connection-card ' + (selected === source.id ? 'active-connection' : '')}>
            <div className="connection-name"><strong>{source.label}</strong>{selected === source.id && <span className="connection-success">Active</span>}</div>
            <span className="muted">{source.database} · {source.dialect === "sqlite" ? "SQLite" : source.dialect === "postgresql" ? "PostgreSQL" : "MySQL"}</span>
            <small>{source.dialect === "sqlite" ? source.tables.map(t => t.name + " (" + t.row_count + " rows)").join(", ") : source.host + ":" + source.port}</small>
            <div className="connection-actions">
              <button className="secondary" disabled={busy} onClick={() => testSaved(source)}>Test connection</button>
              <button className="primary" disabled={busy || selected === source.id} onClick={() => onSelect(source.id)}>{selected === source.id ? 'Selected' : 'Use database'}</button>
            </div>
          </article>) : <p>Loading connections…</p>}
      </section>
      <div className="connection-stack">
      <section className="data-panel">
        <h2>Upload a dataset</h2>
        <p className="muted">Analyze a CSV, Excel workbook or SQLite database file.</p>
        <form className="connection-form" onSubmit={upload}>
          <label className={'upload-zone ' + (dragging ? 'dragging' : '')} onDragOver={e => { e.preventDefault(); if (!busy) setDragging(true) }} onDragLeave={() => setDragging(false)} onDrop={e => { e.preventDefault(); setDragging(false); if (!busy) chooseFile(e.dataTransfer.files[0]) }}>
            <strong>{file ? file.name : 'Choose or drop a file'}</strong>
            <span className="muted">CSV, XLSX, SQLite · Up to 10 MB</span>
            <input key={uploadKey} type="file" accept=".csv,.xlsx,.sqlite,.sqlite3,.db" disabled={busy} onChange={e => chooseFile(e.target.files[0])} aria-label="Select dataset"/>
          </label>
          <small>Your file becomes a private, read-only SQLite dataset. Excel sheets become tables; SQLite uploads copy ordinary tables. Use data you are authorized to analyze.</small>
          <button className="primary" type="submit" disabled={!file || busy}>{busy ? 'Processing…' : 'Upload & connect'}</button>
        </form>
      </section>
      <section className="data-panel">
        <h2>Add database connection</h2>
        <p className="muted">Use a dedicated account with SELECT-only access to the target database.</p>
        <form className="connection-form" onSubmit={e => { e.preventDefault(); submit(true) }}>
          <label>Database engine<select value={dialect} onChange={e => {setDialect(e.target.value);setFields({label:"",database:"",username:"",password:""});setError("");setFeedback("")}} disabled={busy}><option value="mysql">MySQL</option><option value="postgresql">PostgreSQL</option></select></label>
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
    </div>
  </main>
}
