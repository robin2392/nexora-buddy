import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '../services/api'
import LoginPage from './LoginPage'

const login = vi.fn()
let currentUser: unknown = null
vi.mock('../hooks/useAuth', () => ({ useAuth: () => ({ user: currentUser, loading: false, login }) }))

function renderPage() {
  return render(
    <MemoryRouter initialEntries={['/login']}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/chat" element={<p>chat page</p>} />
        <Route path="/employee/home" element={<p>employee home</p>} />
        <Route path="/hr" element={<p>hr portal</p>} />
        <Route path="/it" element={<p>it portal</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

async function submit() {
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('Email'), ' someone@nexora.example ')
  await user.type(screen.getByLabelText('Password'), 'secret')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
}

beforeEach(() => {
  vi.clearAllMocks()
  currentUser = null
})

describe('LoginPage', () => {
  it.each([
    ['EMPLOYEE', 'employee home'],
    ['HR', 'hr portal'],
    ['IT', 'it portal'],
    ['SOMETHING_ELSE', 'chat page'], // unknown role: safe fallback
  ])('after signing in as %s goes to the %s', async (role, page) => {
    login.mockResolvedValue({ full_name: 'x', role })
    renderPage()
    await submit()
    expect(login).toHaveBeenCalledWith('someone@nexora.example', 'secret')
    expect(await screen.findByText(page)).toBeInTheDocument()
  })

  it('shows the server error for bad credentials and stays on the page', async () => {
    login.mockRejectedValue(new ApiError(401, 'Invalid email or password.'))
    renderPage()
    await submit()
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password.')
    expect(screen.queryByText('chat page')).not.toBeInTheDocument()
    expect(screen.queryByText('employee home')).not.toBeInTheDocument()
  })

  it('masks the password field, and the eye button shows and hides it', async () => {
    renderPage()
    const field = screen.getByLabelText('Password')
    expect(field).toHaveAttribute('type', 'password')
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Show password' }))
    expect(field).toHaveAttribute('type', 'text')
    await user.click(screen.getByRole('button', { name: 'Hide password' }))
    expect(field).toHaveAttribute('type', 'password')
    expect(login).not.toHaveBeenCalled() // toggling never submits the form
  })

  it('is the Nexora company portal sign-in, not a Buddy-specific one', () => {
    renderPage()
    expect(screen.getByRole('heading', { name: 'Sign in to Nexora' })).toBeInTheDocument()
    expect(screen.getByText('Access your company portal')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Nexora Company Portal' })).toBeInTheDocument()
    expect(screen.getByText(/Your gateway to onboarding, people, IT services and the Nexora Buddy assistant\./)).toBeInTheDocument()
    for (const feature of ['Onboarding', 'HR & People', 'IT Services']) expect(screen.getByText(feature)).toBeInTheDocument()
    expect(screen.getByPlaceholderText('Enter your work email')).toBeInTheDocument()
    expect(screen.getByPlaceholderText('Enter your password')).toBeInTheDocument()
  })

  it.each([
    ['EMPLOYEE', 'employee home'],
    ['HR', 'hr portal'],
    ['IT', 'it portal'],
  ])('redirects a signed-in %s away from the login page to the %s', async (role, page) => {
    currentUser = { full_name: 'x', role }
    renderPage()
    await waitFor(() => expect(screen.getByText(page)).toBeInTheDocument())
  })
})
