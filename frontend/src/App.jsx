import { useEffect, useState } from 'react'
export default function App() {
  const [status, setStatus] = useState('Checking backend…')
  useEffect(() => {
    const ctrl = new AbortController()
    fetch('/api/health', { signal: ctrl.signal })
      .then(response => { if (!response.ok) throw new Error('API unavailable'); return response.json() })
      .then(data => setStatus(data.status === 'healthy' ? 'Backend connected successfully' : 'Unexpected backend response'))
      .catch(error => { if (error.name !== 'AbortError') setStatus('Backend connection failed') })
    return () => ctrl.abort()
  }, [])
  return <main><section><h1>QueryMind AI</h1><p>AI-Powered Conversational Database Assistant</p><p role="status">{status}</p></section></main>
}
