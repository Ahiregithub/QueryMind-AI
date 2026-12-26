import { useCallback, useEffect, useState } from 'react'
import { request } from '../services/api.js'

export default function SchemaPage({ token, user, onLogout, connectionId = null }) {
  const [status, setStatus] = useState(null)
  const [schema, setSchema] = useState(null)
  const [selected, setSelected] = useState('')
  const [search, setSearch] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const load = useCallback(async () => {
    setBusy(true); setError('')
    try {
      const suffix = connectionId === null ? '' : '?connection_id=' + connectionId
      const current = await request('/api/database/status' + suffix, { token })
      setStatus(current)
      if (!current.business.connected) { setSchema(null); setSelected(''); setError('Business database not connected. Check your connection in Databases.'); return }
      const data = await request('/api/database/schema' + suffix, { token })
      setSchema(data)
      setSelected(previous => data.tables.some(t => t.name === previous) ? previous : data.tables[0]?.name || '')
    } catch (err) {
      setError(err.message)
      if (err.status === 401) onLogout()
    } finally { setBusy(false) }
  }, [token, onLogout, connectionId])
  useEffect(() => { load() }, [load])
  const table = schema?.tables.find(t => t.name === selected)
  const matches = schema?.tables.filter(t => t.name.toLowerCase().includes(search.trim().toLowerCase())) || []
  return <div className="workspace">
    <aside className="sidebar">
      <p className="nav-label">Tables {schema && <span>({schema.table_count})</span>}</p>
      <input className="search-field" aria-label="Filter schema tables" placeholder="Find a table…" value={search} onChange={e => setSearch(e.target.value)}/>
      <div className="table-list">{matches.length ? matches.map(t => <button key={t.name} onClick={() => setSelected(t.name)} className={selected === t.name ? 'selected' : ''}>{t.name}</button>) : <small>{schema ? 'No matching tables' : 'No tables loaded'}</small>}</div>
    </aside>
    <main className="workspace-main">
      <header><div><h1>Schema explorer</h1></div><button disabled={busy} className="secondary" onClick={load}>{busy ? 'Loading…' : 'Refresh schema'}</button></header>
      <p className="muted">Inspect the columns, keys and relationships in your connected business database.</p>
      {error && <p role="alert" className="error">{error}</p>}
      <div className="metrics">
        <section><small>Application database</small><strong>{status?.application.connected ? 'Connected' : status ? 'Disconnected' : 'Checking…'}</strong><span>{status?.application.name || '—'}</span></section>
        <section><small>Business database</small><strong>{status?.business.connected ? 'Connected' : status ? 'Disconnected' : 'Checking…'}</strong><span>{status?.business.name || '—'}</span></section>
        <section><small>Discovered tables</small><strong>{schema?.table_count ?? '—'}</strong><span>{schema?.relationships.length ?? '—'} relationships</span></section>
      </div>
      <section className="data-panel">
        <h2>{table?.name || 'Database tables'}</h2>
        {table ? <><div className="table-scroll"><table><thead><tr><th>Column</th><th>Data type</th><th>Nullable</th><th>Key</th></tr></thead><tbody>{table.columns.map(col => <tr key={col.name}><td>{col.name}</td><td><code>{col.type}</code></td><td>{col.nullable ? 'Yes' : 'No'}</td><td>{col.primary_key ? <span className="key-label">PK</span> : table.foreign_keys.some(f => f.columns.includes(col.name)) ? <span className="key-label foreign">FK</span> : '—'}</td></tr>)}</tbody></table></div><h3>Relationships</h3>{table.foreign_keys.length ? <ul className="relations">{table.foreign_keys.map((fk, i) => <li key={i}>{fk.columns.join(', ')} → {fk.target_table} ({fk.target_columns.join(', ')})</li>)}</ul> : <p className="muted">No outgoing foreign keys.</p>}</> : <p className="muted">{busy ? 'Discovering tables…' : 'Connect the business database to explore its schema.'}</p>}
      </section>
    </main>
  </div>
}
