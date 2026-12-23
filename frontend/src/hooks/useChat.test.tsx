import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { chatApi } from '../services/chat'
import type { ChatResponse } from '../types'
import { useChat } from './useChat'

vi.mock('../services/chat', () => ({
  chatApi: {
    sendMessage: vi.fn(), listConversations: vi.fn(), getConversation: vi.fn(), deleteConversation: vi.fn(),
    status: vi.fn(), confirmAction: vi.fn(), cancelAction: vi.fn(),
  },
}))
const api = vi.mocked(chatApi)

const preview: ChatResponse = {
  conversation_id: 'c'.repeat(32),
  message: { id: 5, role: 'assistant', content: 'text', citations: [], created_at: '2026-01-01T00:00:00Z' },
  outcome: 'action_preview', prompt_version: 'v2', request_id: 'r', latency_ms: 1,
  action: { kind: 'wfh_request', title: 'Work from home request', intro: 'Confirm?', fields: [], notes: [], token: 'tok', expires_at: 'x' },
}

beforeEach(() => {
  vi.clearAllMocks()
  api.listConversations.mockResolvedValue([])
  api.status.mockResolvedValue({ assistant_available: true })
  api.sendMessage.mockResolvedValue(preview)
})

describe('useChat request cards', () => {
  it('two Confirm calls in the same tick make a single API call', async () => {
    let resolve!: (v: unknown) => void
    api.confirmAction.mockReturnValue(new Promise((r) => (resolve = r)) as never)
    const { result } = renderHook(() => useChat(vi.fn()))
    await act(async () => { await result.current.send('wfh next monday') })
    const id = result.current.messages.find((m) => m.action)!.id

    await act(async () => {
      void result.current.confirmAction(id)
      void result.current.confirmAction(id)
    })
    expect(api.confirmAction).toHaveBeenCalledTimes(1)
    expect(result.current.messages.find((m) => m.action)?.actionState).toBe('submitting')

    await act(async () => resolve({ request: { id: 9 }, message: null, already_submitted: false }))
    await waitFor(() => expect(result.current.messages.find((m) => m.action)?.actionState).toBe('submitted'))
    expect(result.current.messages.find((m) => m.action)?.actionRequestId).toBe(9)
  })

  it('does nothing for a message without a card', async () => {
    api.sendMessage.mockResolvedValue({ ...preview, action: null, outcome: 'answered' })
    const { result } = renderHook(() => useChat(vi.fn()))
    await act(async () => { await result.current.send('hi') })
    await act(async () => { await result.current.confirmAction(result.current.messages[1].id) })
    expect(api.confirmAction).not.toHaveBeenCalled()
  })
})
