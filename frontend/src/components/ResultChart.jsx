import { Bar, BarChart, Line, LineChart, Pie, PieChart, Cell, ResponsiveContainer, CartesianGrid, XAxis, YAxis, Tooltip } from 'recharts'

const palette = ['#237b66', '#d79b49', '#6c91b1', '#a4729b', '#7b9660', '#cc795d']

export default function ResultChart({ result }) {
  if (result.chart === 'none' || result.columns.length < 2 || !result.rows.length) return null
  const numeric = result.columns.findIndex((_, i) => i > 0 && result.rows.every(row => row[i] !== null && row[i] !== '' && typeof row[i] !== 'boolean' && Number.isFinite(Number(row[i]))))
  if (numeric < 0) return null
  const data = result.rows.slice(0, 30).map((row, i) => ({ label: String(row[0] ?? i + 1), value: Number(row[numeric]) }))
  if (result.chart === 'pie' && data.some(row => row.value < 0)) return null
  if (result.chart === 'pie' && !data.some(row => row.value > 0)) return null
  const axis = <><CartesianGrid stroke="#e1e8e4" vertical={false}/><XAxis dataKey="label" tick={{fontSize:11}} interval="preserveStartEnd"/><YAxis tick={{fontSize:11}}/><Tooltip/></>
  return <div className="result-chart"><h3>{result.columns[numeric]} by {result.columns[0]}</h3>{result.rows.length > 30 && <small>First 30 rows displayed.</small>}<ResponsiveContainer width="100%" height={250}>
    {result.chart === 'line' ? <LineChart data={data}>{axis}<Line dataKey="value" stroke="#237b66" strokeWidth={3} dot={{r:3}} name={result.columns[numeric]}/></LineChart> : result.chart === 'pie' ? <PieChart><Tooltip/><Pie data={data} dataKey="value" nameKey="label" outerRadius={85} label>{data.map((_, i) => <Cell key={i} fill={palette[i % palette.length]}/>)}</Pie></PieChart> : <BarChart data={data}>{axis}<Bar dataKey="value" fill="#237b66" radius={[4,4,0,0]} name={result.columns[numeric]}/></BarChart>}
  </ResponsiveContainer></div>
}
