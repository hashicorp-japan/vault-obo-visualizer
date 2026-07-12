// Animated flow diagram: nodes (human / AS / agent / Vault OAuth RS / resource)
// with directed arrows. The edge for the *current* step is highlighted and
// labelled with the kind of JWT travelling along it, so you can watch the
// delegation move from human → AS → agent → Vault → PostgreSQL/KV.
import { resourceKind, humanDisplay } from '../scenarios.js'

const TOKEN_STYLE = {
  user: { color: '#0969da', label: 'user token', marker: 'arrowUser' },
  agent: { color: '#8250df', label: 'agent token', marker: 'arrowAgent' },
  obo: { color: '#1a7f37', label: 'OBO/RAR', marker: 'arrowObo' },
  direct: { color: '#9a6700', label: 'direct token', marker: 'arrowDirect' },
}

// Fixed node geometry (viewBox 0 0 960 340).
const NODES = {
  human: { x: 24, y: 132, w: 150, h: 76, icon: '\u{1F9D1}', title: '人間', sub: '人間 / subject' },
  authz: { x: 262, y: 30, w: 168, h: 74, icon: '\u{1F3AB}', title: 'Auth Server', sub: 'AS / IdP (RFC 8693)' },
  agent: { x: 262, y: 236, w: 168, h: 74, icon: '\u{1F916}', title: 'credit-agent', sub: 'AI Agent / actor' },
  vault: { x: 512, y: 120, w: 190, h: 96, icon: '\u{1F510}', title: 'Vault', sub: 'OAuth Resource Server' },
  resource: { x: 786, y: 122, w: 150, h: 92, icon: '\u{1F418}', title: 'PostgreSQL', sub: 'database/creds' },
}

// Directed edges between node anchors. label{x,y} places the JWT tag.
const EDGES = [
  { id: 'e_h_az', d: 'M 174 156 L 262 74', label: { x: 196, y: 100 } },
  { id: 'e_ag_az', d: 'M 322 236 L 322 108', label: { x: 300, y: 176 }, anchor: 'end' },
  { id: 'e_az_ag', d: 'M 366 104 L 366 236', label: { x: 374, y: 176 }, anchor: 'start' },
  { id: 'e_ag_v', d: 'M 430 258 L 512 196', label: { x: 452, y: 244 } },
  { id: 'e_v_res', d: 'M 702 168 L 786 168', label: { x: 726, y: 156 } },
  { id: 'e_v_ag_deny', d: 'M 520 216 C 470 262, 452 268, 430 276', label: { x: 470, y: 286 }, deny: true },
]

function edgeForStep(edge) {
  if (!edge) return null
  const key = `${edge.from}->${edge.to}`
  const map = {
    'human->authz': 'e_h_az',
    'agent->authz': 'e_ag_az',
    'authz->agent': 'e_az_ag',
    'agent->vault': 'e_ag_v',
    'vault->db': 'e_v_res',
    'vault->kv': 'e_v_res',
    'vault->agent': 'e_v_ag_deny',
  }
  return map[key] ?? null
}

function Node({ id, node, resource, activeIds, tone }) {
  const toned = tone && tone.id === id
  const cls = ['fd-node', activeIds.has(id) ? 'active' : '', node.dim ? 'dim' : '', toned ? `tone-${tone.kind}` : '']
    .filter(Boolean)
    .join(' ')
  return (
    <g className={cls}>
      <rect x={node.x} y={node.y} width={node.w} height={node.h} rx="12" className="fd-box" />
      <text x={node.x + 14} y={node.y + 32} className="fd-icon">{node.icon}</text>
      <text x={node.x + 46} y={node.y + 28} className="fd-title">{node.title}</text>
      <text x={node.x + 46} y={node.y + 47} className="fd-sub">{node.sub}</text>
      {id === 'resource' && resource?.subLabel && (
        <text x={node.x + 12} y={node.y + node.h - 12} className="fd-res-path">{resource.subLabel}</text>
      )}
      {toned && tone.badge && (
        <text x={node.x + node.w - 12} y={node.y + node.h - 12} className={`fd-badge ${tone.kind}`} textAnchor="end">
          {tone.badge}
        </text>
      )}
    </g>
  )
}

export default function FlowDiagram({ plan, steps, summary, focusStep }) {
  const last = focusStep || (steps && steps.length ? steps[steps.length - 1] : null)
  const activeEdge = last?.edge || null
  const activeVisual = edgeForStep(activeEdge)
  const activeToken = activeEdge?.token
  const tstyle = activeToken ? TOKEN_STYLE[activeToken] : null
  const decideActive = activeEdge && activeEdge.from === 'vault' && activeEdge.to === 'vault'

  const decision = summary?.decision
  const path = summary?.path
  const kind = summary?.resource?.kind || (path ? resourceKind(path) : null)

  // resource node adapts to db vs kv
  const resNode = { ...NODES.resource }
  if (kind === 'kv') {
    resNode.icon = '\u{1F5DD}\uFE0F'
    resNode.title = 'KV Secret'
    resNode.sub = 'secret/data'
  }
  const resource = { subLabel: path ? path.replace(/^database\/creds\//, '').replace(/^secret\/data\//, 'secret/') : null }

  const activeIds = new Set()
  if (activeEdge) {
    if (activeEdge.from !== 'resource') activeIds.add(activeEdge.from)
    if (['db', 'kv'].includes(activeEdge.to)) activeIds.add('resource')
    else if (activeEdge.to !== 'resource') activeIds.add(activeEdge.to)
  }
  if (decideActive) activeIds.add('vault')

  // final tone: colour vault red on deny, resource green on allow (once done)
  let tone = null
  if (summary?.done) {
    if (decision === 'allow') tone = { id: 'resource', kind: 'allow', badge: '200' }
    else if (decision === 'deny') tone = { id: 'vault', kind: 'deny', badge: '403' }
  }

  const humanName = summary?.mode === 'direct' ? null : summary?.human
  const hd = humanName ? humanDisplay(humanName) : null
  const humanNode = {
    ...NODES.human,
    title: hd ? hd.name : '人間 (未選択)',
    sub: hd ? hd.role : '人間 / subject',
    dim: !humanName,
  }

  return (
    <section className="panel flow-diagram">
      <h2>フロー図（ノードと JWT の流れ）</h2>
      <svg viewBox="0 0 960 340" className="fd-svg" role="img" aria-label="delegation flow diagram">
        <defs>
          {[['arrowGrey', '#9aa4af'], ['arrowUser', '#0969da'], ['arrowAgent', '#8250df'],
            ['arrowObo', '#1a7f37'], ['arrowDirect', '#9a6700'], ['arrowDeny', '#cf222e']].map(([id, c]) => (
            <marker key={id} id={id} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M 0 0 L 10 5 L 0 10 z" fill={c} />
            </marker>
          ))}
        </defs>

        {EDGES.map((e) => {
          const isActive = e.id === activeVisual
          const color = e.deny ? '#cf222e' : (isActive && tstyle ? tstyle.color : '#9aa4af')
          const marker = e.deny ? 'arrowDeny' : (isActive && tstyle ? tstyle.marker : 'arrowGrey')
          return (
            <g key={e.id}>
              <path
                d={e.d}
                className={`fd-edge ${isActive ? 'active' : ''}`}
                style={{ stroke: color }}
                markerEnd={`url(#${marker})`}
                fill="none"
              />
              {isActive && tstyle && (
                <text x={e.label.x} y={e.label.y} className="fd-edge-label"
                  style={{ fill: e.deny ? '#cf222e' : tstyle.color }}
                  textAnchor={e.anchor || 'middle'}>
                  {tstyle.label}
                </text>
              )}
            </g>
          )
        })}

        <Node id="human" node={humanNode} activeIds={activeIds} tone={tone} />
        <Node id="authz" node={NODES.authz} activeIds={activeIds} tone={tone} />
        <Node id="agent" node={NODES.agent} activeIds={activeIds} tone={tone} />
        <Node id="vault" node={NODES.vault} activeIds={activeIds} tone={tone} />
        <Node id="resource" node={resNode} resource={resource} activeIds={activeIds} tone={tone} />
      </svg>

      <div className="fd-caption">
        {last ? (
          <span><b>現在:</b> {last.name}</span>
        ) : (
          <span className="muted">ステップを進めると、各段階でやり取りされる JWT が矢印上に表示されます。</span>
        )}
        <span className="fd-legend">
          {Object.entries(TOKEN_STYLE).map(([k, v]) => (
            <span key={k} className="fd-leg-item"><i style={{ background: v.color }} />{v.label}</span>
          ))}
        </span>
      </div>
    </section>
  )
}
