import VaultCallRow from './VaultCallRow.jsx'

export default function VaultTracePanel({ trace }) {
  if (!trace || trace.length === 0) return null
  return (
    <section className="panel vault-trace">
      <h2>Vault API トレース <span className="count">{trace.length} calls</span></h2>
      <p className="muted">broker が実際に叩いた Vault HTTP API。トークンはマスク、シークレット値は表示。</p>
      <ol className="trace-list">
        {trace.map((t, i) => (
          <li key={i}><VaultCallRow call={t} /></li>
        ))}
      </ol>
    </section>
  )
}
