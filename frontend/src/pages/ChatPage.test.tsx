import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../services/api'
import { chatApi } from '../services/chat'
import type { ChatResponse } from '../types'
import ChatPage from './ChatPage'

vi.mock('../services/chat', () => ({
  chatApi: {
    sendMessage: vi.fn(),
    listConversations: vi.fn(),
    getConversation: vi.fn(),
    deleteConversation: vi.fn(),
    status: vi.fn(),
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
})
