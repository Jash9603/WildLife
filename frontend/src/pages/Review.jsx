import { useEffect, useState } from 'react'
import { api } from '../api'
import { Pill, ProtectedImage, when } from '../components/common.jsx'

const STATUS_COLOUR = { accepted: 'GREEN', needs_review: 'ORANGE', rejected: 'RED' }

export default function Review({ meta }) {
  const [rows, setRows] = useState([])
  const [filter, setFilter] = useState('needs_review')
  const load = () => api.feedbackList(filter).then(setRows)
  useEffect(() => { load() }, [filter])

  async function decide(r, decision) {
    await api.review(r.id, decision, r.corrected_species !== 'other' ? r.corrected_species : undefined)
    load()
  }

  return (
    <>
      <h1>Tap-to-Teach</h1>
      <p className="sub">Every <b>Correct</b> / <b>Wrong</b> tap becomes a label for review. The associated photo is available only when image storage is enabled. Safety guard: a single tap can never lower a RED (Tier 3) alarm — those taps wait here for an expert. Accepted taps are exported for the next retraining round.</p>
      <div className="row" style={{ marginBottom: 14 }}>
        {['needs_review', 'accepted', 'rejected', ''].map((s) => (
          <button key={s} className={`btn small ${filter === s ? '' : 'ghost'}`} onClick={() => setFilter(s)}>{s || 'all'}</button>
        ))}
      </div>
      <div className="card">
        {rows.length === 0 && <p className="muted">Nothing here.</p>}
        {rows.map((r) => (
          <div className="alert-item" key={r.id}>
            {r.heatmap_file ? <ProtectedImage file={r.heatmap_file} alt="" /> : <div className="muted small">image not stored or removed</div>}
            <div>
              <Pill colour={STATUS_COLOUR[r.status]} /> <b>Model said {meta.species_names[r.predicted_species].en}</b>
              {r.verdict === 'wrong' ? <> → farmer says <b>{r.corrected_species === 'other' ? 'other / unknown' : meta.species_names[r.corrected_species]?.en}</b></> : ' → farmer confirmed'}
              <div className="small muted">{r.farm_name} · {r.reason} · {when(r.created_at)}</div>
            </div>
            {r.status === 'needs_review' && <div className="row">
              <button className="btn small" onClick={() => decide(r, 'accept')}>Accept</button>
              <button className="btn small ghost" onClick={() => decide(r, 'reject')}>Reject</button>
            </div>}
          </div>
        ))}
      </div>
    </>
  )
}
