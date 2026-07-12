import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import FlowDiagram from '../FlowDiagram.jsx'

describe('FlowDiagram', () => {
  it('renders a hint when no steps have run yet', () => {
    render(<FlowDiagram plan={[]} steps={[]} summary={null} />)
    expect(screen.getByText(/ステップを進めると/)).toBeInTheDocument()
  })

  it('highlights the OBO token on the agent→vault edge and shows the subject node', () => {
    const steps = [
      { id: 'present', name: 'Agent → Vault: OBO/RAR を提示', status: 'ok',
        edge: { from: 'agent', to: 'vault', token: 'obo' } },
    ]
    const summary = { decision: 'allow', done: false, path: 'database/creds/credit-reader',
      resource: { kind: 'db' }, mode: 'obo', human: 'rm-alice' }
    const { container } = render(<FlowDiagram plan={[]} steps={steps} summary={summary} />)
    // the active agent→vault edge is labelled with the OBO token kind
    const edgeLabel = container.querySelector('.fd-edge-label')
    expect(edgeLabel?.textContent).toBe('OBO/RAR')
    expect(screen.getByText(/現在:/)).toBeInTheDocument()          // current-step caption
    expect(screen.getByText('Alice')).toBeInTheDocument()         // subject node (friendly person label)
  })

  it('shows a 200 badge on the resource node when an allow flow completes', () => {
    const steps = [
      { id: 'issue', name: '発行', status: 'ok', edge: { from: 'vault', to: 'db', token: null } },
    ]
    const summary = { decision: 'allow', done: true, path: 'database/creds/credit-reader',
      resource: { kind: 'db' }, mode: 'obo', human: 'rm-alice' }
    render(<FlowDiagram plan={[]} steps={steps} summary={summary} />)
    expect(screen.getByText('200')).toBeInTheDocument()
  })

  it('shows a 403 badge on Vault when a deny flow completes', () => {
    const steps = [
      { id: 'issue', name: '拒否', status: 'fail', edge: { from: 'vault', to: 'agent', token: null } },
    ]
    const summary = { decision: 'deny', done: true, path: 'secret/data/credit/internal',
      resource: { kind: 'kv' }, mode: 'obo', human: 'rm-alice' }
    render(<FlowDiagram plan={[]} steps={steps} summary={summary} />)
    expect(screen.getByText('403')).toBeInTheDocument()
  })
})
