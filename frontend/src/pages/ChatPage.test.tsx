import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../services/api'
import { chatApi } from '../services/chat'
import type { ActionPreview, ChatResponse } from '../types'
import ChatPage from './ChatPage'

vi.mock('../services/chat', () => ({
  chatApi: {
    sendMessage: vi.fn(),
    listConversations: vi.fn(),
    getConversation: vi.fn(),
    deleteConversation: vi.fn(),
    status: vi.fn(),
    confirmAction: vi.fn(),
    cancelAction: vi.fn(),
  },
}))
const sessionExpired = vi.fn()
let currentRole = 'EMPLOYEE'
vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({
    user: { id: 1, full_name: 'Priya Nair', role: currentRole, email: 'p@x', department: 'Eng', job_title: 'SE', manager_name: null, join_date: '2026-01-01' },
    sessionExpired,
  }),
}))

const api = vi.mocked(chatApi)

function reply(text: string, over: Partial<ChatResponse> = {}): ChatResponse {
  return {
    conversation_id: 'c'.repeat(32),
    message: {
      id: 2, role: 'assistant', content: text, created_at: '2026-01-01T00:00:00Z',
      citations: [{ ref: 1, document_id: 'leave-policy', document_name: 'Leave Policy', page: 1, version: '3.0', chunk_index: 2, snippet: 'Employees receive 24 working days' }],
    },
    outcome: 'answered', prompt_version: 'v1', request_id: 'abc', latency_ms: 10, ...over,
  }
}

async function ask(text: string) {
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Your question'), text)
  await user.click(screen.getByRole('button', { name: 'Send' }))
  return user
}

beforeEach(() => {
  vi.clearAllMocks()
  currentRole = 'EMPLOYEE'
  api.listConversations.mockResolvedValue([])
  api.status.mockResolvedValue({ assistant_available: true })
})

describe('ChatPage', () => {
  it('greets the user and offers example questions', async () => {
    render(<ChatPage />)
    expect(await screen.findByText(/Hi Priya, how can I help/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /annual leave/ })).toBeInTheDocument()
  })

  it.each([
    ['EMPLOYEE', ['How many days of annual leave do I get?', 'How do I request software access?', 'What should I do on my first day?'], 'What are the salary bands?'],
    ['HR', ['What are the salary bands?', 'What is the disciplinary procedure?', 'What is the notice period?', 'What is a performance improvement plan?'], 'What should I do on my first day?'],
    ['IT', ['How do I verify identity before an MFA reset?', 'How fast must we respond to a P1 incident?', 'What is the break-glass account procedure?', 'How are returned laptops wiped?'], 'What are the salary bands?'],
    ['SOMETHING_ELSE', ['How many days of annual leave do I get?'], 'What are the salary bands?'], // unknown role: employee list
  ])('offers the %s starter questions, and not another role\'s', async (role, shown, hidden) => {
    currentRole = role
    render(<ChatPage />)
    await screen.findByText(/how can I help/)
    for (const q of shown) expect(screen.getByRole('button', { name: q })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: hidden })).not.toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: /\?$/ })).toHaveLength(4) // four chips per role
  })

  it('sends a starter question when it is clicked', async () => {
    currentRole = 'HR'
    api.sendMessage.mockResolvedValue(reply('Bands are confidential.'))
    render(<ChatPage />)
    await userEvent.setup().click(await screen.findByRole('button', { name: 'What is the notice period?' }))
    expect(api.sendMessage).toHaveBeenCalledWith('What is the notice period?', null)
  })

  it('shows the question, a loading state, then the answer with citations', async () => {
    let resolve!: (v: ChatResponse) => void
    api.sendMessage.mockReturnValue(new Promise((r) => (resolve = r)))
    render(<ChatPage />)
    await ask('How many leave days?')

    expect(screen.getByTestId('user-message')).toHaveTextContent('How many leave days?')
    expect(screen.getByRole('status')).toHaveTextContent(/Thinking/)
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()

    resolve(reply('You get 24 working days.'))
    const answer = await screen.findByTestId('assistant-message')
    expect(answer).toHaveTextContent('You get 24 working days.')
    expect(answer.textContent).not.toMatch(/\[\d+\]/)
    expect(within(answer).getByText(/Leave Policy, page 1/)).toBeInTheDocument()
    expect(within(answer).getByText('Employees receive 24 working days')).toBeInTheDocument()
    expect(screen.queryByText(/Thinking/)).not.toBeInTheDocument()
    expect(api.sendMessage).toHaveBeenCalledWith('How many leave days?', null)
  })

  it('continues the same conversation on the next message', async () => {
    api.sendMessage.mockResolvedValue(reply('First'))
    render(<ChatPage />)
    await ask('one')
    await screen.findByText('First')
    api.sendMessage.mockResolvedValue(reply('Second'))
    await ask('two')
    await screen.findByText('Second')
    expect(api.sendMessage).toHaveBeenLastCalledWith('two', 'c'.repeat(32))
  })

  it('shows an error with Retry when the assistant fails, and recovers', async () => {
    api.sendMessage.mockRejectedValueOnce(new ApiError(503, 'The assistant is not available right now. Please try again later.'))
    render(<ChatPage />)
    const user = await ask('hello there')
    expect(await screen.findByRole('alert')).toHaveTextContent('The assistant is not available right now')
    expect(screen.getByText('Not sent.')).toBeInTheDocument()

    api.sendMessage.mockResolvedValueOnce(reply('Back online'))
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    await screen.findByText('Back online')
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getAllByTestId('user-message')).toHaveLength(1) // the failed copy was replaced, not duplicated
    expect(api.sendMessage).toHaveBeenCalledTimes(2)
  })

  it('signs the user out of the UI when the session has expired', async () => {
    api.sendMessage.mockRejectedValueOnce(new ApiError(401, 'Not authenticated. Please sign in.'))
    render(<ChatPage />)
    await ask('hello')
    await waitFor(() => expect(sessionExpired).toHaveBeenCalled())
  })

  it('starts a new conversation', async () => {
    api.sendMessage.mockResolvedValue(reply('Answer one'))
    render(<ChatPage />)
    const user = await ask('first')
    await screen.findByText('Answer one')
    await user.click(screen.getAllByRole('button', { name: 'New conversation' })[0])
    expect(screen.queryByText('Answer one')).not.toBeInTheDocument()
    api.sendMessage.mockResolvedValue(reply('Answer two'))
    await ask('second')
    await screen.findByText('Answer two')
    expect(api.sendMessage).toHaveBeenLastCalledWith('second', null) // no old conversation id
  })

  it('sends on Enter but not on Shift+Enter', async () => {
    api.sendMessage.mockResolvedValue(reply('ok'))
    render(<ChatPage />)
    const user = userEvent.setup()
    const box = screen.getByLabelText('Your question')
    await user.type(box, 'line one{Shift>}{Enter}{/Shift}line two')
    expect(api.sendMessage).not.toHaveBeenCalled()
    await user.type(box, '{Enter}')
    await waitFor(() => expect(api.sendMessage).toHaveBeenCalledWith('line one\nline two', null))
  })

  it('does not allow sending an empty message', async () => {
    render(<ChatPage />)
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
    await userEvent.setup().type(screen.getByLabelText('Your question'), '   ')
    expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  })

  it('limits the message length and shows a counter', async () => {
    render(<ChatPage />)
    expect(screen.getByLabelText('Your question')).toHaveAttribute('maxLength', '1000')
    expect(screen.getByText('0/1000')).toBeInTheDocument()
  })

  it('renders model output as plain text, never as HTML', async () => {
    api.sendMessage.mockResolvedValue(reply('<img src=x onerror=alert(1)> <b>bold</b>'))
    const { container } = render(<ChatPage />)
    await ask('xss')
    await screen.findByText(/<img src=x/)
    expect(container.querySelector('img')).toBeNull()
    expect(container.querySelector('b')).toBeNull()
  })

  it('shows a refusal answer without citations', async () => {
    api.sendMessage.mockResolvedValue(reply("I couldn't find anything about that.", {
      outcome: 'no_evidence', message: { id: 3, role: 'assistant', content: "I couldn't find anything about that.", citations: [], created_at: '2026-01-01T00:00:00Z' },
    }))
    render(<ChatPage />)
    await ask('capital of France')
    const a = await screen.findByTestId('assistant-message')
    expect(a).toHaveTextContent("I couldn't find anything")
    expect(within(a).queryByText('Sources')).not.toBeInTheDocument()
  })

  it('warns when the assistant is offline', async () => {
    api.status.mockResolvedValue({ assistant_available: false })
    render(<ChatPage />)
    expect(await screen.findByText(/assistant is offline/)).toBeInTheDocument()
  })

  it('lists earlier conversations and reopens one', async () => {
    api.listConversations.mockResolvedValue([{ id: 'd'.repeat(32), title: 'Leave question', updated_at: '2026-01-01T00:00:00Z' }])
    api.getConversation.mockResolvedValue({
      id: 'd'.repeat(32), title: 'Leave question',
      messages: [
        { id: 1, role: 'user', content: 'old question', citations: [], created_at: '2026-01-01T00:00:00Z' },
        { id: 2, role: 'assistant', content: 'old answer', citations: [], created_at: '2026-01-01T00:00:00Z' },
      ],
    })
    render(<ChatPage />)
    const user = userEvent.setup()
    await user.click((await screen.findAllByRole('button', { name: 'Leave question' }))[0])
    expect(await screen.findByText('old answer')).toBeInTheDocument()
    expect(screen.getByText('old question')).toBeInTheDocument()
  })

  it('deletes a conversation', async () => {
    api.listConversations.mockResolvedValue([{ id: 'd'.repeat(32), title: 'Leave question', updated_at: '2026-01-01T00:00:00Z' }])
    api.deleteConversation.mockResolvedValue(undefined)
    render(<ChatPage />)
    const button = (await screen.findAllByRole('button', { name: /Delete conversation Leave question/ }))[0]
    expect(button.querySelector('svg')).not.toBeNull() // a bin icon, not a text character
    expect(button).toHaveTextContent('')
    await userEvent.setup().click(button)
    expect(api.deleteConversation).toHaveBeenCalledWith('d'.repeat(32))
  })

  describe('request cards', () => {
    const CID = 'c'.repeat(32)
    const card: ActionPreview = {
      kind: 'wfh_request', title: 'Work from home request', intro: 'Here are your request details. Please confirm before submission:',
      fields: [
        { label: 'Request', value: 'Work from home' }, { label: 'Date', value: 'Monday, 28 December 2026' },
        { label: 'Reason', value: 'home appointment' }, { label: 'Goes to', value: 'HR (for review)' },
      ],
      notes: ['HR receives the request for review. Approval is not automatic.'], token: 'signed.token', expires_at: '2026-12-23T10:10:00+00:00',
    }
    const previewReply = (over: Partial<ChatResponse> = {}) =>
      reply('full readable text that is kept for history', {
        outcome: 'action_preview', action: card,
        message: { id: 5, role: 'assistant', content: 'full readable text that is kept for history', citations: [], created_at: '2026-01-01T00:00:00Z' },
        ...over,
      })
    const submitted = {
      request: { id: 12, type: 'WFH', status: 'PENDING_APPROVAL', summary: 'Work from home: Mon 28 Dec 2026', assigned_role: 'HR' },
      message: { id: 6, role: 'assistant' as const, content: 'Your work from home request has been submitted (reference #12) and sent to HR for review. It is not approved yet.', citations: [], created_at: '2026-01-01T00:00:00Z' },
      already_submitted: false,
    }

    async function showCard() {
      api.sendMessage.mockResolvedValue(previewReply())
      render(<ChatPage />)
      const user = await ask('I want to work from home next Monday because I have a home appointment.')
      await screen.findByRole('region', { name: 'Work from home request' })
      return user
    }

    it('shows the preview as a card with Confirm and Cancel, and submits nothing by itself', async () => {
      await showCard()
      const region = within(screen.getByRole('region', { name: 'Work from home request' }))
      expect(region.getByText('Monday, 28 December 2026')).toBeInTheDocument()
      expect(region.getByText('home appointment')).toBeInTheDocument()
      expect(region.getByText(/Approval is not automatic/)).toBeInTheDocument()
      expect(region.getByRole('button', { name: 'Confirm' })).toBeEnabled()
      expect(region.getByRole('button', { name: 'Cancel' })).toBeEnabled()
      expect(screen.getByText(/Please confirm before submission/)).toBeInTheDocument()
      expect(screen.queryByText(/full readable text/)).not.toBeInTheDocument() // the card replaces the long text
      expect(api.confirmAction).not.toHaveBeenCalled()
    })

    it('typing "yes" in the chat does not confirm: only the button calls the confirm endpoint', async () => {
      const user = await showCard()
      api.sendMessage.mockResolvedValue(reply('I haven\'t submitted anything. Please use the Confirm button.', { outcome: 'action_preview' }))
      await user.type(screen.getByLabelText('Your question'), 'yes')
      await user.click(screen.getByRole('button', { name: 'Send' }))
      await screen.findByText(/Please use the Confirm button/)
      expect(api.confirmAction).not.toHaveBeenCalled()
    })

    it('Confirm sends only the token and the conversation id, then shows the reference number', async () => {
      const user = await showCard()
      api.confirmAction.mockResolvedValue(submitted)
      await user.click(screen.getByRole('button', { name: 'Confirm' }))
      expect(await screen.findByText(/Reference #12/)).toBeInTheDocument()
      expect(api.confirmAction).toHaveBeenCalledTimes(1)
      expect(api.confirmAction).toHaveBeenCalledWith('signed.token', CID)
      expect(screen.getByText(/has been submitted \(reference #12\)/)).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Confirm' })).not.toBeInTheDocument() // cannot be pressed again
    })

    it('disables the buttons while submitting, so a double click sends one request', async () => {
      const user = await showCard()
      let resolve!: (v: typeof submitted) => void
      api.confirmAction.mockReturnValue(new Promise((r) => (resolve = r)))
      await user.click(screen.getByRole('button', { name: 'Confirm' }))
      expect(screen.getByRole('button', { name: 'Submitting…' })).toBeDisabled()
      expect(screen.getByRole('button', { name: 'Cancel' })).toBeDisabled()
      await user.click(screen.getByRole('button', { name: 'Submitting…' }))
      resolve(submitted)
      await screen.findByText(/Reference #12/)
      expect(api.confirmAction).toHaveBeenCalledTimes(1)
    })

    it('Cancel discards the card without submitting', async () => {
      const user = await showCard()
      api.cancelAction.mockResolvedValue({ message: { id: 7, role: 'assistant', content: "No problem, I haven't submitted anything.", citations: [], created_at: '2026-01-01T00:00:00Z' } })
      await user.click(screen.getByRole('button', { name: 'Cancel' }))
      expect(await screen.findByText(/Cancelled. Nothing was submitted/)).toBeInTheDocument()
      expect(api.cancelAction).toHaveBeenCalledWith('signed.token', CID)
      expect(api.confirmAction).not.toHaveBeenCalled()
      expect(screen.queryByRole('button', { name: 'Confirm' })).not.toBeInTheDocument()
    })

    it('closes the card with the reason when the preview has expired', async () => {
      const user = await showCard()
      api.confirmAction.mockRejectedValue(new ApiError(400, 'This preview has expired. Please ask me again.'))
      await user.click(screen.getByRole('button', { name: 'Confirm' }))
      expect(await screen.findByRole('alert')).toHaveTextContent('This preview has expired')
      expect(screen.queryByRole('button', { name: 'Confirm' })).not.toBeInTheDocument()
    })

    it('lets the user try again after a lost connection', async () => {
      const user = await showCard()
      api.confirmAction.mockRejectedValueOnce(new ApiError(0, 'Cannot reach the server. Check your connection and try again.'))
      await user.click(screen.getByRole('button', { name: 'Confirm' }))
      expect(await screen.findByRole('alert')).toHaveTextContent('Cannot reach the server')
      api.confirmAction.mockResolvedValueOnce(submitted)
      await user.click(screen.getByRole('button', { name: 'Confirm' }))
      expect(await screen.findByText(/Reference #12/)).toBeInTheDocument()
    })

    it('signs out of the UI when the session expired during Confirm', async () => {
      const user = await showCard()
      api.confirmAction.mockRejectedValue(new ApiError(401, 'Not authenticated. Please sign in.'))
      await user.click(screen.getByRole('button', { name: 'Confirm' }))
      await waitFor(() => expect(sessionExpired).toHaveBeenCalled())
    })

    it('shows question replies as ordinary messages with no card', async () => {
      api.sendMessage.mockResolvedValue(reply('Sure. What is the reason for your request?', { outcome: 'action_needs_info', message: { id: 8, role: 'assistant', content: 'Sure. What is the reason for your request?', citations: [], created_at: '2026-01-01T00:00:00Z' } }))
      render(<ChatPage />)
      await ask('I want to work from home next Monday.')
      expect(await screen.findByText('Sure. What is the reason for your request?')).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Confirm' })).not.toBeInTheDocument()
    })

    it('renders card values as plain text, never HTML', async () => {
      api.sendMessage.mockResolvedValue(previewReply({ action: { ...card, fields: [{ label: 'Reason', value: '<img src=x onerror=alert(1)>' }] } }))
      const { container } = render(<ChatPage />)
      await ask('x')
      await screen.findByText(/<img src=x/)
      expect(container.querySelector('img')).toBeNull()
    })

    it('a reloaded conversation shows the saved text without buttons', async () => {
      api.listConversations.mockResolvedValue([{ id: 'd'.repeat(32), title: 'Wfh', updated_at: '2026-01-01T00:00:00Z' }])
      api.getConversation.mockResolvedValue({ id: 'd'.repeat(32), title: 'Wfh', messages: [
        { id: 1, role: 'user', content: 'wfh', citations: [], created_at: '2026-01-01T00:00:00Z' },
        { id: 2, role: 'assistant', content: 'Here are your request details.\nDate: Monday', citations: [], created_at: '2026-01-01T00:00:00Z' },
      ] })
      render(<ChatPage />)
      await userEvent.setup().click(await screen.findByRole('button', { name: 'Wfh' }))
      expect(await screen.findByText(/Here are your request details/)).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Confirm' })).not.toBeInTheDocument()
    })
  })
})
