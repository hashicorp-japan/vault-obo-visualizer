import { useEffect, useState } from 'react'
import { api } from '../api.js'

function rarSummary(oauthRs) {
  const ad = oauthRs?.authorization_details
  if (!ad || ad.length === 0) return null
  return ad.map((d) => d.path).join(', ')
}

// Presentational: renders the audit rows for the current run.
export function AuditTable({ entries, polling }) {
  const rows = (entries || []).filter((e) => e.type === 'response')
  return (
    <section className="panel audit">
      <h2>
        Vault Audit ログ
        {polling && <span className="live">● LIVE</span>}
        <span className="count">{rows.length}</span>
      </h2>
      <p className="muted">
        Vault が記録した監査ログ。ネイティブ提示行（<b>OAuth RS</b>）は issuer / audience / RAR を保持します。
        トークンは HMAC 化、secret 値は記録されません。
      </p>
      {rows.length === 0 ? (
        <p className="muted">（この実行の監査エントリはまだありません）</p>
      ) : (
        <table className="audit-table">
          <thead>
            <tr><th>op</th><th>path</th><th>allowed</th><th>OAuth RS / RAR</th></tr>
          </thead>
          <tbody>
            {rows.map((e, i) => {
              const rar = rarSummary(e.oauth_rs)
              return (
                <tr key={i} className={e.oauth_rs ? 'obo-row' : ''}>
                  <td>{e.operation || '-'}</td>
                  <td className="mono">{e.path || '-'}</td>
                  <td className={e.allowed === false ? 'no' : 'ok'}>
                    {e.allowed === true ? '✓' : e.allowed === false ? '✗' : '-'}
                  </td>
                  <td className="mono">
                    {e.oauth_rs
                      ? <>iss={e.oauth_rs.issuer} · aud={String(e.oauth_rs.audience)}{rar ? <> · RAR=[{rar}]</> : null}</>
                      : (e.display_name || '-')}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      )}
    </section>
  )
}

// Container: polls the audit tail for entries produced after `baseline`.
export default function AuditPanel({ baseline }) {
  const [entries, setEntries] = useState([])
  const [polling, setPolling] = useState(false)

  useEffect(() => {
    if (baseline === undefined || baseline === null) return undefined
    let cancelled = false
    setEntries([])
    setPolling(true)

    const tick = async () => {
      try {
        const r = await api.auditTail({ offset: baseline })
        if (!cancelled) setEntries(r.data?.entries || [])
      } catch {
        /* ignore transient errors during polling */
      }
    }

    // Poll continuously so entries keep appearing as the user advances steps.
    const id = setInterval(tick, 1500)
    tick()
    return () => {
      cancelled = true
      clearInterval(id)
    }
  }, [baseline])

  return <AuditTable entries={entries} polling={polling} />
}
