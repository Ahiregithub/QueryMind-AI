import { useRef, useState, useEffect, lazy, Suspense } from 'react'
import { request } from '../services/api.js'
const ResultChart = lazy(() => import('../components/ResultChart.jsx'))

const samplePrompts = ['Show top 5 customers by completed revenue', 'Show monthly completed sales trends', 'Mumbai se kitne customers hain?', 'Compare sales by product category']

export default function ChatPage({ token, user, onLogout, connectionId = null, databaseName }) {
  const prompts = databaseName === 'querymind_sales' ? samplePrompts : ['Show the latest records in the main table', 'Count records in the main table', 'Which categories have the most records?', 'Show a monthly trend if dates are available']
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(false)
  const [conversationId, setConversationId] = useState(null)
  const [conversations, setConversations] = useState([])
  const [historyError, setHistoryError] = useState('')
  const [olderMessages, setOlderMessages] = useState(false)
  async function refreshHistory() {
    try {
      setConversations((await request('/api/conversations', { token })).filter(c => (c.connection_id ?? null) === connectionId))
      setHistoryError('')
    } catch (err) {
      setHistoryError(err.message)
      if (err.status === 401) onLogout()
    }
  }
  useEffect(() => { refreshHistory() }, [token])
  function newChat() {
    setConversationId(null); setMessages([]); setQuestion(''); setOlderMessages(false)
  }
  async function openChat(id) {
    if (busy || loading) return
    setLoading(true)
    try {
      const data = await request('/api/conversations/' + id, { token })
      const turns = []
      for (const message of data.messages) {
        if (message.role === 'user') turns.push({ question: message.question, result: null })
        else if (turns.length) turns[turns.length - 1].result = message.result
      }
      setConversationId(id); setMessages(turns); setQuestion(''); setOlderMessages(data.older_messages); setHistoryError('')
    } catch (err) {
      setHistoryError(err.message)
      if (err.status === 401) onLogout()
    } finally { setLoading(false) }
  }
  const bottom = useRef(null)
  useEffect(() => { if (messages.length) bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [messages])
  async function ask(value) {
    const query = value.trim()
    if (!query || busy || loading) return
    setBusy(true); setQuestion('')
    setMessages(old => [...old, { question: query, result: null }])
    try {
      const result = await request('/api/chat', { token, method: 'POST', body: {question: query, conversation_id: conversationId, connection_id: connectionId} })
      setConversationId(result.conversation_id)
      setMessages(old => old.map((m, i) => i === old.length - 1 ? {...m, result} : m))
      await refreshHistory()
    } catch (err) {
      setMessages(old => old.map((m, i) => i === old.length - 1 ? {...m, error: err.message} : m))
      if (err.status === 401) onLogout()
    } finally { setBusy(false) }
  }
  return <div className="workspace chat-workspace"><aside className="sidebar"><div className="brand"><span className="brand-mark">Q</span> QueryMind AI</div><button className="new-chat" disabled={busy || loading} onClick={newChat}>+ New chat</button><p className="nav-label">Chat history</p><div className="table-list chat-history">{conversations.map(c => <button key={c.id} className={conversationId === c.id ? "selected" : ""} disabled={busy || loading} onClick={() => openChat(c.id)} title={c.title}>{c.title}</button>)}</div>{!conversations.length && <p className="chat-side-note">Your saved conversations will appear here.</p>}{historyError && <p className="error" role="alert">{historyError}</p>}<footer><strong>{user.name}</strong><small>{user.email}</small><button onClick={onLogout}>Sign out</button></footer></aside>
    <main className="chat-main"><header className="chat-header"><div><h1>Ask your database</h1><p className="muted">{databaseName || "Default database"} · Read-only SQL</p></div></header>
      <div className="chat-content">{olderMessages && <p className="muted">Showing the latest 50 turns.</p>}{loading ? <p role="status">Loading conversation…</p> : !messages.length ? <section className="chat-welcome"><span className="brand-mark welcome-mark">Q</span><h2>What would you like to know?</h2><p>Ask a question about your connected database in natural language.</p><div className="suggestions">{prompts.map(p => <button key={p} onClick={() => ask(p)} disabled={busy || loading}>{p}<span aria-hidden="true">↗</span></button>)}</div></section> : <div className="chat-thread">{messages.map((message, i) => <article className="chat-turn" key={i}><p className="question-bubble">{message.question}</p><div className="answer-card"><strong>QueryMind AI</strong>{message.error ? <p className="error" role="alert">{message.error}</p> : !message.result ? <p role="status" className="muted">Analyzing schema and validating SQL…</p> : <Answer result={message.result}/>}</div></article>)}</div>}<div ref={bottom}/></div>
      <form className="composer" onSubmit={e => {e.preventDefault(); ask(question)}}><textarea aria-label="Your database question" placeholder="Ask a question or follow up…" rows={2} maxLength={3000} value={question} onChange={e => setQuestion(e.target.value)}/><button className="primary" type="submit" disabled={busy || loading || !question.trim()}>Send</button></form><small className="chat-notice">AI-generated SQL is validated before execution. Review results for accuracy.</small>
    </main></div>
}

function Answer({ result }) {
  const [copyStatus, setCopyStatus] = useState('')
  async function copy() {
    try { await navigator.clipboard.writeText(result.sql); setCopyStatus('Copied') }
    catch { setCopyStatus('Copy unavailable') }
  }
  return <><p className="answer-text">{result.explanation}</p>{result.result_summary && <p>{result.result_summary}</p>}{result.intent === 'query' && <><div className="sql-block"><div><span>SQL · {result.dialect === "sqlite" ? "SQLite" : "MySQL"}</span><button onClick={copy}>{copyStatus || 'Copy SQL'}</button></div><pre><code>{result.sql}</code></pre></div><p className="result-meta">{result.row_count} returned rows · {result.duration_ms} ms{result.limit_reached ? ' · Result limit reached' : ''}{result.correction_attempts > 0 ? ' · SQL repaired' : ''}</p><>{result.history_preview && <p className="muted">Saved preview: {result.rows.length} of {result.row_count} rows. Ask again for fresh full results.</p>}</><div className="table-scroll"><table><thead><tr>{result.columns.map((col,i) => <th key={i}>{col}</th>)}</tr></thead><tbody>{result.rows.map((row,i) => <tr key={i}>{row.map((value,j) => <td key={j}>{value === null ? 'NULL' : String(value)}</td>)}</tr>)}</tbody></table></div>{!result.rows.length && !result.history_preview && <p>No rows matched the query.</p>}{result.chart !== "none" && !result.history_preview && <Suspense fallback={<p className="muted">Loading chart…</p>}><ResultChart result={result}/></Suspense>}</>}</>
}
