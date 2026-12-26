import { useRef, useState, useEffect, lazy, Suspense } from 'react'
import { request, downloadResults } from '../services/api.js'
const ResultChart = lazy(() => import('../components/ResultChart.jsx'))

const samplePrompts = ['Show top 5 customers by completed revenue', 'Show monthly completed sales trends', 'Mumbai se kitne customers hain?', 'Compare sales by product category']
const genericPrompts = ['Show 10 records from the main table', 'Count records in the main table', 'Which categories have the most records?', 'Show a monthly trend if dates are available']

export default function ChatPage({ token, user, onLogout, connectionId = null, databaseName, connectionStatus, onOpenDatabases }) {
  const prompts = databaseName === 'querymind_sales' ? samplePrompts : genericPrompts
  const [question, setQuestion] = useState('')
  const [aiRecommendations, setAiRecommendations] = useState(false)
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(false)
  const [conversationId, setConversationId] = useState(null)
  const [conversations, setConversations] = useState([])
  const [historyError, setHistoryError] = useState('')
  const [olderMessages, setOlderMessages] = useState(false)
  const [search, setSearch] = useState('')
  const [renaming, setRenaming] = useState(false)
  const [title, setTitle] = useState('')
  const [historyOpen, setHistoryOpen] = useState(() => !window.matchMedia('(max-width: 760px)').matches)
  const chatBody = useRef(null)
  const inputRef = useRef(null)
  const closeOnMobile = () => { if (window.matchMedia('(max-width: 760px)').matches) setHistoryOpen(false) }
  useEffect(() => {
    function close(e) { if (e.key === 'Escape' && window.matchMedia('(max-width: 760px)').matches) setHistoryOpen(false) }
    window.addEventListener('keydown', close)
    return () => window.removeEventListener('keydown', close)
  }, [])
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
    setConversationId(null); setMessages([]); setQuestion(''); setOlderMessages(false); setRenaming(false); setAiRecommendations(false); closeOnMobile(); inputRef.current?.focus()
  }
  async function openChat(id) {
    if (busy || loading) return
    setLoading(true); setRenaming(false)
    try {
      const data = await request('/api/conversations/' + id, { token })
      const turns = []
      for (const message of data.messages) {
        if (message.role === 'user') turns.push({ question: message.question, result: null })
        else if (turns.length) turns[turns.length - 1].result = message.result
      }
      setConversationId(id); setMessages(turns); setQuestion(''); setOlderMessages(data.older_messages); setHistoryError(''); setAiRecommendations(false); closeOnMobile()
    } catch (err) { setHistoryError(err.message); if (err.status === 401) onLogout() }
    finally { setLoading(false) }
  }
  async function rename(e) {
    e.preventDefault()
    if (!title.trim() || !conversationId) return
    setLoading(true)
    try {
      await request('/api/conversations/' + conversationId, { token, method: 'PATCH', body: {title} })
      setRenaming(false); await refreshHistory()
    } catch (err) { setHistoryError(err.message); if (err.status === 401) onLogout() }
    finally { setLoading(false) }
  }
  async function remove() {
    if (!conversationId || !window.confirm('Delete this conversation and its saved query history?')) return
    setLoading(true)
    try {
      await request('/api/conversations/' + conversationId, { token, method: 'DELETE' })
      newChat(); await refreshHistory()
    } catch (err) { setHistoryError(err.message); if (err.status === 401) onLogout() }
    finally { setLoading(false) }
  }
  useEffect(() => {
    if (messages.length && chatBody.current) {
      const body = chatBody.current
      const last = body.querySelector('.chat-turn:last-child')
      if (last) body.scrollTop += last.getBoundingClientRect().top - body.getBoundingClientRect().top - 16
    }
  }, [messages])
  async function ask(value) {
    const query = value.trim()
    if (!query || busy || loading) return
    setBusy(true); setQuestion(''); setAiRecommendations(false)
    setMessages(old => [...old, { question: query, result: null }])
    try {
      const result = await request('/api/chat', { token, method: 'POST', body: {question: query, conversation_id: conversationId, connection_id: connectionId, ai_recommendations: aiRecommendations} })
      setConversationId(result.conversation_id)
      setMessages(old => old.map((m, i) => i === old.length - 1 ? {...m, result} : m))
      await refreshHistory()
    } catch (err) {
      setMessages(old => old.map((m, i) => i === old.length - 1 ? {...m, error: err.message} : m))
      if (err.status === 401) onLogout()
    } finally { setBusy(false) }
  }
  const current = conversations.find(c => c.id === conversationId)
  const visibleChats = conversations.filter(c => c.title.toLowerCase().includes(search.toLowerCase()))
  return <div className={'workspace chat-workspace' + (!historyOpen ? ' history-closed' : '')}>
    {historyOpen && <button className="history-backdrop" aria-label="Close chat history" onClick={() => setHistoryOpen(false)}/>}
    {historyOpen && <aside className="sidebar chat-sidebar" aria-label="Chat history">
      <div className="sidebar-heading"><button className="new-chat" disabled={busy || loading} onClick={newChat}><span aria-hidden="true">＋</span> New chat</button><button className="sidebar-close" aria-label="Close chat history panel" onClick={() => setHistoryOpen(false)}>×</button></div>
      <label className="history-label" htmlFor="chat-search">Conversations</label>
      <input id="chat-search" className="search-field" placeholder="Search chats…" value={search} onChange={e => setSearch(e.target.value)}/>
      <div className="table-list chat-history">{visibleChats.map(c => <button key={c.id} className={conversationId === c.id ? 'selected' : ''} disabled={busy || loading} onClick={() => openChat(c.id)} title={c.title}><span className="history-icon" aria-hidden="true"/> <span className="history-title">{c.title}</span></button>)}</div>
      {!visibleChats.length && <p className="chat-side-note">{search ? 'No matching conversations.' : 'Your saved chats for this database will appear here.'}</p>}
      {historyError && <p className="error" role="alert">{historyError}</p>}
      <div className="sidebar-bottom"><p className="history-label">Current data source</p><strong>{databaseName || 'Default database'}</strong><div className="source-status"><span className={'status-dot ' + (connectionStatus === true ? 'online' : connectionStatus === false ? 'offline' : 'pending')}/>{connectionStatus === true ? 'Connected' : connectionStatus === false ? 'Unavailable' : 'Checking connection'}</div><button className="secondary" onClick={onOpenDatabases}>Manage databases</button></div>
    </aside>}
    <main className="chat-main">
      <header className="chat-header">
        <div className="chat-title"><button className="secondary compact" onClick={() => setHistoryOpen(v => !v)} aria-label={historyOpen ? 'Hide chat history' : 'Show chat history'}>{historyOpen ? '‹' : '☰'}</button><div><h1>{current?.title || 'New conversation'}</h1><p className="muted">{databaseName || 'Default database'} <span className={'status-dot ' + (connectionStatus === true ? 'online' : connectionStatus === false ? 'offline' : 'pending')}/> {connectionStatus === true ? 'Connected' : connectionStatus === false ? 'Unavailable' : 'Checking'} · Read-only</p></div></div>
        {!historyOpen && <button className="secondary compact quick-new" onClick={newChat} disabled={busy || loading}>+ New chat</button>}
        {conversationId && <div className="chat-actions"><button className="secondary compact" disabled={busy || loading} onClick={() => {setTitle(current?.title || 'New conversation'); setRenaming(true)}}>Rename</button><button className="secondary compact danger-text" onClick={remove} disabled={busy || loading}>Delete</button></div>}
      </header>
      {renaming && <form className="rename-form" onSubmit={rename}><input className="search-field" maxLength={200} value={title} onChange={e => setTitle(e.target.value)} aria-label="Conversation title" required autoFocus/><button className="primary compact" disabled={loading}>Save</button><button type="button" className="secondary compact" onClick={() => setRenaming(false)}>Cancel</button></form>}
      <div className="chat-content" ref={chatBody}>
        {olderMessages && <p className="muted">Showing the latest 50 turns.</p>}
        {loading ? <p role="status" className="empty-state">Loading conversation…</p> : !messages.length ?
          <section className="chat-welcome"><span className="brand-mark welcome-mark" aria-hidden="true">Q</span><h2>What would you like to discover?</h2><p>Explore <strong>{databaseName || 'your database'}</strong> in English or Hinglish.</p>
            <div className="suggestions">{prompts.map(p => <button key={p} onClick={() => ask(p)} disabled={busy || loading}><span>{p}</span><span className="suggestion-arrow" aria-hidden="true">↗</span></button>)}</div>
          </section> : <div className="chat-thread">{messages.map((message, i) => <article className="chat-turn" key={i}><p className="question-bubble">{message.question}</p><div className="answer-card"><div className="answer-heading"><span className="brand-mark mini-mark">Q</span><strong>QueryMind AI</strong></div>{message.error ? <div className="answer-error"><p className="error" role="alert">{message.error}</p>{i === messages.length - 1 && <button className="secondary compact" disabled={busy || loading} onClick={() => {setQuestion(message.question); inputRef.current?.focus()}}>Edit question</button>}</div> : !message.result ? <p role="status" className="muted"><span className="loading-dot"/> Analyzing schema and validating SQL…</p> : <Answer result={message.result} token={token} onLogout={onLogout}/>}</div></article>)}</div>}
      </div>
      <div className="composer-area"><form className="composer" onSubmit={e => {e.preventDefault(); ask(question)}}><textarea ref={inputRef} aria-label="Your database question" placeholder="Ask a question or follow up…" rows={2} maxLength={3000} value={question} onChange={e => setQuestion(e.target.value)} onKeyDown={e => {if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {e.preventDefault(); ask(question)}}}/><button className="primary send-button" type="submit" disabled={busy || loading || !question.trim()}>{busy ? 'Working…' : 'Send ↑'}</button></form><label className="insight-opt-in"><input type="checkbox" checked={aiRecommendations} disabled={busy || loading} onChange={e => setAiRecommendations(e.target.checked)}/><span>AI-prioritized recommendations <small>· Send derived trend signals (not raw rows) to Groq for this question</small></span></label><small className="chat-notice">AI-generated SQL is validated before execution. Verify important results. Shift + Enter for a new line.</small></div>
    </main>
  </div>
}

function Answer({ result, token, onLogout }) {
  const [copyStatus, setCopyStatus] = useState('')
  const [exporting, setExporting] = useState('')
  const [exportError, setExportError] = useState('')
  const [page, setPage] = useState(0)
  const [showSQL, setShowSQL] = useState(false)
  const [filter, setFilter] = useState('')
  const [wrapCells, setWrapCells] = useState(false)
  const filteredRows = result.rows.filter(row => !filter.trim() || row.some(value => String(value ?? 'NULL').toLowerCase().includes(filter.toLowerCase().trim())))
  const perPage = 20
  const pageCount = Math.max(1, Math.ceil(filteredRows.length / perPage))
  async function copy() {
    try { await navigator.clipboard.writeText(result.sql); setCopyStatus('Copied') }
    catch { setCopyStatus('Copy unavailable') }
  }
  async function download(format) {
    setExporting(format); setExportError('')
    try { await downloadResults(result, format, token) }
    catch (err) { setExportError(err.message); if (err.status === 401) onLogout() }
    finally { setExporting('') }
  }
  return <><p className="answer-text">{result.explanation}</p>{result.result_summary && <p className="result-summary">{result.result_summary}</p>}
    {result.schema_retrieval && <details className="schema-context-details">
      <summary>Schema context · {result.schema_retrieval.selected_tables.length} of {result.schema_retrieval.total_tables} tables retrieved</summary>
      <p className="muted">{result.schema_retrieval.selected_tables.join(', ') || 'No matching tables'}{result.schema_retrieval.partial ? ' · Relevant subset' : ' · Full schema'}</p>
    </details>}
    {result.intent === 'query' && <>
      <div className="sql-block"><div><button className="sql-toggle" onClick={() => setShowSQL(v => !v)} aria-expanded={showSQL}>{showSQL ? '▾' : '▸'} SQL · {result.dialect === 'sqlite' ? 'SQLite' : result.dialect === 'postgresql' ? 'PostgreSQL' : 'MySQL'}</button><button onClick={copy}>{copyStatus || 'Copy SQL'}</button></div>{showSQL && <pre><code>{result.sql}</code></pre>}</div>
      <div className="result-toolbar"><div><strong>Query results</strong><p className="result-meta">{result.row_count} returned rows · {result.duration_ms} ms{result.limit_reached ? ' · Result limit reached' : ''}{result.correction_attempts > 0 ? ' · SQL repaired' : ''}</p></div><div className="export-actions"><button className="secondary compact" disabled={!!exporting || !result.columns.length} onClick={() => download('csv')}>{exporting === 'csv' ? 'Exporting…' : '↓ CSV'}</button><button className="secondary compact" disabled={!!exporting || !result.columns.length} onClick={() => download('xlsx')}>{exporting === 'xlsx' ? 'Exporting…' : '↓ Excel'}</button></div></div>
      {exportError && <p className="error" role="alert">{exportError}</p>}
      {!!result.rows.length && <div className="result-controls"><input className="search-field" aria-label="Filter result rows" placeholder="Filter returned rows…" value={filter} onChange={e => {setFilter(e.target.value);setPage(0)}}/><label><input type="checkbox" checked={wrapCells} onChange={e => setWrapCells(e.target.checked)}/> Wrap cells</label></div>}
      {result.history_preview && <p className="muted">Saved preview: {result.rows.length} of {result.row_count} rows. Downloads contain only the available preview.</p>}
      {!!result.columns.length && <div className={'table-scroll result-table' + (wrapCells ? ' wrap-cells' : '')} tabIndex={0} role="region" aria-label="Query result table"><table><thead><tr>{result.columns.map((col,i) => <th key={i} scope="col">{col}</th>)}</tr></thead><tbody>{filteredRows.slice(page*perPage, (page+1)*perPage).map((row,i) => <tr key={i}>{row.map((value,j) => <td key={j} title={value === null ? 'NULL' : String(value)}>{value === null ? <span className="muted">NULL</span> : String(value)}</td>)}</tr>)}</tbody></table></div>}
      {filteredRows.length > perPage && <div className="pagination"><small>{page*perPage+1}–{Math.min((page+1)*perPage,filteredRows.length)} of {filteredRows.length} matching rows</small><div><button className="secondary compact" disabled={page===0} onClick={()=>setPage(p=>p-1)}>Previous</button><button className="secondary compact" disabled={page+1>=pageCount} onClick={()=>setPage(p=>p+1)}>Next</button></div></div>}
      {!filteredRows.length && !!result.rows.length && <p className="empty-state">No rows match your filter.</p>}
      {!result.rows.length && !result.history_preview && <p>No rows matched the query.</p>}
      {!!filter.trim() && <small>Showing {filteredRows.length} of {result.rows.length} returned rows. Export and chart use all available results.</small>}
      {result.chart !== 'none' && !result.history_preview && <Suspense fallback={<p className="muted">Loading chart…</p>}><ResultChart result={result}/></Suspense>}
      {result.business_insights && <BusinessInsights insights={result.business_insights} preview={result.history_preview}/>}
    </>}
  </>
}


function BusinessInsights({ insights, preview }) {
  if (!insights.findings?.length) return null
  const mode = {ai: 'AI-prioritized', fallback: 'Local recommendations · AI unavailable', local: 'Local recommendations'}[insights.recommendation_mode]
  return <section className="business-insights" aria-label="Business insights">
    <div className="insights-heading"><h3>Business insights</h3><span className="muted">Computed from query results</span></div>
    <small>{insights.scope}{preview ? ' Findings were calculated before the saved rows were shortened.' : ''}</small>
    <div className="insight-grid">{insights.findings.map((finding, i) => <article className="insight-finding" key={i}><strong>{finding.title}</strong><p>{finding.detail}</p></article>)}</div>
    {!!insights.recommendations?.length && <div className="insight-recommendations"><h4>Recommended next steps</h4><small>{mode}</small><ul>{insights.recommendations.map((item, i) => <li key={i}>{item}</li>)}</ul></div>}
  </section>
}
