import { HUMANS, RESOURCES, PRESETS } from '../scenarios.js'

export default function ControlPanel({
  mode, setMode, human, setHuman, path, setPath, rar, setRar,
  running, active, onPreset, health,
}) {
  const toggleRar = (value) => {
    setRar(rar.includes(value) ? rar.filter((r) => r !== value) : [...rar, value])
  }

  return (
    <aside className="control">
      <h2>シナリオ</h2>

      <div className="presets">
        {PRESETS.map((p) => (
          <button key={p.id} className={`preset expect-${p.expect}`} disabled={running}
            onClick={() => onPreset(p)} title={p.note}>
            {p.label}
            <span className="preset-expect">{p.expect === 'allow' ? '許可想定' : '拒否想定'}</span>
          </button>
        ))}
      </div>

      <hr />

      <div className="field">
        <label>フロー</label>
        <div className="seg">
          <button className={`seg-btn ${mode === 'obo' ? 'on' : ''}`} disabled={running || active}
            onClick={() => setMode('obo')}>OBO（委任）</button>
          <button className={`seg-btn ${mode === 'direct' ? 'on' : ''}`} disabled={running || active}
            onClick={() => setMode('direct')}>直接（agent単独）</button>
        </div>
        <p className="hint">
          {mode === 'obo'
            ? '人間が credit-agent に委任。Vault が subject ∩ ceiling ∩ RAR を評価。'
            : 'credit-agent が単独で提示（act 無し）。baseline が無いため拒否される。'}
        </p>
      </div>

      <div className="field">
        <label>代理される人間（subject）</label>
        <select value={human || ''} disabled={running || active || mode === 'direct'}
          onChange={(e) => setHuman(e.target.value)}>
          {HUMANS.map((u) => <option key={u.value} value={u.value}>{u.label}</option>)}
        </select>
        {mode === 'direct' && <p className="hint">直接フローでは人間の委任がありません。</p>}
      </div>

      <div className="field">
        <label>対象リソース（要求パス）</label>
        <select value={path} disabled={running || active} onChange={(e) => setPath(e.target.value)}>
          {RESOURCES.map((p) => <option key={p.value} value={p.value}>{p.label}</option>)}
        </select>
      </div>

      <div className="field">
        <label>RAR（この要求で委任する範囲・RFC 9396）</label>
        <div className="rar-list">
          {RESOURCES.map((p) => (
            <label key={p.value} className="rar-item">
              <input type="checkbox" checked={rar.includes(p.value)} disabled={running || active}
                onChange={() => toggleRar(p.value)} />
              <code>{p.short}</code>
            </label>
          ))}
        </div>
        <p className="hint">対象パスが RAR に含まれないと、権限があっても Vault は拒否します。</p>
      </div>

      {active
        ? <p className="hint">実行中のセッションがあります。上部の「リセット」で新しいシナリオを開始できます。</p>
        : <p className="hint">シナリオを選び、上部の「ステップ実行 / 一括実行」で開始します。</p>}

      <div className="vault-status">
        <span className={`dot ${health?.vault?.reachable ? 'up' : 'down'}`} />
        Vault: {health?.vault?.reachable
          ? `接続OK (v${health.vault.version}${health.vault.sealed ? ' / sealed' : ''})`
          : '未接続'}
      </div>
    </aside>
  )
}
