import { render, screen } from '@testing-library/react'
import { describe, it, expect } from 'vitest'
import JwtView from '../JwtView.jsx'

// header.payload.signature (values are arbitrary for the test)
const JWT = 'aaaHEADER.bbbPAYLOAD.cccSIGNATURE'
const decoded = { sub: 'alice', act: { sub: 'agent' }, aud: 'vault-broker' }

describe('JwtView', () => {
  it('shows the raw JWT segments and the decoded claims together', () => {
    render(<JwtView jwt={JWT} decoded={decoded} label="OBOトークン" />)
    // raw segments
    expect(screen.getByText('aaaHEADER')).toBeInTheDocument()
    expect(screen.getByText('bbbPAYLOAD')).toBeInTheDocument()
    expect(screen.getByText('cccSIGNATURE')).toBeInTheDocument()
    // label + decoded claim visible at the same time
    expect(screen.getByText(/OBOトークン/)).toBeInTheDocument()
    expect(screen.getByText(/"sub": "alice"/)).toBeInTheDocument()
  })

  it('renders nothing without a jwt', () => {
    const { container } = render(<JwtView jwt={null} decoded={null} />)
    expect(container.firstChild).toBeNull()
  })
})
