import { useCallback, useEffect, useState } from 'react'
import AuthPage from './pages/AuthPage.jsx'
import SchemaPage from './pages/SchemaPage.jsx'
import ChatPage from './pages/ChatPage.jsx'
import ConnectionsPage from './pages/ConnectionsPage.jsx'
import AnalyticsPage from './pages/AnalyticsPage.jsx'
import { request } from './services/api.js'

export default function App() {
  const [session, setSession] = useState(null)
  const [theme, setTheme] = useState(() => {
    try { return localStorage.getItem('querymind-theme') === 'dark' ? 'dark' : 'light' } catch { return 'light' }
  })
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try { localStorage.setItem('querymind-theme', theme) } catch {}
  }, [theme])
  const login = useCallback((token, user) => setSession({ token, user }), [])
  const logout = useCallback(() => setSession(null), [])
  return session ? <Workspace {...session} onLogout={logout} theme={theme} toggleTheme={() => setTheme(t => t === 'dark' ? 'light' : 'dark')}/> : <AuthPage onLogin={login}/>
}

function Workspace({ token, user, onLogout, theme, toggleTheme }) {
  const [page, setPage] = useState('chat')
  const [sources, setSources] = useState(null)
  const [selected, setSelected] = useState(null)
  const [error, setError] = useState('')
  const [connectionStatus, setConnectionStatus] = useState(null)
  const refresh = useCallback(async () => {
    try { setSources(await request('/api/connections', { token })); setError('') }
    catch (err) { setError(err.message); if (err.status === 401) onLogout() }
  }, [token, onLogout])
  useEffect(() => { refresh() }, [refresh])
  const source = sources && [sources.default, ...sources.connections].find(item => item.id === selected)
  const key = selected ?? 'default'
  useEffect(() => {
    let current = true
    setConnectionStatus(null)
    const suffix = selected === null ? '' : '?connection_id=' + selected
    request('/api/database/status' + suffix, { token }).then(data => {
      if (current) setConnectionStatus({ key, connected: data.business.connected })
    }).catch(err => {
      if (current) setConnectionStatus({ key, connected: false })
      if (current && err.status === 401) onLogout()
    })
    return () => { current = false }
  }, [selected, sources, token, onLogout, key])
  const status = connectionStatus?.key === key ? connectionStatus.connected : null
  return <div className="app-shell">
    <header className="app-top">
      <div className="app-brand"><span className="brand-mark" aria-hidden="true">Q</span><strong>QueryMind<span> AI</span></strong></div>
      <nav className="workspace-tabs" aria-label="Workspace navigation">
        {[[ 'chat', 'AI Chat'], ['schema', 'Schema Explorer'], ['connections', 'Databases'], ['analytics', 'Analytics']].map(([id,label]) =>
          <button key={id} aria-current={page === id ? 'page' : undefined} className={page === id ? 'current' : ''} onClick={() => setPage(id)}>{label}</button>
        )}
      </nav>
      <div className="app-actions">
        <label className="source-select"><span>Data source</span><select aria-label="Active database" value={selected ?? ''} onChange={e => setSelected(e.target.value ? Number(e.target.value) : null)}>
          <option value="">{sources?.default.database || 'Default database'}</option>
          {sources?.connections.map(c => <option key={c.id} value={c.id}>{c.label}</option>)}
        </select></label>
        <button className="theme-button" title="Switch color theme" aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'} onClick={toggleTheme}>{theme === 'dark' ? '☀ Light' : '☾ Dark'}</button>
        <button className="profile-button" onClick={onLogout} title={'Sign out · ' + user.email}><span className="avatar">{user.name?.slice(0,1).toUpperCase() || 'U'}</span><span>Sign out</span></button>
      </div>
    </header>
    {error && <p role="alert" className="error">{error}</p>}
    <div className="app-content">
      <div className="app-view" hidden={page !== 'chat'}><ChatPage key={key} token={token} user={user} onLogout={onLogout} connectionId={selected} databaseName={source?.database} connectionStatus={status} onOpenDatabases={() => setPage('connections')}/></div>
      {page === 'schema' && <div className="app-view"><SchemaPage key={key} token={token} user={user} onLogout={onLogout} connectionId={selected}/></div>}
      {page === 'connections' && <div className="app-view"><ConnectionsPage token={token} sources={sources} selected={selected} onSelect={setSelected} onRefresh={refresh} onLogout={onLogout}/></div>}
      {page === 'analytics' && <div className="app-view"><AnalyticsPage token={token} onLogout={onLogout}/></div>}
    </div>
  </div>
}
