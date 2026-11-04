import { useEffect, useState } from 'react'
import { api } from '../api'
import { Bars, nice, when } from '../components/common.jsx'

const TIER_COLOUR = { 0: 'var(--GREEN)', 1: 'var(--YELLOW)', 2: 'var(--ORANGE)', 3: 'var(--RED)' }

export default function Circle({ meta, farms }) {
  const [circles, setCircles] = useState([])
  const [cid, setCid] = useState(null)
  const [sum, setSum] = useState(null)
  const [sightings, setSightings] = useState([])
  const [form, setForm] = useState({ farm: farms[0]?.id ?? 1, species: 'snake', note: '' })
  const [msg, setMsg] = useState(null)

  useEffect(() => { api.circles().then((c) => { setCircles(c); setCid(c[0]?.id) }) }, [])
  const load = () => { if (cid) api.summary(cid).then(setSum); api.sightings().then(setSightings) }
  useEffect(load, [cid])

  const members = farms.filter((f) => f.circle_id === cid)
  const lats = members.map((m) => m.lat), lons = members.map((m) => m.lon)
  const pos = (f) => {
    const span = (arr) => Math.max(0.004, Math.max(...arr) - Math.min(...arr))
    return { left: `${12 + ((f.lon - Math.min(...lons)) / span(lons)) * 76}%`, top: `${88 - ((f.lat - Math.min(...lats)) / span(lats)) * 76}%` }
  }

  async function post() {
    await api.postSighting(form.farm, form.species, form.note)
    setMsg('Sighting shared with the circle.'); setForm({ ...form, note: '' }); load()
  }

  return (
    <>
      <h1>Village Alert Circle</h1>
      <p className="sub">Wildlife ignores farm boundaries. RED alerts from any farm are pushed to every neighbour automatically; sightings from farmers without a camera feed the same map.</p>

      <div className="row" style={{ marginBottom: 16 }}>
        <label>Circle: <select value={cid ?? ''} onChange={(e) => setCid(Number(e.target.value))}>
          {circles.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.members} farms)</option>)}
        </select></label>
      </div>

      <div className="grid g2">
        <div className="card">
          <h2>Hotspot map (last 7 days)</h2>
          <div className="map">
            {sum && members.length > 0 && sum.by_farm.map((f) => {
              const size = 22 + Math.min(f.n, 12) * 6
              return (
                <div key={f.id} className="farm" style={pos(f)}>
                  <i style={{ width: size, height: size, background: TIER_COLOUR[f.max_tier ?? 0] }} />
                  {f.name}<br /><b>{f.n}</b> alerts
                </div>
              )
            })}
          </div>
          <p className="small muted">Bigger circle = more alerts. Colour = most serious tier seen. Positions are the farms' sample coordinates.</p>
        </div>
        <div className="card">
          <h2>Weekly hotspot summary</h2>
          {sum?.by_species.length ? (
            <>
              <Bars items={sum.by_species.map((s) => ({ label: meta.species_names[s.species].en, value: s.n, colour: TIER_COLOUR[s.tier] }))} />
              <p style={{ marginBottom: 0 }}>Busiest hour: <b>{sum.peak_hour_utc != null ? `${String(sum.peak_hour_utc).padStart(2, '0')}:00 UTC` : '—'}</b></p>
            </>
          ) : <p className="muted">No alerts in this circle yet.</p>}
        </div>
      </div>

      <div className="grid g2" style={{ marginTop: 16 }}>
        <div className="card">
          <h2>Post a manual sighting</h2>
          <div className="grid" style={{ gap: 10 }}>
            <select value={form.farm} onChange={(e) => setForm({ ...form, farm: e.target.value })}>{farms.map((f) => <option key={f.id} value={f.id}>{f.owner} — {f.name}</option>)}</select>
            <select value={form.species} onChange={(e) => setForm({ ...form, species: e.target.value })}>
              {meta.classes.filter((c) => !['nothing', 'person'].includes(c)).map((c) => <option key={c} value={c}>{meta.species_names[c].en}</option>)}
            </select>
            <input type="text" placeholder="Note (optional) e.g. near the water tank" value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
            <button className="btn" onClick={post}>Share with circle</button>
            {msg && <div className="banner ok" style={{ margin: 0 }}>{msg}</div>}
          </div>
        </div>
        <div className="card">
          <h2>Recent sightings</h2>
          {sightings.length === 0 && <p className="muted">None yet.</p>}
          <div className="scroll"><table><tbody>
            {sightings.slice(0, 8).map((s) => <tr key={s.id}><td>{meta.species_names[s.species].en}</td><td>{s.farm_name}</td><td className="muted">{s.note}</td><td className="muted">{when(s.created_at)}</td></tr>)}
          </tbody></table></div>
        </div>
      </div>
    </>
  )
}
