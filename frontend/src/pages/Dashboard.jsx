import { useEffect, useState } from 'react'
import { api } from '../api'
import { Bars, Pill, ProtectedImage, nice, when } from '../components/common.jsx'

const COLOURS = { RED: 'var(--RED)', ORANGE: 'var(--ORANGE)', YELLOW: 'var(--YELLOW)' }

export default function Dashboard({ meta, go }) {
  const [stats, setStats] = useState(null)
  const [alerts, setAlerts] = useState([])

  const load = () => { api.stats().then(setStats); api.alerts('limit=8').then(setAlerts) }
  useEffect(() => { load(); const t = setInterval(load, 8000); return () => clearInterval(t) }, [])
  if (!stats) return <p className="muted">Loading…</p>

  const pct = (v) => (v == null ? '—' : `${Math.round(v * 100)}%`)
  const maxDay = Math.max(1, ...stats.per_day.map((d) => d.n))

  return (
    <>
      <h1>Overview</h1>
      <p className="sub">What the camera network has seen, how dangerous it was, and how farmers are responding. Updates every few seconds.</p>

      <div className="grid g4">
        <div className="card stat"><b>{stats.alerts_total}</b><span>alerts raised</span></div>
        <div className="card stat"><b style={{ color: 'var(--RED)' }}>{stats.by_colour.RED ?? 0}</b><span>🔴 RED · human danger</span></div>
        <div className="card stat"><b>{pct(stats.alert_engagement_rate)}</b><span>alerts acknowledged</span></div>
        <div className="card stat"><b>{stats.avg_response_minutes == null ? '—' : `${stats.avg_response_minutes.toFixed(1)} min`}</b><span>average response time</span></div>
        <div className="card stat"><b>{pct(stats.farmer_agreement_rate)}</b><span>farmers say "Correct"</span></div>
        <div className="card stat"><b>{stats.feedback.accepted ?? 0}</b><span>taps used for retraining</span></div>
        <div className="card stat"><b>{stats.feedback.needs_review ?? 0}</b><span>taps awaiting expert review</span></div>
        <div className="card stat"><b>{stats.farms}</b><span>farms connected</span></div>
        <div className="card stat"><b>{stats.devices_online}/{stats.devices_total}</b><span>demo cameras online</span></div>
        <div className="card stat"><b>{stats.unresolved_incidents}</b><span>unresolved incidents</span></div>
        <div className="card stat"><b>{pct(stats.delivery_failure_rate)}</b><span>Telegram delivery failures</span></div>
      </div>

      <div className="grid g2" style={{ marginTop: 16 }}>
        <div className="card">
          <h2>Alerts per day</h2>
          {stats.per_day.length === 0 ? <p className="muted">No alerts yet. Try <a href="#detect" onClick={() => go('detect')}>Live Detect</a>.</p> : (
            <div className="spark" style={{ marginBottom: 22 }}>
              {stats.per_day.map((d) => <div key={d.day} style={{ height: `${(d.n / maxDay) * 100}%` }} title={`${d.day}: ${d.n}`}><span>{d.day.slice(5)}</span></div>)}
            </div>
          )}
        </div>
        <div className="card">
          <h2>Most frequent animals</h2>
          {stats.top_species.length === 0 ? <p className="muted">Nothing yet.</p> :
            <Bars items={stats.top_species.map((s) => ({ label: meta.species_names[s.species].en, value: s.n }))} />}
        </div>
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <h2>Latest alerts</h2>
        {alerts.length === 0 && <p className="muted">No alerts yet.</p>}
        {alerts.map((a) => (
          <div className="alert-item" key={a.id}>
            <ProtectedImage file={a.heatmap_file || a.image_file} alt="" />
            <div>
              <Pill colour={a.colour} /> <b>{meta.species_names[a.species].en}</b> <span className="muted small">· {(a.confidence * 100).toFixed(0)}% · {a.farm_name}</span>
              <div className="small muted">{a.message}</div>
            </div>
            <div className="small muted" style={{ textAlign: 'right' }}>{when(a.created_at)}<br />{a.verdict ? `farmer: ${a.verdict}` : a.acknowledged_at ? 'acknowledged' : 'unread'}</div>
          </div>
        ))}
      </div>
    </>
  )
}
