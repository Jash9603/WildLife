import { useEffect, useState } from 'react'
import { api } from '../api'
import { Bars, nice } from '../components/common.jsx'

const pct = (v, d = 1) => (v == null ? '—' : `${(v * 100).toFixed(d)}%`)

function Curve({ runs }) {
  // accuracy (y) vs number of taps (x), one line per run
  const W = 520, H = 180, pad = 30
  const all = Object.values(runs).flat()
  const xs = [...new Set(all.map((r) => r.n_taps))]
  const ys = all.map((r) => r.accuracy)
  const lo = Math.min(...ys) - 0.02, hi = Math.max(...ys) + 0.02
  const X = (n) => pad + (xs.indexOf(n) / (xs.length - 1)) * (W - 2 * pad)
  const Y = (a) => H - pad - ((a - lo) / (hi - lo)) * (H - 2 * pad)
  const cols = ['#1f6b46', '#d93a3a']
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="curve">
      {xs.map((n) => <text key={n} x={X(n)} y={H - 8} fontSize="11" textAnchor="middle" fill="#6b7a70">{n}</text>)}
      <text x={W / 2} y={H} fontSize="10" textAnchor="middle" fill="#6b7a70" />
      {Object.entries(runs).map(([k, pts], i) => (
        <g key={k}>
          <polyline fill="none" stroke={cols[i]} strokeWidth="2.5" points={pts.map((p) => `${X(p.n_taps)},${Y(p.accuracy)}`).join(' ')} />
          {pts.map((p) => <g key={p.n_taps}><circle cx={X(p.n_taps)} cy={Y(p.accuracy)} r="4" fill={cols[i]} /><text x={X(p.n_taps)} y={Y(p.accuracy) - 8} fontSize="10" textAnchor="middle" fill={cols[i]}>{(p.accuracy * 100).toFixed(1)}</text></g>)}
        </g>
      ))}
      <text x={pad} y={14} fontSize="11" fill={cols[0]}>● clean taps</text>
      <text x={pad + 90} y={14} fontSize="11" fill={cols[1]}>● 10% wrong taps</text>
    </svg>
  )
}

export default function ModelLab({ meta }) {
  const [rep, setRep] = useState(null)
  useEffect(() => { api.reports().then(setRep) }, [])
  if (!rep) return <p className="muted">Loading…</p>
  const { benchmark, data_report: data, thresholds: th, edge_and_explain: edge, tap_to_teach_experiment: tap } = rep

  return (
    <>
      <h1>Model Lab</h1>
      <p className="sub">The evidence behind the system: how the data was cleaned, which model won and why, how alert thresholds were set, how small it gets on a cheap device, and what the model looks at.</p>

      {data && (
        <div className="card">
          <h2>1 · Data audit</h2>
          <p className="small muted">Duplicates inflate scores when the same picture lands in both train and test. All numbers are counted <b>before</b> splitting.</p>
          <div className="scroll"><table>
            <thead><tr><th>Class</th><th>Collected</th><th>Duplicates removed</th><th>Kept</th><th>Train (after augment)</th><th>Test</th></tr></thead>
            <tbody>{meta.classes.map((c) => (
              <tr key={c}><td>{nice(c)}</td><td>{data.collected[c]}</td><td>{data.duplicates_removed[c] ?? 0}{data.label_conflicts_removed[c] ? ` (+${data.label_conflicts_removed[c]} conflicts)` : ''}</td>
                <td>{data.after_cap[c]}</td><td>{data.final_train[c]}{data.augmented_added[c] ? <span className="muted"> (+{data.augmented_added[c]} synthetic)</span> : ''}</td><td>{data.split_counts.test[c]}</td></tr>
            ))}</tbody></table></div>
        </div>
      )}

      {benchmark && (
        <div className="card" style={{ marginTop: 16 }}>
          <h2>2 · Model benchmark <span className="muted small">(same data, same recipe)</span></h2>
          <div className="scroll"><table>
            <thead><tr><th>Model</th><th>Role</th><th>Test acc</th><th>Test macro-F1</th><th>Field-condition acc</th><th>Field macro-F1</th><th>CPU ms/img</th><th>Size MB</th></tr></thead>
            <tbody>{Object.values(benchmark).map((b) => (
              <tr key={b.model} className={b.model === meta.model ? 'best' : ''}><td>{b.model}{b.model === meta.model && ' ⭐ deployed'}</td><td>{b.role}</td>
                <td>{pct(b.test.accuracy)}</td><td>{pct(b.test.macro_f1)}</td><td>{pct(b.test_field.accuracy)}</td><td>{pct(b.test_field.macro_f1)}</td><td>{b.cpu_latency_ms}</td><td>{b.size_mb_fp32}</td></tr>
            ))}</tbody></table></div>
          <p className="small muted">"Field-condition" = the same test photos turned into night, infrared, blur, fog, rain and low-res versions.</p>
        </div>
      )}

      {th && (
        <div className="card" style={{ marginTop: 16 }}>
          <h2>3 · Cost-sensitive alert rule</h2>
          <p className="small muted">Missing a leopard is worse than a false alarm about a hare, so each tier has its own trigger level, tuned to hit a recall target on validation data.</p>
          <div className="scroll"><table>
            <thead><tr><th>Test set</th><th>Rule</th><th>Tier-3 recall</th><th>Tier-2 recall</th><th>Tier-1 recall</th><th>False-alarm rate</th><th>≈ false alarms / night</th></tr></thead>
            <tbody>{['test', 'test_field'].flatMap((s) => ['tuned', 'naive_0.5'].map((r) => {
              const m = th[s][r]
              return <tr key={s + r} className={r === 'tuned' ? 'best' : ''}><td>{s}</td><td>{r === 'tuned' ? 'Tuned thresholds' : 'Plain 0.5 rule'}</td><td>{pct(m.tier3_recall)}</td><td>{pct(m.tier2_recall)}</td><td>{pct(m.tier1_recall)}</td><td>{pct(m.false_alarm_rate_harmless)}</td><td>{m.false_alarms_per_night.toFixed(1)}</td></tr>
            }))}</tbody></table></div>
          <p className="small muted">Thresholds — RED ≥ {th.thresholds['3']}, ORANGE ≥ {th.thresholds['2']}, YELLOW ≥ {th.thresholds['1']}. Night estimate assumes 50 harmless camera triggers per night.</p>
        </div>
      )}

      {edge && (
        <div className="grid g2" style={{ marginTop: 16 }}>
          <div className="card">
            <h2>4 · Edge deployment (ONNX)</h2>
            <table><thead><tr><th>Format</th><th>Size</th><th>CPU ms/img</th><th>Field acc*</th></tr></thead>
              <tbody>{Object.entries(edge.edge).map(([k, v]) => <tr key={k}><td>{k}</td><td>{v.size_mb} MB</td><td>{v.ms_per_image_cpu}</td><td>{pct(v.field_test_accuracy_400_sample)}</td></tr>)}</tbody></table>
            <p className="small muted">*400-image sample. INT8 shrinks the model ~4× for Raspberry Pi class devices.</p>
          </div>
          <div className="card">
            <h2>5 · Is the model looking at the animal?</h2>
            <p className="small muted">Share of Grad-CAM heat inside the central region of the frame (higher = more focused on the subject).</p>
            <Bars max={1} items={Object.entries(edge.gradcam_centre_mass).map(([k, v]) => ({ label: nice(k), value: v, display: v.toFixed(2) }))} />
          </div>
        </div>
      )}

      {tap && (
        <div className="card" style={{ marginTop: 16 }}>
          <h2>6 · Tap-to-Teach: accuracy on farm-style photos vs. number of taps</h2>
          <Curve runs={tap.runs} />
          <p className="small muted">Simulation: farmer taps fine-tune the model, scored on unseen field-condition test photos.</p>
        </div>
      )}

      <div className="card gallery" style={{ marginTop: 16 }}>
        <h2>Grad-CAM gallery</h2>
        <p className="small muted">Left: photo · right: what the model focused on (red = most important).</p>
        <img src="/api/reports/gradcam" alt="" onError={(e) => (e.target.style.display = 'none')} />
      </div>
    </>
  )
}
