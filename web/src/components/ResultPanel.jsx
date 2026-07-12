// Shows what Vault actually returned on ALLOW: real dynamic PostgreSQL
// credentials (database secrets engine) or a real KV secret. On DENY/ERROR,
// shows the block reason and that no material was issued.

function DbCreds({ dc, path }) {
  const rows = [
    ['username', dc.username],
    ['password', dc.password],
    ['lease_id', dc.lease_id],
    ['lease_duration', dc.lease_duration != null ? `${dc.lease_duration}s（自動失効）` : null],
    ['engine', dc.engine],
  ].filter(([, v]) => v != null && v !== '')
  return (
    <div className="secret-box">
      <div className="secret-head">🐘 動的DB資格情報（Vault が発行） <code>{path}</code></div>
      <table className="secret-table">
        <tbody>
          {rows.map(([k, v]) => (
            <tr key={k}><td className="k">{k}</td><td className="v">{String(v)}</td></tr>
          ))}
        </tbody>
      </table>
      <p className="muted">この資格情報は PostgreSQL で実際に有効。短命 TTL で自動失効し、失効時に DB ロールも削除されます。</p>
    </div>
  )
}

function KvSecret({ secret, path }) {
  return (
    <div className="secret-box">
      <div className="secret-head">🔓 KV シークレット（Vault から取得） <code>{path}</code></div>
      <table className="secret-table">
        <tbody>
          {Object.entries(secret).map(([k, v]) => (
            <tr key={k}><td className="k">{k}</td><td className="v">{String(v)}</td></tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function ResultPanel({ broker }) {
  if (!broker) return null
  const { decision, result = {}, path } = broker

  if (decision === 'allow' && result.kind === 'db' && result.db_creds) {
    return (
      <section className="panel result">
        <h2>結果</h2>
        <DbCreds dc={result.db_creds} path={path} />
      </section>
    )
  }
  if (decision === 'allow' && result.kind === 'kv' && result.secret) {
    return (
      <section className="panel result">
        <h2>結果</h2>
        <KvSecret secret={result.secret} path={path} />
      </section>
    )
  }

  return (
    <section className="panel result">
      <h2>結果</h2>
      <div className={`blocked-box ${decision === 'error' ? 'error' : 'deny'}`}>
        <div className="blocked-head">{decision === 'error' ? '⚠ エラー' : '⛔ アクセス拒否（403）'}</div>
        <p>{broker.reason}</p>
        <p className="muted">資格情報・シークレットは発行されませんでした。</p>
      </div>
    </section>
  )
}
