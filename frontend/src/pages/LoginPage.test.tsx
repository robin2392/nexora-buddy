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
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(() => {
  vi.clearAllMocks()
  currentUser = null
})

describe('LoginPage', () => {
  it('signs in and goes to the chat', async () => {
    login.mockResolvedValue(undefined)
    renderPage()
    const user = userEvent.setup()
    await user.type(screen.getByLabelText('Email'), ' priya.nair@nexora.example ')
    await user.type(screen.getByLabelText('Password'), 'secret')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(login).toHaveBeenCalledWith('priya.nair@nexora.example', 'secret')
    expect(await screen.findByText('chat page')).toBeInTheDocument()
  })

  it('shows the server error for bad credentials and stays on the page', async () => {
    login.mockRejectedValue(new ApiError(401, 'Invalid email or password.'))
    renderPage()
    const user = userEvent.setup()
    await user.type(screen.getByLabelText('Email'), 'a@b.co')
    await user.type(screen.getByLabelText('Password'), 'wrong')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password.')
    expect(screen.queryByText('chat page')).not.toBeInTheDocument()
  })

  it('masks the password field', () => {
    renderPage()
    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password')
  })

  it('redirects away when already signed in', async () => {
    currentUser = { full_name: 'x' }
    renderPage()
    await waitFor(() => expect(screen.getByText('chat page')).toBeInTheDocument())
  })
})
