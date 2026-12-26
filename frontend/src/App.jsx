import { useCallback, useEffect, useState } from 'react'
import AuthPage from './pages/AuthPage.jsx'
import SchemaPage from './pages/SchemaPage.jsx'
import ChatPage from './pages/ChatPage.jsx'
import ConnectionsPage from './pages/ConnectionsPage.jsx'
import { request } from './services/api.js'

export default function App() {
  const [session, setSession] = useState(null)
  const login = useCallback((token, user) => setSession({ token, user }), [])
  const logout = useCallback(() => setSession(null), [])
  return session ? <Workspace {...session} onLogout={logout}/> : <AuthPage onLogin={login}/>
}

function Workspace({ token, user, onLogout }) {
  const [page, setPage] = useState('chat')
  const [sources, setSources] = useState(null)
  const [selected, setSelected] = useState(null)
  const [error, setError] = useState('')
  const refresh = useCallback(async () => {
    try { setSources(await request('/api/connections', { token })); setError('') }
    catch (err) { setError(err.message); if (err.status === 401) onLogout() }
  }, [token, onLogout])
  useEffect(() => { refresh() }, [refresh])
  const source = sources && [sources.default, ...sources.connections].find(item => item.id === selected)
  const key = selected ?? 'default'
  return <div className="app-shell">
    <nav className="workspace-tabs" aria-label="Workspace navigation">
      {[[ 'chat', 'AI Chat'], ['schema', 'Schema Explorer'], ['connections', 'Databases']].map(([id,label]) =>
        <button key={id} className={page === id ? 'current' : ''} onClick={() => setPage(id)}>{label}</button>
      )}
      <label className="source-select"><span>Database</span><select aria-label="Active database" value={selected ?? ''} onChange={e => setSelected(e.target.value ? Number(e.target.value) : null)}>
        <option value="">{sources?.default.database || 'Default database'}</option>
        {sources?.connections.map(c => <option key={c.id} value={c.id}>{c.label} · {c.database}</option>)}
      </select></label>
    </nav>
    {error && <p role="alert" className="error">{error}</p>}
    <div hidden={page !== 'chat'}><ChatPage key={key} token={token} user={user} onLogout={onLogout} connectionId={selected} databaseName={source?.database}/></div>
    <div hidden={page !== 'schema'}><SchemaPage key={key} token={token} user={user} onLogout={onLogout} connectionId={selected}/></div>
    {page === 'connections' && <ConnectionsPage token={token} sources={sources} selected={selected} onSelect={setSelected} onRefresh={refresh} onLogout={onLogout}/>}
  </div>
}
