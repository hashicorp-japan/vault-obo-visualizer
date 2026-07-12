// Shows Vault's authoritative native verdict, then the explanatory
// gate-by-gate breakdown: subject baseline ∩ agent ceiling ∩ RAR.

function GateCard({ title, gate }) {
  if (!gate) return null
  const ok = gate.authorized
  const isRar = gate.kind === 'rar'
  return (
    <div className={`gate ${ok ? 'ok' : 'no'}`}>
      <div className="gate-title">{title}</div>
      {!isRar && <div className="gate-meta">policy: <code>{gate.policy}</code></div>}
      {!isRar && <div className="gate-meta">principal: <code>{gate.principal}</code></div>}
      {isRar ? (
        <div className="gate-meta">
          RAR:
          <ul className="rar-paths">
            {(gate.authorization_details || []).map((ad, i) => (
              <li key={i}><code>{ad.path}</code> [{(ad.capabilities || []).join(', ')}]</li>
            ))}
            {(gate.authorization_details || []).length === 0 && <li className="muted">（なし）</li>}
          </ul>
        </div>
      ) : (
        <div className="gate-meta">capabilities: [{(gate.capabilities || []).join(', ')}]</div>
      )}
      <div className={`gate-verdict ${ok ? 'ok' : 'no'}`}>{ok ? '通過 ✓' : 'ブロック ✗'}</div>
    </div>
  )
}

export default function EvaluationPanel({ broker }) {
  if (!broker) return null
  const decision = broker.decision // allow | deny | error
  const ev = broker.evaluation || {}
  const gates = ev.gates || {}
  const isObo = broker.mode === 'obo'
  const nativeStatus = broker.native?.status

  return (
    <section className="panel evaluation">
      <h2>権限評価 — Vault OAuth Resource Server の判定</h2>

      <div className="verdict-row">
        <div className={`decision-badge ${decision}`}>
          {decision === 'allow' ? 'ALLOW / 許可' : decision === 'deny' ? 'DENY / 拒否' : 'ERROR'}
        </div>
        {nativeStatus != null && (
          <span className={`http-badge ${decision}`}>Vault ネイティブ応答: HTTP {nativeStatus}</span>
        )}
      </div>
      <p className="reason">{broker.reason}</p>

      {decision !== 'error' && (
        <>
          <div className="gate-note">
            権限は Vault が判定（上の HTTP 応答が真実）。下は「なぜそうなったか」の内訳です。
          </div>
          <div className="gate-grid">
            {isObo ? (
              <>
                <GateCard title="① subject baseline" gate={gates.subject} />
                <div className="cap-op">∩</div>
                <GateCard title="② agent ceiling" gate={gates.ceiling} />
                <div className="cap-op">∩</div>
                <GateCard title="③ RAR (RFC 9396)" gate={gates.rar} />
              </>
            ) : (
              <GateCard title="agent baseline（直接フロー）" gate={gates.subject} />
            )}
          </div>
        </>
      )}
    </section>
  )
}
