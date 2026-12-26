import { useCallback, useState } from 'react'
import AuthPage from './pages/AuthPage.jsx'
import SchemaPage from './pages/SchemaPage.jsx'
import ChatPage from './pages/ChatPage.jsx'

export default function App() {
  const [session, setSession] = useState(null)
  const [page, setPage] = useState('chat')
  const login = useCallback((token, user) => setSession({ token, user }), [])
  const logout = useCallback(() => setSession(null), [])
  return session ? <div className="app-shell"><nav className="workspace-tabs" aria-label="Workspace navigation"><button className={page === 'chat' ? 'current' : ''} onClick={() => setPage('chat')}>AI Chat</button><button className={page === 'schema' ? 'current' : ''} onClick={() => setPage('schema')}>Schema Explorer</button></nav><div hidden={page !== 'chat'}><ChatPage {...session} onLogout={logout}/></div><div hidden={page !== 'schema'}><SchemaPage {...session} onLogout={logout}/></div></div> : <AuthPage onLogin={login}/>
}
