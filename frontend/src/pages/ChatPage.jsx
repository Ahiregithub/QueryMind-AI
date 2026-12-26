import { useRef, useState, useEffect, lazy, Suspense } from 'react'
import { request } from '../services/api.js'
const ResultChart = lazy(() => import('../components/ResultChart.jsx'))

const prompts = ['Show top 5 customers by completed revenue', 'Show monthly completed sales trends', 'Mumbai se kitne customers hain?', 'Compare sales by product category']

export default function ChatPage({ token, user, onLogout }) {
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  const bottom = useRef(null)
  useEffect(() => { if (messages.length) bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [messages])
  async function ask(value) {
    const query = value.trim()
    if (!query || busy) return
    setBusy(true); setQuestion('')
    setMessages(old => [...old, { question: query, result: null }])
    try {
      const result = await request('/api/chat', { token, method: 'POST', body: {question: query} })
      setMessages(old => old.map((m, i) => i === old.length - 1 ? {...m, result} : m))
    } catch (err) {
      setMessages(old => old.map((m, i) => i === old.length - 1 ? {...m, error: err.message} : m))
      if (err.status === 401) onLogout()
    } finally { setBusy(false) }
  }
  return <div className="workspace chat-workspace"><aside className="sidebar"><div className="brand"><span className="brand-mark">Q</span> QueryMind AI</div><button className="new-chat" disabled={busy} onClick={() => {setMessages([]); setQuestion('')}}>+ New analysis</button><p className="nav-label">Current session</p><p className="chat-side-note">Ask independent questions about the connected business database.</p><footer><strong>{user.name}</strong><small>{user.email}</small><button onClick={onLogout}>Sign out</button></footer></aside>
    <main className="chat-main"><header className="chat-header"><div><h1>Ask your database</h1><p className="muted">Read-only SQL · English and Hinglish</p></div></header>
      <div className="chat-content">{!messages.length ? <section className="chat-welcome"><span className="brand-mark welcome-mark">Q</span><h2>What would you like to know?</h2><p>Ask a question about your sales data in natural language.</p><div className="suggestions">{prompts.map(p => <button key={p} onClick={() => ask(p)} disabled={busy}>{p}<span aria-hidden="true">↗</span></button>)}</div></section> : <div className="chat-thread">{messages.map((message, i) => <article className="chat-turn" key={i}><p className="question-bubble">{message.question}</p><div className="answer-card"><strong>QueryMind AI</strong>{message.error ? <p className="error" role="alert">{message.error}</p> : !message.result ? <p role="status" className="muted">Analyzing schema and validating SQL…</p> : <Answer result={message.result}/>}</div></article>)}</div>}<div ref={bottom}/></div>
      <form className="composer" onSubmit={e => {e.preventDefault(); ask(question)}}><textarea aria-label="Your database question" placeholder="Ask a question about your data…" rows={2} maxLength={3000} value={question} onChange={e => setQuestion(e.target.value)}/><button className="primary" type="submit" disabled={busy || !question.trim()}>Send</button></form><small className="chat-notice">AI-generated SQL is validated before execution. Review results for accuracy.</small>
    </main></div>
}

function Answer({ result }) {
  const [copyStatus, setCopyStatus] = useState('')
  async function copy() {
    try { await navigator.clipboard.writeText(result.sql); setCopyStatus('Copied') }
    catch { setCopyStatus('Copy unavailable') }
  }
  return <><p className="answer-text">{result.explanation}</p>{result.intent === 'query' && <><div className="sql-block"><div><span>SQL · MySQL</span><button onClick={copy}>{copyStatus || 'Copy SQL'}</button></div><pre><code>{result.sql}</code></pre></div><p className="result-meta">{result.row_count} returned rows · {result.duration_ms} ms{result.limit_reached ? ' · Result limit reached' : ''}</p><div className="table-scroll"><table><thead><tr>{result.columns.map((col,i) => <th key={i}>{col}</th>)}</tr></thead><tbody>{result.rows.map((row,i) => <tr key={i}>{row.map((value,j) => <td key={j}>{value === null ? 'NULL' : String(value)}</td>)}</tr>)}</tbody></table></div>{!result.rows.length && <p>No rows matched the query.</p>}{result.chart !== "none" && <Suspense fallback={<p className="muted">Loading chart…</p>}><ResultChart result={result}/></Suspense>}</>}</>
}
