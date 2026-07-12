import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import EvaluationPanel from '../EvaluationPanel.jsx'
import ResultPanel from '../ResultPanel.jsx'

const allowDb = {
  mode: 'obo',
  decision: 'allow',
  reason: 'Vault(OAuth RS) が許可 (200): subject ∩ ceiling ∩ RAR',
  path: 'database/creds/credit-reader',
  native: { status: 200, ok: true },
  evaluation: {
    native_status: 200,
    gates: {
      subject: { kind: 'subject-baseline', principal: 'rm-alice', policy: 'human-baseline', capabilities: ['read'], authorized: true },
      ceiling: { kind: 'agent-ceiling', principal: 'credit-agent', policy: 'agent-ceiling', capabilities: ['read'], authorized: true },
      rar: { kind: 'rar', authorization_details: [{ path: 'database/creds/credit-reader', capabilities: ['read'] }], authorized: true },
    },
  },
  result: {
    kind: 'db',
    db_creds: { username: 'v_credit_reader_abcd1234', password: 'pw-secret', lease_id: 'database/creds/credit-reader/xyz', lease_duration: 180, engine: 'database (postgresql-database-plugin)' },
    secret: null,
  },
}

const denyCeiling = {
  mode: 'obo',
  decision: 'deny',
  reason: 'Vault(OAuth RS) が拒否 (403): agent ceiling の外',
  path: 'secret/data/credit/internal',
  native: { status: 403, ok: false },
  evaluation: {
    native_status: 403,
    gates: {
      subject: { kind: 'subject-baseline', principal: 'rm-alice', policy: 'human-baseline', capabilities: ['read'], authorized: true },
      ceiling: { kind: 'agent-ceiling', principal: 'credit-agent', policy: 'agent-ceiling', capabilities: [], authorized: false },
      rar: { kind: 'rar', authorization_details: [{ path: 'secret/data/credit/internal', capabilities: ['read'] }], authorized: true },
    },
  },
  result: { kind: null, db_creds: null, secret: null },
}

const allowKv = {
  mode: 'obo',
  decision: 'allow',
  path: 'secret/data/credit/scoring-api',
  native: { status: 200, ok: true },
  reason: 'allow',
  evaluation: { native_status: 200, gates: { subject: { authorized: true }, ceiling: { authorized: true }, rar: { kind: 'rar', authorization_details: [], authorized: true } } },
  result: { kind: 'kv', db_creds: null, secret: { api_key: 'demo-scoring-key', endpoint: 'https://scoring.example/v1' } },
}

describe('EvaluationPanel', () => {
  it('renders ALLOW with the native HTTP status and all gates passing', () => {
    render(<EvaluationPanel broker={allowDb} />)
    expect(screen.getByText(/ALLOW/)).toBeInTheDocument()
    expect(screen.getByText(/HTTP 200/)).toBeInTheDocument()
    expect(screen.getAllByText(/通過/).length).toBe(3)
  })

  it('renders DENY and marks the ceiling gate as blocked', () => {
    render(<EvaluationPanel broker={denyCeiling} />)
    expect(screen.getByText(/DENY/)).toBeInTheDocument()
    expect(screen.getByText(/HTTP 403/)).toBeInTheDocument()
    expect(screen.getAllByText(/ブロック/).length).toBeGreaterThan(0)
  })
})

describe('ResultPanel', () => {
  it('shows dynamic DB credentials on allow', () => {
    render(<ResultPanel broker={allowDb} />)
    expect(screen.getByText('v_credit_reader_abcd1234')).toBeInTheDocument()
    expect(screen.getByText(/動的DB資格情報/)).toBeInTheDocument()
  })

  it('shows the KV secret values on allow', () => {
    render(<ResultPanel broker={allowKv} />)
    expect(screen.getByText('demo-scoring-key')).toBeInTheDocument()
  })

  it('shows the block reason on deny and no credentials', () => {
    render(<ResultPanel broker={denyCeiling} />)
    expect(screen.getByText(/アクセス拒否/)).toBeInTheDocument()
    expect(screen.queryByText(/v_credit_reader/)).not.toBeInTheDocument()
  })
})
