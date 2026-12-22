import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import TypingIndicator from './TypingIndicator'

describe('TypingIndicator', () => {
  it('is an accessible status that says only "Thinking…"', () => {
    render(<TypingIndicator />)
    expect(screen.getByRole('status')).toHaveTextContent(/^Thinking…$/)
  })

  it('shows no technical wording, timer or explanation about where the model runs', () => {
    render(<TypingIndicator />)
    const text = screen.getByTestId('typing-indicator').textContent ?? ''
    expect(text).not.toMatch(/model|computer|minute|still working|\d+s\b|document/i)
  })
})
