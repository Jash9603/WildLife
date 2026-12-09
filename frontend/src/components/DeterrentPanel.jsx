import { useEffect, useState } from 'react'
import { api } from '../api'
import { speak, when } from './common.jsx'

function effectiveStatus(action, now) {
  if (action.status === 'pending' && Date.parse(action.expires_at) <= now) return 'expired'
  if (action.status === 'running' && Date.parse(action.ends_at) <= now) return 'completed'
  return action.status
}

export default function DeterrentPanel({ meta }) {
  const [actions, setActions] = useState([])
  const [confirmed, setConfirmed] = useState({})
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState('')
  const [now, setNow] = useState(Date.now)

  useEffect(() => {
    let mounted = true
    async function refresh() {
      try {
        const latest = await api.deterrents()
        if (mounted) setActions(latest)
      } catch (e) {
        if (mounted) setError(e.message)
      }
    }
    refresh()
    const poll = setInterval(refresh, 5000)
    const clock = setInterval(() => setNow(Date.now()), 1000)
    return () => {
      mounted = false
      clearInterval(poll)
      clearInterval(clock)
    }
  }, [])

  async function decide(id, decision) {
    setBusy(id)
    setError('')
    try {
      const updated = await api.decideDeterrent(id, decision, Boolean(confirmed[id]))
      setActions((current) => current.map((action) => action.id === id ? { ...action, ...updated } : action))
      setConfirmed((current) => ({ ...current, [id]: false }))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(null)
    }
  }

  return (
    <section className="card" style={{ marginTop: 16 }} aria-label="Deterrent simulator">
      <h2>Deterrent simulator</h2>
      <p className="small muted">Review recent Live Detect recommendations. Simulations do not control outdoor equipment.</p>
      {error && <div className="banner error" role="alert">{error}</div>}
      {!actions.length && <p className="muted">No deterrent recommendations yet.</p>}
      {actions.map((action) => {
        const status = effectiveStatus(action, now)
        const label = action.actuator === 'speaker' ? 'Speaker' : 'Sprinkler'
        return (
          <article className="alert-item" key={action.id} aria-label={`${label} recommendation ${action.id}`}>
            <div>
              <b>{label} · {meta.species_names[action.species]?.en ?? action.species}</b>
              <div className="small muted">{action.farm_name} · {action.device_name} · {when(action.created_at)}</div>
              <div className="small" role="status">{status} · {action.duration_seconds}s simulation</div>
            </div>
            {status === 'pending' && (
              <div>
                <label>
                  <input type="checkbox" checked={Boolean(confirmed[action.id])}
                    onChange={(e) => setConfirmed({ ...confirmed, [action.id]: e.target.checked })} />
                  {action.actuator === 'speaker'
                    ? 'I see crop-raiding birds and the area is clear'
                    : 'I see the animal and the area is clear of people and livestock'}
                </label>
                <div className="row">
                  <button className="btn small" disabled={!confirmed[action.id] || busy !== null}
                    onClick={() => decide(action.id, 'start')}>Simulate {label.toLowerCase()}</button>
                  <button className="btn small ghost" disabled={busy !== null}
                    onClick={() => decide(action.id, 'skip')}>Skip</button>
                  {action.actuator === 'speaker' && <button className="btn small ghost" onClick={() => {
                    if (!speak('This is a speaker test.', 'en-IN')) setError('Audio preview is unavailable in this browser.')
                  }}>Preview test voice</button>}
                </div>
              </div>
            )}
            {status === 'running' && (
              <button className="btn small ghost" disabled={busy !== null}
                onClick={() => decide(action.id, 'stop')}>Stop simulation</button>
            )}
          </article>
        )
      })}
    </section>
  )
}
