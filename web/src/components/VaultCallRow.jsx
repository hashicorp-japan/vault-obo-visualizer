// One Vault API call (request/response), collapsible. Shared by the per-step
// flow view and the aggregate Vault trace panel.
export default function VaultCallRow({ call, open = false }) {
  if (!call) return null
  return (
    <details className={`trace-row ${call.ok ? 'ok' : 'bad'}`} open={open}>
      <summary>
        <span className={`method m-${call.method}`}>{call.method}</span>
        <span className="tpath">{call.path}</span>
        <span className={`tstatus ${call.ok ? 'ok' : 'bad'}`}>{call.status}</span>
        <span className="tdur">{call.duration_ms}ms</span>
      </summary>
      <div className="trace-detail">
        {call.step && <div className="trace-step">{call.step}</div>}
        {call.sent_token && (
          <div className="kv"><b>X-Vault-Token</b> <code>{call.sent_token}</code></div>
        )}
        {call.request && (
          <div className="kv"><b>request</b><pre>{JSON.stringify(call.request, null, 2)}</pre></div>
        )}
        <div className="kv"><b>response</b><pre>{JSON.stringify(call.response, null, 2)}</pre></div>
      </div>
    </details>
  )
}
