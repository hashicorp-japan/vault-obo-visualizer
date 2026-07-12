// Push-approval style consent popup (CIBA-like). The OBO flow pauses at the
// `consent` step until the human explicitly approves the delegation.
export default function ConsentModal({ open, human, agent, rar, onApprove, onCancel }) {
  if (!open) return null
  return (
    <div className="modal-overlay" onClick={onCancel}>
      <div className="modal consent" role="dialog" aria-modal="true" onClick={(e) => e.stopPropagation()}>
        <div className="consent-badge">🔐 委任の承認リクエスト</div>
        <h3>{agent} が代理アクセスを要求しています</h3>
        <p className="consent-body">
          <b>{human}</b> さん、AIエージェント <b>{agent}</b> があなたの代理として、
          次の Vault リソースへの<strong>一時アクセス</strong>を要求しています。
        </p>
        <ul className="consent-scope">
          {(rar && rar.length ? rar : ['(なし)']).map((p) => (
            <li key={p}><code>{p}</code></li>
          ))}
        </ul>
        <p className="consent-note">
          承認すると、この要求の範囲（RAR）に限り、あなたの権限を借りて実行されます。Vault が
          <code>subject ∩ ceiling ∩ RAR</code> を検証し、許可された分だけ短命の資格情報を発行します。
        </p>
        <div className="consent-actions">
          <button className="btn-approve" onClick={onApprove}>承認する</button>
          <button className="btn-cancel" onClick={onCancel}>キャンセル</button>
        </div>
        <div className="consent-hint">Authenticator のプッシュ承認（CIBA）のイメージ</div>
      </div>
    </div>
  )
}
