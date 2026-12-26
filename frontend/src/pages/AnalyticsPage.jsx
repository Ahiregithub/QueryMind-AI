import { useCallback, useEffect, useMemo, useState } from 'react'
import { request } from '../services/api.js'

const number = value => new Intl.NumberFormat('en-IN').format(value ?? 0)

export default function AnalyticsPage({ token, onLogout }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [search, setSearch] = useState('')
  const load = useCallback(async () => {
    setBusy(true); setError('')
    try { setData(await request('/api/analytics', { token })) }
    catch (e) { setError(e.message); if (e.status === 401) onLogout() }
    finally { setBusy(false) }
  }, [token, onLogout])
  useEffect(() => { load() }, [load])
  const activity = useMemo(() => {
    const dates = new Map()
    for (const query of data?.recent ?? []) {
      const day = query.created_at.slice(0, 10)
      dates.set(day, (dates.get(day) || 0) + 1)
    }
    return [...dates.entries()].sort(([a], [b]) => a.localeCompare(b)).slice(-14)
  }, [data])
  const max = Math.max(1, ...activity.map(([, count]) => count))
  const recent = (data?.recent ?? []).filter(q => (q.title + ' ' + q.sql).toLowerCase().includes(search.toLowerCase()))
  const metrics = [
    ['Successful queries', data && number(data.successful_queries), 'Recorded executions'],
    ['Rows returned', data && number(data.returned_rows), 'Across saved queries'],
    ['Average latency', data && (data.average_duration_ms === null ? '—' : number(data.average_duration_ms) + ' ms'), 'Database execution time'],
    ['Conversations', data && number(data.conversations), 'Saved chats']
  ]
  return <main className="analytics-main">
    <header className="page-heading"><div><h1>Query analytics</h1><p className="muted">Monitor your saved query activity across all data sources.</p></div><button className="secondary" onClick={load} disabled={busy}>{busy ? 'Refreshing…' : 'Refresh'}</button></header>
    {error && <p className="error" role="alert">{error}</p>}
    <section className="analytics-metrics">{metrics.map(([label,value,description]) => <article className="metric-card" key={label}><small>{label}</small><strong>{value ?? '—'}</strong><span>{description}</span></article>)}</section>
    <section className="data-panel activity-panel">
      <div className="panel-heading"><div><h2>Query activity</h2><p className="muted">Execution counts on the latest active dates, from up to 100 recorded queries.</p></div></div>
      {activity.length ? <div className="activity-bars" aria-label="Successful query counts by date">{activity.map(([date,count]) => <div className="activity-column" key={date}><strong>{count}</strong><div className="bar-track"><div style={{height: (count/max*100) + '%'}}/></div><small title={date}>{date.slice(5)}</small></div>)}</div> : <p className="empty-state">Run a successful query to see your activity here.</p>}
    </section>
    <section className="data-panel">
      <div className="panel-heading"><div><h2>Recent queries</h2><p className="muted">Up to 100 successful executions</p></div><input className="search-field" aria-label="Search query history" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search queries…"/></div>
      <div className="table-scroll"><table><thead><tr><th>Conversation & SQL</th><th>Rows</th><th>Duration</th><th>Executed</th></tr></thead><tbody>{recent.map(q => <tr key={q.id}><td><details className="query-details"><summary>{q.title}</summary><pre>{q.sql}</pre></details></td><td>{number(q.row_count)}</td><td>{q.duration_ms ?? '—'} ms</td><td>{q.created_at.replace('T',' ').slice(0,16)}</td></tr>)}</tbody></table></div>
      {!recent.length && <p className="empty-state">{busy ? 'Loading query history…' : 'No matching queries.'}</p>}
    </section>
  </main>
}
