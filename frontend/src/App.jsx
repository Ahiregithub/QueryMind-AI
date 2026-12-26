import { useCallback, useState } from 'react'
import AuthPage from './pages/AuthPage.jsx'
import SchemaPage from './pages/SchemaPage.jsx'

export default function App() {
  const [session, setSession] = useState(null)
  const login = useCallback((token, user) => setSession({ token, user }), [])
  const logout = useCallback(() => setSession(null), [])
  return session ? <SchemaPage {...session} onLogout={logout}/> : <AuthPage onLogin={login}/>
}
