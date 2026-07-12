import { render, screen, fireEvent } from '@testing-library/react'
import { describe, it, expect, vi } from 'vitest'
import ConsentModal from '../ConsentModal.jsx'

describe('ConsentModal', () => {
  it('renders nothing when closed', () => {
    const { container } = render(
      <ConsentModal open={false} human="rm-alice" agent="credit-agent" rar={['database/creds/credit-reader']} />
    )
    expect(container.firstChild).toBeNull()
  })

  it('shows the delegator, agent and requested RAR scope', () => {
    render(
      <ConsentModal open human="rm-alice" agent="credit-agent"
        rar={['database/creds/credit-reader']} onApprove={() => {}} onCancel={() => {}} />
    )
    expect(screen.getByText(/credit-agent が代理アクセスを要求/)).toBeInTheDocument()
    expect(screen.getByText('database/creds/credit-reader')).toBeInTheDocument()
  })

  it('fires onApprove when 承認する is clicked', () => {
    const onApprove = vi.fn()
    render(
      <ConsentModal open human="rm-alice" agent="credit-agent"
        rar={['database/creds/credit-reader']} onApprove={onApprove} onCancel={() => {}} />
    )
    fireEvent.click(screen.getByText('承認する'))
    expect(onApprove).toHaveBeenCalledTimes(1)
  })

  it('fires onCancel when キャンセル is clicked', () => {
    const onCancel = vi.fn()
    render(
      <ConsentModal open human="rm-alice" agent="credit-agent"
        rar={['database/creds/credit-reader']} onApprove={() => {}} onCancel={onCancel} />
    )
    fireEvent.click(screen.getByText('キャンセル'))
    expect(onCancel).toHaveBeenCalledTimes(1)
  })
})
