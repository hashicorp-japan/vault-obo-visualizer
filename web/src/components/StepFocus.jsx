// The "focus" column: shows the JWT and Vault call for the currently selected
// step (the latest executed step, or one the user clicked in the flow list).
// It updates in place as you step, so the sequence diagram and the JWT can be
// compared side by side without scrolling.
import JwtView from './JwtView.jsx'
import VaultCallRow from './VaultCallRow.jsx'

const ICON = { ok: '✓', fail: '✗', skip: '⊘' }

export default function StepFocus({ step, steps }) {
  if (!step) {
    return (
      <section className="panel focus">
        <h2>ステップ詳細</h2>
        <p className="muted">
          ステップを実行すると、その段階でやり取りされる <b>JWT（生値＋デコード）</b>と Vault 呼び出しが
          ここに表示され、進めるたびに更新されます。左のフローの各ステップをクリックすると、その時点の
          トークンを見比べられます。
        </p>
      </section>
    )
  }

  // Which JWT to show: this step's own, else the most recent earlier step that had one.
  let jwtStep = step.jwt ? step : null
  if (!jwtStep && steps) {
    for (let i = step.index; i >= 0; i--) {
      if (steps[i] && steps[i].jwt) { jwtStep = steps[i]; break }
    }
  }
  const isFallback = jwtStep && jwtStep !== step

  return (
    <section className="panel focus">
      <h2>ステップ詳細 <span className="focus-idx">#{step.index + 1}</span></h2>
      <div className={`focus-head status-${step.status}`}>
        <span className={`step-icon status-${step.status}`}>{ICON[step.status] ?? ''}</span>
        <div>
          <div className="focus-name">{step.name}</div>
          {step.detail && <div className="focus-detail">{step.detail}</div>}
        </div>
      </div>

      {jwtStep && jwtStep.jwt ? (
        <JwtView
          jwt={jwtStep.jwt}
          decoded={jwtStep.decoded}
          label={`${jwtStep.jwt_label || 'JWT'}${isFallback ? '（直近のトークン）' : ''}`}
        />
      ) : (
        <p className="muted">このステップでは JWT のやり取りはありません（Vault 内部の評価など）。</p>
      )}

      {step.vault_call && (
        <div className="focus-vault">
          <div className="step-vault-title">Vault API 呼び出し</div>
          <VaultCallRow call={step.vault_call} open />
        </div>
      )}
    </section>
  )
}
