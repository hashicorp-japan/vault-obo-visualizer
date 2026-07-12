import JwtView from './JwtView.jsx'
import VaultCallRow from './VaultCallRow.jsx'

const ICON = { ok: '✓', fail: '✗', skip: '⊘', pending: '' }

function StatusIcon({ status }) {
  return <span className={`step-icon status-${status}`}>{ICON[status] ?? ''}</span>
}

function ExecutedStep({ step, active, selected, compact, onSelect }) {
  const clickable = compact && typeof onSelect === 'function'
  return (
    <li
      className={`step status-${step.status} ${active ? 'active' : ''} ${selected ? 'selected' : ''} ${clickable ? 'clickable' : ''}`}
      onClick={clickable ? () => onSelect(step.index) : undefined}
    >
      <StatusIcon status={step.status} />
      <div className="step-body">
        <div className="step-name">
          {step.name}
          {compact && step.jwt && <span className="step-jwt-chip">JWT</span>}
        </div>
        {step.detail && <div className="step-detail">{step.detail}</div>}
        {!compact && step.jwt && <JwtView jwt={step.jwt} decoded={step.decoded} label={step.jwt_label} />}
        {!compact && step.vault_call && (
          <div className="step-vault">
            <div className="step-vault-title">Vault API 呼び出し</div>
            <VaultCallRow call={step.vault_call} />
          </div>
        )}
      </div>
    </li>
  )
}

function PendingStep({ name }) {
  return (
    <li className="step status-pending">
      <StatusIcon status="pending" />
      <div className="step-body"><div className="step-name muted">{name}</div></div>
    </li>
  )
}

export default function FlowPanel({ plan, steps, running, compact = false, focusIdx = null, onSelect }) {
  if (!plan || plan.length === 0) {
    return (
      <section className="panel flow">
        <h2>フロー（ステップ）</h2>
        <p className="muted">
          左でシナリオを選び「ステップ実行」または「一括実行」を押すと、
          human → AS → agent → Vault → リソース の各ステップがここに順に表示されます。
        </p>
      </section>
    )
  }

  const nextIndex = steps.length
  const selectedIdx = focusIdx != null ? focusIdx : steps.length - 1

  return (
    <section className="panel flow">
      <h2>フロー（ステップ）{compact && <span className="count">クリックで各ステップの JWT を右に表示</span>}</h2>
      <ol className="steps">
        {plan.map((p, i) =>
          i < steps.length ? (
            <ExecutedStep
              key={p.id + i}
              step={steps[i]}
              active={i === steps.length - 1}
              selected={compact && i === selectedIdx}
              compact={compact}
              onSelect={onSelect}
            />
          ) : (
            <PendingStep key={p.id + i} name={`${p.name}${i === nextIndex && running ? '（実行中…）' : ''}`} />
          )
        )}
      </ol>
    </section>
  )
}
