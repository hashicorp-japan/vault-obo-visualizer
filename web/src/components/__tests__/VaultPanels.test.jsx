import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import VaultTracePanel from '../VaultTracePanel.jsx'
import { AuditTable } from '../AuditPanel.jsx'

const trace = [
  { step: 'Agent → Vault OAuth RS: present JWT', method: 'GET', path: '/v1/database/creds/credit-reader', status: 200, duration_ms: 12.5, ok: true,
    sent_token: 'eyJhbGci…abc (900 chars)', request: null, response: { data: { username: 'v_credit_reader_x' } } },
  { step: 'explain: capabilities-self', method: 'POST', path: '/v1/sys/capabilities-self', status: 200, duration_ms: 0.8, ok: true,
    request: { paths: ['database/creds/credit-reader'] }, response: { data: { capabilities: ['read'] } } },
]

const auditEntries = [
  { type: 'request', operation: 'read', path: 'database/creds/credit-reader', display_name: 'JWT Token' },
  { type: 'response', operation: 'read', path: 'database/creds/credit-reader', allowed: true,
    oauth_rs: { issuer: 'https://auth-server.demo.local', audience: ['vault'],
                authorization_details: [{ path: 'database/creds/credit-reader', capabilities: ['read'] }] } },
  { type: 'response', operation: 'update', path: 'sys/capabilities-self', display_name: 'explain-human-baseline', allowed: true },
]

describe('VaultTracePanel', () => {
  it('lists the Vault API calls with method, path and count', () => {
    render(<VaultTracePanel trace={trace} />)
    expect(screen.getByText(/2 calls/)).toBeInTheDocument()
    expect(screen.getByText('/v1/database/creds/credit-reader')).toBeInTheDocument()
    expect(screen.getByText('/v1/sys/capabilities-self')).toBeInTheDocument()
    expect(screen.getByText('GET')).toBeInTheDocument()
    expect(screen.getByText('POST')).toBeInTheDocument()
  })

  it('renders nothing when trace is empty', () => {
    const { container } = render(<VaultTracePanel trace={[]} />)
    expect(container.firstChild).toBeNull()
  })
})

describe('AuditTable', () => {
  it('shows only response entries and surfaces the native OAuth RS / RAR provenance', () => {
    render(<AuditTable entries={auditEntries} polling={false} />)
    // 2 response rows (request row filtered out) -> count shows 2
    expect(screen.getByText('2')).toBeInTheDocument()
    // native OAuth RS provenance is visible (issuer + RAR)
    expect(screen.getByText(/auth-server.demo.local/)).toBeInTheDocument()
    expect(screen.getByText(/RAR=\[database\/creds\/credit-reader\]/)).toBeInTheDocument()
  })

  it('shows LIVE indicator while polling', () => {
    render(<AuditTable entries={[]} polling={true} />)
    expect(screen.getByText(/LIVE/)).toBeInTheDocument()
  })
})
