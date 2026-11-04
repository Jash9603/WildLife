import { useEffect, useState } from 'react'
import { api, fileUrl } from '../api'
import { SpeciesMenu, speak, when } from '../components/common.jsx'

/** What the farmer actually sees: a WhatsApp/Telegram-style chat with colour circle, photo, text, voice and two big buttons. */
export default function Phone({ meta, farms }) {
  const [farmId, setFarmId] = useState(farms[0]?.id ?? 1)
  const [msgs, setMsgs] = useState([])
  const [tapped, setTapped] = useState({})
  const [picking, setPicking] = useState(null)
  const farm = farms.find((f) => f.id === Number(farmId))

  const load = () => api.outbox(`farm_id=${farmId}&limit=30`).then(setMsgs)
  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t) }, [farmId])

  async function tap(m, verdict, species) {
    const r = await api.feedback(m.alert_id, verdict, species)
    setTapped((t) => ({ ...t, [m.id]: r }))
    setPicking(null)
  }

  return (
    <>
      <h1>Farmer's Phone</h1>
      <p className="sub">Exactly what the farmer receives — in their language, as a message on WhatsApp / Telegram (or SMS). Own alerts come with two big buttons; neighbours' RED alerts arrive through the Village Circle.</p>
      <div className="row" style={{ marginBottom: 16 }}>
        <label>Phone of: <select value={farmId} onChange={(e) => setFarmId(e.target.value)}>
          {farms.map((f) => <option key={f.id} value={f.id}>{f.owner} — {f.name}</option>)}
        </select></label>
      </div>

      <div className="phone">
        <div className="head"><span style={{ fontSize: 30 }}>🛡️</span><div><b>WildGuard Bot</b><small>{farm?.name} · {meta.languages[farm?.language]}</small></div></div>
        <div className="chat">
          {msgs.length === 0 && <div className="msg">No messages yet. Use <b>Live Detect</b> to trigger one.</div>}
          {msgs.map((m) => {
            const t = tapped[m.id]
            return (
              <div key={m.id} className={`msg ${m.kind === 'circle' ? 'circle-msg' : ''}`}>
                {m.image_file && <img src={fileUrl(m.image_file)} alt="" />}
                <span className={`circle ${m.colour}`} />
                <b>{m.kind === 'circle' ? 'Village Circle' : m.colour}</b>
                <div style={{ margin: '4px 0' }}>{m.text}</div>
                <button className="btn small ghost" onClick={() => speak(m.text, meta.voice_locale[m.language])}>🔊 Voice note</button>
                {m.kind === 'alert' && m.alert_id && !t && picking !== m.id && (
                  <div className="btns"><button onClick={() => tap(m, 'correct')}>✅ Correct</button><button onClick={() => setPicking(m.id)}>❌ Wrong</button></div>
                )}
                {picking === m.id && <SpeciesMenu meta={meta} onPick={(s) => tap(m, 'wrong', s)} />}
                {t && <div className="small" style={{ marginTop: 6, color: 'var(--brand)' }}>Thanks! {t.status === 'needs_review' ? 'An expert will check this one.' : 'Saved to teach the model.'}</div>}
                <div className="meta"><span>{m.channel}</span><span>{when(m.created_at)}</span></div>
              </div>
            )
          })}
        </div>
      </div>
    </>
  )
}
