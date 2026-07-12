// Shows a JWT's raw value (header.payload.signature, colour-coded) next to its
// decoded claims, so you can see both simultaneously while stepping.
export default function JwtView({ jwt, decoded, label }) {
  if (!jwt) return null
  const [h = '', p = '', s = ''] = jwt.split('.')
  return (
    <div className="jwt-view">
      {label && <div className="jwt-label">🔑 {label}</div>}
      <div className="jwt-cols">
        <div className="jwt-raw">
          <div className="jwt-col-title">JWT（生値）</div>
          <code className="jwt-token">
            <span className="jwt-h">{h}</span>
            <span className="jwt-dot">.</span>
            <span className="jwt-p">{p}</span>
            <span className="jwt-dot">.</span>
            <span className="jwt-s">{s}</span>
          </code>
          <div className="jwt-legend">
            <span className="jwt-h">■</span> header
            <span className="jwt-p">■</span> payload
            <span className="jwt-s">■</span> signature
          </div>
        </div>
        <div className="jwt-decoded">
          <div className="jwt-col-title">デコード（クレーム）</div>
          <pre>{JSON.stringify(decoded, null, 2)}</pre>
        </div>
      </div>
    </div>
  )
}
