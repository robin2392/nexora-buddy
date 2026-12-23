import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { ActionPreview, ActionState } from '../types'
import ActionCard from './ActionCard'

const action: ActionPreview = {
  kind: 'wfh_request', title: 'Work from home request', intro: 'Please confirm',
  fields: [{ label: 'Date', value: 'Monday, 28 December 2026' }, { label: 'Reason', value: 'home appointment' }],
  notes: ['Approval is not automatic.'], token: 't', expires_at: '2026-12-23T10:00:00Z',
}

function show(state: ActionState, extra: { error?: string; requestId?: number } = {}) {
  const onConfirm = vi.fn(), onCancel = vi.fn()
  render(<ActionCard action={action} state={state} onConfirm={onConfirm} onCancel={onCancel} {...extra} />)
  return { onConfirm, onCancel }
}

describe('ActionCard', () => {
  it('shows the details and calls the right handler for each button', async () => {
    const { onConfirm, onCancel } = show('ready')
    expect(screen.getByText('Monday, 28 December 2026')).toBeInTheDocument()
    expect(screen.getByText('Approval is not automatic.')).toBeInTheDocument()
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Confirm' }))
    expect(onConfirm).toHaveBeenCalledTimes(1)
    expect(onCancel).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onCancel).toHaveBeenCalledTimes(1)
  })

  it('disables both buttons while submitting', () => {
    show('submitting')
    expect(screen.getByRole('button', { name: 'Submitting…' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled()
  })

  it.each([['submitted', /Submitted · Reference #7/], ['cancelled', /Cancelled/], ['failed', /Something broke/]] as const)(
    'has no buttons once it is %s', (state, text) => {
      show(state, { requestId: 7, error: state === 'failed' ? 'Something broke' : undefined })
      expect(screen.getByText(text)).toBeInTheDocument()
      expect(screen.queryByRole('button')).not.toBeInTheDocument()
    })

  it('shows an error and keeps the buttons when it is ready again', () => {
    show('ready', { error: 'Cannot reach the server.' })
    expect(screen.getByRole('alert')).toHaveTextContent('Cannot reach the server.')
    expect(screen.getByRole('button', { name: 'Confirm' })).toBeEnabled()
  })
})
