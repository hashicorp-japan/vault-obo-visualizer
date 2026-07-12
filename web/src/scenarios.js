// Native Vault OAuth RS model:  permitted = subject baseline ∩ agent ceiling ∩ RAR
// (decided by Vault itself; the broker presents the OBO/RAR token as X-Vault-Token).

export const AGENT = 'credit-agent'

export const HUMANS = [
  { value: 'rm-alice', label: 'RM Alice — 与信担当フル（DB creds + KV credit/*）' },
  { value: 'rm-carol', label: 'RM Carol — 照会のみ（KV scoring-api のみ）' },
]

// Friendly, person-like display for the human principals (used in the flow diagram).
export const HUMAN_DISPLAY = {
  'rm-alice': { name: 'Alice', role: '与信担当RM' },
  'rm-carol': { name: 'Carol', role: '照会担当RM' },
}
export function humanDisplay(id) {
  return HUMAN_DISPLAY[id] || { name: id || '人間', role: '人間 / subject' }
}

export const RESOURCES = [
  { value: 'database/creds/credit-reader', kind: 'db',
    label: 'DB動的資格情報（credit-reader）', short: 'database/creds/credit-reader' },
  { value: 'secret/data/credit/scoring-api', kind: 'kv',
    label: 'KV: スコアリングAPIキー', short: 'secret/data/credit/scoring-api' },
  { value: 'secret/data/credit/internal', kind: 'kv',
    label: 'KV: 内部メモ (outside the agent ceiling)', short: 'secret/data/credit/internal' },
]

export function resourceKind(path) {
  const r = RESOURCES.find((x) => x.value === path)
  if (r) return r.kind
  return path && path.startsWith('database/creds/') ? 'db' : 'kv'
}

// Preset scenarios — mirror config/scenarios.json and server/tests.
export const PRESETS = [
  { id: 'S1', label: 'S1 OBO: alice → DB creds', mode: 'obo', human: 'rm-alice',
    path: 'database/creds/credit-reader', rar: ['database/creds/credit-reader'],
    expect: 'allow', note: 'subject✓ ceiling✓ RAR✓ → Vault が動的DB資格情報を発行（200）' },
  { id: 'S2', label: 'S2 OBO: alice → internal (outside ceiling)', mode: 'obo', human: 'rm-alice',
    path: 'secret/data/credit/internal', rar: ['secret/data/credit/internal'],
    expect: 'deny', note: 'alice は読めるが outside the agent ceiling → 拒否（403）' },
  { id: 'S3', label: 'S3 OBO: alice → scoring (outside RAR)', mode: 'obo', human: 'rm-alice',
    path: 'secret/data/credit/scoring-api', rar: ['database/creds/credit-reader'],
    expect: 'deny', note: 'この要求の RAR は DB のみ → outside the request RAR で拒否（403）' },
  { id: 'S4', label: 'S4 OBO: carol → DB creds', mode: 'obo', human: 'rm-carol',
    path: 'database/creds/credit-reader', rar: ['database/creds/credit-reader'],
    expect: 'deny', note: 'carol は DB creds の権限なし（human-limited）→ 拒否（403）' },
  { id: 'S5', label: 'S5 OBO: alice → scoring (RAR内)', mode: 'obo', human: 'rm-alice',
    path: 'secret/data/credit/scoring-api', rar: ['secret/data/credit/scoring-api'],
    expect: 'allow', note: 'subject✓ ceiling✓ RAR✓ → Vault が実KVシークレットを返す（200）' },
  { id: 'direct', label: '直接: agent単独 → DB creds', mode: 'direct', human: null,
    path: 'database/creds/credit-reader', rar: ['database/creds/credit-reader'],
    expect: 'deny', note: 'credit-agent 単独（act 無し）は baseline なし → 拒否（403）。委任が必要' },
]
