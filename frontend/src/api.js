// Thin wrapper around the FastAPI backend. All calls go through the Vite proxy (/api, /files).
async function req(path, opts = {}) {
  const r = await fetch(`/api${path}`, opts)
  if (!r.ok) {
    let msg = r.statusText
    try { msg = (await r.json()).detail || msg } catch { /* not JSON */ }
    throw new Error(msg)
  }
  return r.json()
}

const json = (body) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const api = {
  meta: () => req('/meta'),
  health: () => req('/health'),
  reports: () => req('/reports'),
  stats: () => req('/stats'),
  farms: () => req('/farms'),
  circles: () => req('/circles'),
  alerts: (params = '') => req(`/alerts?${params}`),
  ack: (id) => req(`/alerts/${id}/ack`, { method: 'POST' }),
  predict: (file, farmId) => {
    const fd = new FormData()
    fd.append('image', file)
    fd.append('farm_id', farmId)
    return req('/predict', { method: 'POST', body: fd })
  },
  feedback: (alertId, verdict, corrected_species) => req(`/alerts/${alertId}/feedback`, json({ verdict, corrected_species })),
  feedbackList: (status = '') => req(`/feedback${status ? `?status=${status}` : ''}`),
  review: (id, decision, final_species) => req(`/feedback/${id}/review`, json({ decision, final_species })),
  outbox: (params = '') => req(`/outbox?${params}`),
  summary: (circleId, days = 7) => req(`/circles/${circleId}/summary?days=${days}`),
  sightings: () => req('/sightings'),
  postSighting: (farmId, species, note) => {
    const fd = new FormData()
    fd.append('farm_id', farmId)
    fd.append('species', species)
    fd.append('note', note)
    return req('/sightings', { method: 'POST', body: fd })
  },
}

export const fileUrl = (name) => (name ? `/files/${name}` : null)
