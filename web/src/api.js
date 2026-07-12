// API client for the FastAPI broker. CORS is open on the broker (local demo).
const BASE = import.meta.env.VITE_BROKER_URL || 'http://127.0.0.1:8000'

async function post(path, body) {
  const r = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  const data = await r.json().catch(() => ({}))
  return { ok: r.ok, status: r.status, data }
}

async function get(path) {
  const r = await fetch(`${BASE}${path}`)
  const data = await r.json().catch(() => ({}))
  return { ok: r.ok, status: r.status, data }
}

export const api = {
  base: BASE,
  health: () => get('/health'),
  identities: () => get('/idp/identities'),
  issueToken: (subject) => post('/idp/token', { subject }),
  // Atomic native flow: { mode, human, path, rar } -> Vault's verdict + data.
  readSecret: (payload) => post('/broker/read-secret', payload),
  auditTail: ({ limit, offset } = {}) => {
    const q = new URLSearchParams()
    if (limit !== undefined) q.set('limit', String(limit))
    if (offset !== undefined) q.set('offset', String(offset))
    return get(`/vault/audit/tail?${q.toString()}`)
  },
  // --- step session API (drives the GUI flow) ---
  // startSession payload: { mode: 'obo'|'direct', human, path, rar: [paths] }
  startSession: (payload) => post('/broker/session/start', payload),
  stepSession: (sid) => post(`/broker/session/${sid}/step`),
  runRemaining: (sid) => post(`/broker/session/${sid}/run-remaining`),
}
