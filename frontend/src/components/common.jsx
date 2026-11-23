import { fileUrl } from '../api'

export const Pill = ({ colour }) => <span className={`pill ${colour}`}>{colour}</span>

export const nice = (s) => (s ? s.replace(/_/g, ' / ').replace(/^\w/, (c) => c.toUpperCase()) : '')

export const when = (iso) => {
  if (!iso) return ''
  const d = new Date(iso.endsWith('Z') || iso.includes('+') ? iso : iso + 'Z')
  return d.toLocaleString([], { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function Bars({ items, max, colour }) {
  const m = max ?? Math.max(1, ...items.map((i) => i.value))
  return (
    <div className="bars">
      {items.map((i) => (
        <div className="bar" key={i.label}>
          <span>{i.label}</span>
          <div className="track"><div className="fill" style={{ width: `${(i.value / m) * 100}%`, background: i.colour ?? colour }} /></div>
          <b>{i.display ?? i.value}</b>
        </div>
      ))}
    </div>
  )
}

/** Image with the Grad-CAM box drawn over it (box = [x0,y0,x1,y1] as 0..1 fractions). */
export function BoxedImage({ file, box, alt = '' }) {
  const b = typeof box === 'string' ? JSON.parse(box || 'null') : box
  return (
    <span className="imgbox">
      <ProtectedImage file={file} alt={alt} />
      {b && <span className="box" style={{ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%` }} />}
    </span>
  )
}

export function ProtectedImage({ file, url, ...props }) {
  if (!file && !url) return <span className="muted small">Image not retained</span>
  return <img src={url || fileUrl(file)} {...props} />
}

/** Speak the alert in the farmer's language using the browser's built-in voices (no cost, works offline on most phones). */
export function speak(text, locale) {
  if (!('speechSynthesis' in window)) return false
  const u = new SpeechSynthesisUtterance(text)
  u.lang = locale
  window.speechSynthesis.cancel()
  window.speechSynthesis.speak(u)
  return true
}

export function SpeciesMenu({ meta, onPick, exclude }) {
  const options = meta.classes.filter((c) => c !== exclude)
  return (
    <div className="species-menu">
      {options.map((c) => <button key={c} onClick={() => onPick(c)}>{meta.species_names[c].en}</button>)}
      <button onClick={() => onPick('other')}>❓ Other</button>
    </div>
  )
}
