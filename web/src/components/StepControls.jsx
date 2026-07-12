export default function StepControls({ cursor, total, done, running, onNext, onRunRest, onReset }) {
  const pct = total ? Math.round((cursor / total) * 100) : 0
  return (
    <section className="panel step-controls">
      <div className="sc-progress">
        <div className="sc-bar"><div className="sc-fill" style={{ width: `${pct}%` }} /></div>
        <span className="sc-label">
          ステップ {cursor} / {total}{done ? ' — 完了 ✓' : running ? ' — 実行中…' : ''}
        </span>
      </div>
      <div className="sc-buttons">
        <button className="primary" onClick={onNext} disabled={running || done}>次のステップ ▶</button>
        <button onClick={onRunRest} disabled={running || done}>残りをまとめて ⏩</button>
        <button className="ghost" onClick={onReset} disabled={running}>リセット ↺</button>
      </div>
    </section>
  )
}
