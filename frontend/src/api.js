// Thin wrapper around the FastAPI backend. All calls go through the Vite proxy (/api, /files).
async function req(path, opts = {}) {
  const r = await fetch(`/api${path}`, opts)
  if (!r.ok) {
    let msg = r.statusText
    try { msg = (await r.json()).detail || msg } catch { /* not JSON */ }
    const error = new Error(msg)
    error.status = r.status
    throw error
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
  resolve: (id) => req(`/alerts/${id}/resolve`, { method: 'POST' }),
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
  retryOutbox: (id) => req(`/outbox/${id}/retry`, { method: 'POST' }),
  summary: (circleId, days = 7) => req(`/circles/${circleId}/summary?days=${days}`),
  devices: () => req('/devices'),
  setDeterrentsEnabled: (id, enabled) =>
    req(`/devices/${id}/deterrents`, { ...json({ enabled }), method: 'PUT' }),
  deterrents: () => req('/deterrents'),
  decideDeterrent: (id, action, confirmed_clear) =>
    req(`/deterrents/${id}/decision`, json({ action, confirmed_clear })),
  heartbeat: (id, battery_percent, signal_percent) => req(`/devices/${id}/heartbeat`, json({ battery_percent, signal_percent })),
  setImageConsent: (farmId, enabled) => req(`/farms/${farmId}/image-consent`, {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ enabled }),
  }),
  risk: (circleId, days = 30) => req(`/risk?${circleId ? `circle_id=${circleId}&` : ''}days=${days}`),
  sightings: () => req('/sightings'),
  postSighting: (farmId, species, note, clientId) => {
    const fd = new FormData()
    fd.append('farm_id', farmId)
    fd.append('species', species)
    fd.append('note', note)
    if (clientId) fd.append('client_id', clientId)
    return req('/sightings', { method: 'POST', body: fd })
  },
}

export const fileUrl = (name) => (name ? `/files/${name}` : null)
