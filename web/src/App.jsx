import { useEffect, useRef, useState } from 'react'
import { api } from './api.js'
import ControlPanel from './components/ControlPanel.jsx'
import StepControls from './components/StepControls.jsx'
import FlowDiagram from './components/FlowDiagram.jsx'
import FlowPanel from './components/FlowPanel.jsx'
import StepFocus from './components/StepFocus.jsx'
import EvaluationPanel from './components/EvaluationPanel.jsx'
import ResultPanel from './components/ResultPanel.jsx'
import VaultTracePanel from './components/VaultTracePanel.jsx'
import AuditPanel from './components/AuditPanel.jsx'
import ConsentModal from './components/ConsentModal.jsx'

const DEFAULT_PATH = 'database/creds/credit-reader'

export default function App() {
  const [mode, setMode] = useState('obo')          // 'obo' | 'direct'
  const [human, setHuman] = useState('rm-alice')
  const [path, setPath] = useState(DEFAULT_PATH)
  const [rar, setRar] = useState([DEFAULT_PATH])

  const [session, setSession] = useState(null) // { id, auditBaseline }
  const [plan, setPlan] = useState([])
  const [steps, setSteps] = useState([])
  const [summary, setSummary] = useState(null)
  const [running, setRunning] = useState(false)
  const [health, setHealth] = useState(null)
  const [focusIdx, setFocusIdx] = useState(null)   // null = follow the latest step
  const [consent, setConsent] = useState('idle')   // 'idle' | 'pending' | 'approved'

  const busyRef = useRef(false)
  const pendingRef = useRef(null) // { sid, planArr, idx, kind } while awaiting consent

  useEffect(() => {
    api.health().then((r) => setHealth(r.data)).catch(() => setHealth(null))
  }, [])

  const payload = () => ({
    mode,
    human: mode === 'obo' ? human : null,
    path,
    rar,
  })

  const reset = () => {
    setSession(null)
    setPlan([])
    setSteps([])
    setSummary(null)
    setFocusIdx(null)
    setConsent('idle')
    pendingRef.current = null
  }

  // Run plan steps from startIdx. In OBO, pause at the `consent` step and open
  // the approval modal until the human approves (unless already approved).
  const loop = async (sid, planArr, startIdx, kind, consentOK) => {
    let idx = startIdx
    while (idx < planArr.length) {
      if (planArr[idx].id === 'consent' && !consentOK) {
        pendingRef.current = { sid, planArr, idx, kind }
        setConsent('pending')
        return
      }
      const r = await api.stepSession(sid)
      setSteps((prev) => [...prev, r.data.step])
      setSummary(r.data.summary)
      setFocusIdx(null)
      idx += 1
      if (kind === 'one') break
      if (r.data.step.done) break
    }
  }

  const guarded = async (fn) => {
    if (busyRef.current) return
    busyRef.current = true
    setRunning(true)
    try {
      await fn()
    } finally {
      busyRef.current = false
      setRunning(false)
    }
  }

  const startSession = async (kind) => {
    reset()
    const r = await api.startSession(payload())
    setSession({ id: r.data.session_id, auditBaseline: r.data.audit_baseline })
    setPlan(r.data.plan)
    setSummary(r.data.summary)
    await loop(r.data.session_id, r.data.plan, 0, kind, false)
  }

  const onStartStep = () => guarded(() => startSession('one'))
  const onBatch = () => guarded(() => startSession('rest'))
  const onNext = () => guarded(async () => {
    if (session) await loop(session.id, plan, steps.length, 'one', consent === 'approved')
  })
  const onRunRest = () => guarded(async () => {
    if (session) await loop(session.id, plan, steps.length, 'rest', consent === 'approved')
  })

  const approveConsent = () => {
    const p = pendingRef.current
    pendingRef.current = null
    setConsent('approved')
    if (p) guarded(() => loop(p.sid, p.planArr, p.idx, p.kind, true))
  }
  const cancelConsent = () => {
    pendingRef.current = null
    setConsent('idle')
  }

  const onPreset = (p) => {
    setMode(p.mode)
    if (p.human) setHuman(p.human)
    setPath(p.path)
    setRar(p.rar || [p.path])
    reset()
  }

  const onSetPath = (value) => {
    setPath(value)
    setRar([value]) // default RAR follows the target; user can adjust
  }

  const active = !!session
  const done = summary?.done ?? false
  const cursor = summary?.cursor ?? steps.length
  const total = summary?.total ?? plan.length
  const showResult = summary && summary.decision
  const focusStep = steps.length
    ? (focusIdx != null && steps[focusIdx] ? steps[focusIdx] : steps[steps.length - 1])
    : null

  return (
    <div className="app">
      <header className="app-header">
        <h1>Vault ネイティブ AI Agent 委任デモ（OBO / RAR）</h1>
        <p>
          人間が AI Agent に代理（On-Behalf-Of）を委任し、<b>Vault の OAuth Resource Server</b> が
          リクエストごとに <code>subject baseline ∩ agent ceiling ∩ RAR</code> を評価。許可された分だけ
          （動的DB資格情報 / KV）を払い出し、範囲外は拒否します。
        </p>
      </header>

      <div className="layout">
        <ControlPanel
          mode={mode} setMode={setMode}
          human={human} setHuman={setHuman}
          path={path} setPath={onSetPath}
          rar={rar} setRar={setRar}
          running={running} active={active}
          onPreset={onPreset}
          health={health}
        />
        <main className="main">
          {active ? (
            <StepControls
              cursor={cursor} total={total} done={done} running={running}
              onNext={onNext} onRunRest={onRunRest} onReset={reset}
            />
          ) : (
            <section className="panel runbar">
              <span className="runbar-label">選択中のシナリオを実行:</span>
              <button className="run step" onClick={onStartStep} disabled={running}>▶ ステップ実行</button>
              <button className="run batch" onClick={onBatch} disabled={running}>⏩ 一括実行</button>
            </section>
          )}
          <div className="workspace">
            <div className="ws-col ws-flow">
              <FlowDiagram plan={plan} steps={steps} summary={summary} focusStep={focusStep} />
              <FlowPanel
                plan={plan} steps={steps} running={running}
                compact focusIdx={focusIdx} onSelect={setFocusIdx}
              />
            </div>
            <div className="ws-col ws-focus">
              <StepFocus step={focusStep} steps={steps} />
            </div>
          </div>
          {summary?.evaluation && <EvaluationPanel broker={summary} />}
          {showResult && <ResultPanel broker={summary} />}
          {summary?.vault_trace?.length > 0 && (
            <div className="vault-section">
              <VaultTracePanel trace={summary.vault_trace} />
              <AuditPanel key={session?.id} baseline={session?.auditBaseline} />
            </div>
          )}
        </main>
      </div>

      <ConsentModal
        open={consent === 'pending'}
        human={summary?.human || human}
        agent={summary?.agent || 'credit-agent'}
        rar={summary?.rar_paths || rar}
        onApprove={approveConsent}
        onCancel={cancelConsent}
      />
    </div>
  )
}
