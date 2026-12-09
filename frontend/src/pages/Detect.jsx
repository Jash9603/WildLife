import { useRef, useState } from 'react'
import { api } from '../api'
import { BoxedImage, Bars, Pill, ProtectedImage, SpeciesMenu, nice, speak } from '../components/common.jsx'

export default function Detect({ meta, farms, go }) {
  const [farmId, setFarmId] = useState(farms[0]?.id ?? 1)
  const [preview, setPreview] = useState(null)
  const [res, setRes] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [over, setOver] = useState(false)
  const [fb, setFb] = useState(null) // feedback state: null | 'picking' | {status, reason}
  const input = useRef()
  const farm = farms.find((f) => f.id === Number(farmId))

  async function run(file) {
    if (!file || busy) return
    setErr(null); setRes(null); setFb(null); setBusy(true)
    setPreview(URL.createObjectURL(file))
    try { setRes(await api.predict(file, farmId)) } catch (e) { setErr(e.message) }
    setBusy(false)
  }

  async function sendFeedback(verdict, species) {
    const r = await api.feedback(res.alert.id, verdict, species)
    setFb(r)
  }

  return (
    <>
      <h1>Live Detect</h1>
      <p className="sub">Simulates a farm camera: drop a photo (try a night / infrared / blurry one too). The model names the animal, rates the danger, draws where it looked, and writes the alert in the farmer's language.</p>

      <div className="row" style={{ marginBottom: 14 }}>
        <label>Camera at: <select value={farmId} disabled={busy} onChange={(e) => { setFarmId(e.target.value); setRes(null) }}>
          {farms.map((f) => <option key={f.id} value={f.id}>{f.name} — {meta.languages[f.language]}</option>)}
        </select></label>
      </div>

      <div className={`drop ${over ? 'over' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setOver(true) }} onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); run(e.dataTransfer.files[0]) }}>
        <p style={{ margin: '0 0 10px' }}>Drag an image here, or</p>
        <button className="btn" onClick={() => input.current.click()}>Choose a photo</button>
        <input ref={input} type="file" accept="image/*" hidden onChange={(e) => run(e.target.files[0])} />
      </div>

      {busy && <p className="muted">Analysing…</p>}
      {err && <div className="banner error" style={{ marginTop: 14 }}>{err}</div>}

      {res && (
        <div className="result-wrap" style={{ marginTop: 18 }}>
          <div className="card">
            <h3>{res.alert ? 'Grad-CAM box: where the model looked' : 'Your photo'}</h3>
            {res.alert ? <BoxedImage file={res.alert.heatmap_file} box={res.box} /> : <img src={preview} alt="" style={{ width: '100%', borderRadius: 12 }} />}
            {res.alert && <details style={{ marginTop: 10 }}><summary className="small muted">Show original</summary><ProtectedImage file={res.alert.image_file} alt="" style={{ width: '100%', borderRadius: 12, marginTop: 8 }} /></details>}
          </div>

          <div className="card">
            {res.uncertain && <div className="banner warn" role="status"><b>Uncertain prediction — verify before acting.</b><div>{res.uncertainty_reason} The alert tier is not reduced.</div></div>}
            <div className="row" style={{ gap: 18, alignItems: 'center' }}>
              <div className={`bigcircle ${res.colour}`}>{res.colour}</div>
              <div>
                <h2 style={{ margin: 0 }}>{meta.species_names[res.species].en} <span className="muted">· {res.species_local}</span></h2>
                <div className="muted">{(res.confidence * 100).toFixed(0)}% sure{res.top1_species !== res.species && ` · most likely single class: ${nice(res.top1_species)}`}</div>
                <div className="small" style={{ marginTop: 6 }}><b>Response:</b> {res.response}</div>
              </div>
            </div>

            {res.message ? (
              <div className="banner warn" style={{ marginTop: 14 }}>
                <b>Message to {farm?.owner} ({meta.languages[farm?.language]}):</b>
                <div style={{ fontSize: 17, margin: '6px 0' }}>{res.message}</div>
                <button className="btn small ghost" onClick={() => speak(res.message, meta.voice_locale[farm.language]) || alert('Voice not supported in this browser')}>🔊 Play voice note</button>
              </div>
            ) : <div className="banner ok" style={{ marginTop: 14 }}>No wildlife alert sent.</div>}

            {res.deterrent && (
              <section className="banner" style={{ marginTop: 14 }} aria-label="Deterrent recommendation">
                <b>Deterrent recommendation</b>
                <p>{res.deterrent.reason}</p>
                {res.deterrent.id && <button className="btn small ghost" onClick={() => go('operations')}>
                  Review simulation in Pilot Operations
                </button>}
              </section>
            )}

            <h3 style={{ marginTop: 16 }}>Tier scores (summed probability)</h3>
            <Bars max={1} items={Object.entries(res.tier_scores).map(([k, v]) => ({ label: k, value: v, display: `${(v * 100).toFixed(0)}%`, colour: `var(--${k})` }))} />
            <h3 style={{ marginTop: 16 }}>Top guesses</h3>
            <Bars max={1} items={res.top5.map((t) => ({ label: nice(t.species), value: t.prob, display: `${(t.prob * 100).toFixed(0)}%` }))} />

            {res.alert && (
              <div style={{ marginTop: 16, borderTop: '1px solid var(--line)', paddingTop: 14 }}>
                <h3>Tap-to-Teach — was this right?</h3>
                {!fb && <div className="row">
                  <button className="btn" onClick={() => sendFeedback('correct')}>✅ Correct</button>
                  <button className="btn red" onClick={() => setFb('picking')}>❌ Wrong</button>
                </div>}
                {fb === 'picking' && <><div className="small muted">What was it really?</div><SpeciesMenu meta={meta} exclude={res.species} onPick={(s) => sendFeedback('wrong', s)} /></>}
                {fb?.status && <div className={`banner ${fb.status === 'accepted' ? 'ok' : 'warn'}`}>
                  <b>{fb.status === 'accepted' ? 'Thank you — saved to teach the model.' : 'Saved — held for expert review.'}</b>
                  <div className="small">{fb.reason}</div></div>}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  )
}
