import { useEffect, useState } from 'react'
import { api } from '../api'
import { Bars, Pill, when } from '../components/common.jsx'
import DeterrentPanel from '../components/DeterrentPanel.jsx'

export default function Operations({ meta, farms, setFarms }) {
  const [devices, setDevices] = useState([])
  const [alerts, setAlerts] = useState([])
  const [risk, setRisk] = useState(null)
  const [stats, setStats] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState({})

  async function load() {
    try {
      const [d, a, r, s] = await Promise.all([
        api.devices(), api.alerts('limit=50'), api.risk(), api.stats(),
      ])
      setDevices(d); setAlerts(a); setRisk(r); setStats(s); setError('')
    } catch (e) {
      setError(e.message)
    }
  }

  useEffect(() => { load() }, [])

  async function heartbeat(device) {
    setBusy((v) => ({ ...v, [`device-${device.id}`]: true }))
    try {
      await api.heartbeat(device.id, device.battery_percent ?? 100, device.signal_percent ?? 85)
      await load()
    } catch (e) { setError(e.message) } finally {
      setBusy((v) => ({ ...v, [`device-${device.id}`]: false }))
    }
  }

  async function setDeterrents(device, enabled) {
    setBusy((v) => ({ ...v, [`device-${device.id}`]: true }))
    try {
      await api.setDeterrentsEnabled(device.id, enabled)
      await load()
    } catch (e) { setError(e.message) } finally {
      setBusy((v) => ({ ...v, [`device-${device.id}`]: false }))
    }
  }

  async function consent(farm, enabled) {
    if (!enabled && !window.confirm(`Stop retaining and delete stored images for ${farm.name}?`)) return
    setBusy((v) => ({ ...v, [`farm-${farm.id}`]: true }))
    try {
      await api.setImageConsent(farm.id, enabled)
      setFarms((current) => current.map((f) => f.id === farm.id ? { ...f, image_consent: enabled } : f))
    } catch (e) { setError(e.message) } finally {
      setBusy((v) => ({ ...v, [`farm-${farm.id}`]: false }))
    }
  }

  async function updateIncident(alert, action) {
    try {
      if (action === 'ack') await api.ack(alert.id)
      else await api.resolve(alert.id)
      await load()
    } catch (e) { setError(e.message) }
  }

  return (
    <>
      <h1>Pilot Operations</h1>
      <p className="sub">Local demo controls for device check-ins, incident follow-up, consent, and observed wildlife activity.</p>
      {error && <div className="banner error" role="alert">{error}</div>}

      <div className="grid g4">
        <div className="card stat"><b>{stats ? `${stats.devices_online}/${stats.devices_total}` : '—'}</b><span>demo cameras online</span></div>
        <div className="card stat"><b>{stats?.unresolved_incidents ?? '—'}</b><span>open / acknowledged incidents</span></div>
        <div className="card stat"><b>{risk?.total_alerts ?? '—'}</b><span>alerts · last 30 days</span></div>
        <div className="card stat"><b>{risk?.total_sightings ?? '—'}</b><span>farmer sightings · last 30 days</span></div>
      </div>

      <DeterrentPanel meta={meta} />

      <div className="grid g2" style={{ marginTop: 16 }}>
        <section className="card">
          <h2>Camera health</h2>
          <p className="small muted">Demo devices only. Heartbeat actions simulate a camera check-in; no physical camera is connected.</p>
          {devices.map((d) => (
            <div className="alert-item" key={d.id}>
              <span className={`dot ${d.status === 'online' ? 'GREEN' : 'RED'}`} />
              <div><b>{d.name}</b><div className="small muted">{d.farm_name} · {d.status} · battery {d.battery_percent ?? '—'}% · signal {d.signal_percent ?? '—'}%</div>
                <div className="small muted">Last check-in: {when(d.last_seen) || 'never'}</div></div>
              <div>
                <button className="btn small ghost" disabled={busy[`device-${d.id}`]} onClick={() => heartbeat(d)}>
                  {busy[`device-${d.id}`] ? 'Updating…' : 'Simulate heartbeat'}
                </button>
                {d.firmware === 'demo' && <label className="small">
                  <input type="checkbox" checked={Boolean(d.deterrents_enabled)} disabled={busy[`device-${d.id}`]}
                    onChange={(e) => setDeterrents(d, e.target.checked)} />
                  Enable deterrent simulator for {d.farm_name}
                </label>}
              </div>
            </div>
          ))}
        </section>

        <section className="card">
          <h2>Image consent</h2>
          <p className="small muted">
            Images are retained only when both server storage is enabled and that farm has opted in.
            Server storage is currently {meta.image_storage_enabled ? 'enabled' : 'disabled'}.
          </p>
          {farms.map((farm) => (
            <label className="alert-item consent-item" key={farm.id}>
              <span><b>{farm.name}</b><div className="small muted">Use this farm’s images for expert review</div></span>
              <input type="checkbox" checked={Boolean(farm.image_consent)} disabled={busy[`farm-${farm.id}`]}
                onChange={(e) => consent(farm, e.target.checked)} />
            </label>
          ))}
        </section>
      </div>

      <div className="grid g2" style={{ marginTop: 16 }}>
        <section className="card">
          <h2>Incident follow-up</h2>
          <p className="small muted">Acknowledge an alert when someone responds; resolve it when the incident is over.</p>
          {alerts.filter((a) => a.status !== 'resolved').length === 0 && <p className="muted">No open incidents.</p>}
          {alerts.filter((a) => a.status !== 'resolved').map((a) => (
            <div className="alert-item" key={a.id}>
              <div>
                <Pill colour={a.colour} /> <b>{meta.species_names[a.species]?.en ?? a.species}</b>
                <div className="small muted">{a.farm_name} · {when(a.created_at)} · {a.status}</div>
                {a.uncertain ? <div className="small" role="status">Model marked this prediction uncertain; verify in the field.</div> : null}
              </div>
              <div className="row">
                {!a.acknowledged_at && <button className="btn small ghost" onClick={() => updateIncident(a, 'ack')}>Acknowledge</button>}
                <button className="btn small" onClick={() => updateIncident(a, 'resolve')}>Resolve</button>
              </div>
            </div>
          ))}
        </section>

        <section className="card">
          <h2>Observed activity · last 30 days</h2>
          <p className="small muted">{risk?.basis ?? 'Loading observed activity…'}</p>
          {risk?.by_farm.map((f) => (
            <div className="alert-item" key={f.farm_id}>
              <div><b>{f.farm_name}</b><div className="small muted">{f.alert_count} alerts · {f.sighting_count} sightings</div></div>
              <b>{f.reported_activity} reports</b>
            </div>
          ))}
          {risk?.by_species.length > 0 && <p className="small">Most reported: {risk.by_species.slice(0, 3).map((s) => `${meta.species_names[s.species]?.en ?? s.species} (${s.count})`).join(' · ')}</p>}
          <h3 style={{ marginTop: 16 }}>Monthly history · 12 months</h3>
          {risk?.monthly_activity.length
            ? <Bars items={risk.monthly_activity.map((m) => ({
              label: m.month, value: m.alerts + m.sightings,
              display: `${m.alerts + m.sightings} (${m.alerts} alerts / ${m.sightings} sightings)`,
            }))} />
            : <p className="small muted">No recorded history to compare yet.</p>}
        </section>
      </div>

      <section className="card" style={{ marginTop: 16 }}>
        <h2>Notification channels</h2>
        <div className="row">
          <span className="pill GREEN">In-app preview active</span>
          <span className={`pill ${meta.live_telegram_enabled ? 'GREEN' : 'YELLOW'}`}>Telegram {meta.live_telegram_enabled ? 'configured' : 'simulated'}</span>
          <span className="pill YELLOW">SMS preview only</span>
          <span className="pill YELLOW">WhatsApp preview only</span>
        </div>
        <p className="small muted">SMS and WhatsApp need provider accounts and credentials before live delivery can be enabled. Failed Telegram sends remain visible in Farmer’s Phone for retry.</p>
      </section>
    </>
  )
}
