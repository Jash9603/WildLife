import { useEffect, useState } from 'react'
import { api } from './api'
import Dashboard from './pages/Dashboard.jsx'
import Detect from './pages/Detect.jsx'
import Phone from './pages/Phone.jsx'
import Circle from './pages/Circle.jsx'
import Review from './pages/Review.jsx'
import ModelLab from './pages/ModelLab.jsx'
import Operations from './pages/Operations.jsx'

const PAGES = [
  { id: 'dashboard', label: 'Dashboard', icon: '📊', C: Dashboard },
  { id: 'detect', label: 'Live Detect', icon: '📷', C: Detect },
  { id: 'phone', label: "Farmer's Phone", icon: '📱', C: Phone },
  { id: 'circle', label: 'Village Circle', icon: '🏘️', C: Circle },
  { id: 'review', label: 'Tap-to-Teach', icon: '🧠', C: Review },
  { id: 'lab', label: 'Model Lab', icon: '🔬', C: ModelLab },
  { id: 'operations', label: 'Pilot Operations', icon: '🛰️', C: Operations },
]

export default function App() {
  const [page, setPage] = useState(() => location.hash.slice(1) || 'dashboard')
  const [meta, setMeta] = useState(null)
  const [farms, setFarms] = useState([])
  const [error, setError] = useState(null)
  const [online, setOnline] = useState(navigator.onLine)
  const [installPrompt, setInstallPrompt] = useState(null)

  useEffect(() => {
    Promise.all([api.meta(), api.farms()])
      .then(([m, f]) => { setMeta(m); setFarms(f) })
      .catch((e) => setError(e.message))
  }, [])

  useEffect(() => { location.hash = page }, [page])
  useEffect(() => {
    const updateOnline = () => setOnline(navigator.onLine)
    const captureInstall = (event) => {
      event.preventDefault()
      setInstallPrompt(event)
    }
    window.addEventListener('online', updateOnline)
    window.addEventListener('offline', updateOnline)
    window.addEventListener('beforeinstallprompt', captureInstall)
    return () => {
      window.removeEventListener('online', updateOnline)
      window.removeEventListener('offline', updateOnline)
      window.removeEventListener('beforeinstallprompt', captureInstall)
    }
  }, [])

  const Page = PAGES.find((p) => p.id === page)?.C ?? Dashboard

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand"><span className="logo">🛡️</span><div><b>WildGuard</b><small>Wildlife early warning</small></div></div>
        <nav>
          {PAGES.map((p) => (
            <button key={p.id} className={page === p.id ? 'active' : ''} onClick={() => setPage(p.id)}>
              <span>{p.icon}</span>{p.label}
            </button>
          ))}
        </nav>
        <div className="legend">
          <div><i className="dot RED" /> Tier 3 · human danger</div>
          <div><i className="dot ORANGE" /> Tier 2 · livestock predator</div>
          <div><i className="dot YELLOW" /> Tier 1 · crop raider</div>
          <div><i className="dot GREEN" /> No alert</div>
        </div>
        <div className="demo-note">Demo farms &amp; villages are sample data.</div>
        {installPrompt && <button className="btn small ghost" onClick={async () => {
          await installPrompt.prompt()
          setInstallPrompt(null)
        }}>Install WildGuard</button>}
      </aside>
      <main>
        {!online && <div className="banner warn" role="status">Offline: the app shell remains available. New manual sightings are queued on this device until connection returns.</div>}
        {error && <div className="banner error">Cannot reach the backend: {error}. Start it with <code>uvicorn app.main:app --port 8000</code> in /backend.</div>}
        {meta ? <Page meta={meta} farms={farms} setFarms={setFarms} go={setPage} /> : !error && <p className="muted">Loading…</p>}
      </main>
    </div>
  )
}
