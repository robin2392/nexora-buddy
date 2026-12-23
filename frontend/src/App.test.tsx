import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { ApiError, api } from './services/api'
import { authApi } from './services/auth'
import type { User } from './types'

// The real AuthProvider, router, guards, layout, login page and portal pages run. Only the network and the heavy chat page
// are stubbed. Rendering <App/> afresh at a URL is what a browser refresh does: the session is restored from /api/auth/me.
vi.mock('./services/auth', () => ({ authApi: { me: vi.fn(), login: vi.fn(), logout: vi.fn() } }))
vi.mock('./services/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('./services/api')>()), api: { get: vi.fn() } }))
vi.mock('./pages/ChatPage', () => ({ default: () => <p>chat page</p> }))

const auth = vi.mocked(authApi)
const get = vi.mocked(api.get)

const PEOPLE = {
  EMPLOYEE: { id: 1, email: 'priya.nair@nexora.example', full_name: 'Priya Nair', role: 'EMPLOYEE' },
  HR: { id: 4, email: 'sneha.kapoor@nexora.example', full_name: 'Sneha Kapoor', role: 'HR' },
  IT: { id: 5, email: 'vikram.singh@nexora.example', full_name: 'Vikram Singh', role: 'IT' },
} as unknown as Record<string, User>

const DASHBOARD = {
  welcome: 'Welcome to Nexora, Priya!',
  progress: { done: 2, total: 8, percent: 25 },
  checklist: [{ id: 1, title: 'Sign employment contract', description: '', owner_department: 'Human Resources', is_done: true }],
  upcoming_meetings: [{ id: 1, title: 'Welcome session with HR', with_person: 'Sneha Kapoor', scheduled_for: '2030-01-01T10:00:00Z' }],
}
const HR_ROWS = [
  { user_id: 1, full_name: 'Priya Nair', department: 'Engineering', job_title: 'Software Engineer', join_date: '2026-01-01', progress: { done: 2, total: 8, percent: 25 } },
]

// What each landing page shows, so a test can tell which page it ended up on.
const LANDING = { EMPLOYEE: 'Welcome to Nexora, Priya!', HR: 'HR portal', IT: 'Welcome, Vikram!' } as const
const HOME_PATH = { EMPLOYEE: '/employee/home', HR: '/hr', IT: '/it' } as const
const ROLES = ['EMPLOYEE', 'HR', 'IT'] as const

function visit(path: string, role?: string) {
  window.history.pushState({}, '', path)
  if (role) auth.me.mockResolvedValue(PEOPLE[role])
  else auth.me.mockRejectedValue(new ApiError(401, 'Not authenticated. Please sign in.'))
  return render(<App />)
}

beforeEach(() => {
  vi.clearAllMocks()
  get.mockImplementation(async (path: string) => (path === '/api/employee/dashboard' ? DASHBOARD : HR_ROWS) as never)
})

describe('signing in lands on the role home', () => {
  it.each(ROLES)('%s', async (role) => {
    auth.login.mockResolvedValue(PEOPLE[role])
    visit('/login')
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText('Email'), PEOPLE[role].email)
    await user.type(screen.getByLabelText('Password'), 'Welcome@123')
    await user.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText(LANDING[role])).toBeInTheDocument()
    expect(window.location.pathname).toBe(HOME_PATH[role])
  })
})

describe('route protection', () => {
  it.each(ROLES)('%s can open the shared assistant at /chat', async (role) => {
    visit('/chat', role)
    expect(await screen.findByText('chat page')).toBeInTheDocument()
  })

  it.each(ROLES.flatMap((role) => ROLES.map((target) => [role, target] as const)))(
    '%s opening the %s portal URL',
    async (role, target) => {
      visit(HOME_PATH[target], role)
      // Everyone ends on their own landing page; only the matching role actually sees the requested one.
      expect(await screen.findByText(LANDING[role])).toBeInTheDocument()
      expect(window.location.pathname).toBe(HOME_PATH[role])
      if (role !== target) {
        expect(screen.queryByText(LANDING[target])).not.toBeInTheDocument()
        // The other role's data was never even requested.
        const targetApi = { EMPLOYEE: '/api/employee/dashboard', HR: '/api/hr/onboarding', IT: null }[target]
        if (targetApi) expect(get).not.toHaveBeenCalledWith(targetApi)
      }
    },
  )

  it.each(ROLES)('%s: / goes to the role home', async (role) => {
    visit('/', role)
    expect(await screen.findByText(LANDING[role])).toBeInTheDocument()
    expect(window.location.pathname).toBe(HOME_PATH[role])
  })

  it('an unknown path goes to the role home', async () => {
    visit('/no/such/page', 'HR')
    expect(await screen.findByText('HR portal')).toBeInTheDocument()
    expect(window.location.pathname).toBe('/hr')
  })

  it('an unrecognised role falls back to the assistant and cannot open any portal', async () => {
    auth.me.mockResolvedValue({ ...PEOPLE.IT, role: 'CONTRACTOR' } as unknown as User)
    window.history.pushState({}, '', '/hr')
    render(<App />)
    expect(await screen.findByText('chat page')).toBeInTheDocument()
    expect(window.location.pathname).toBe('/chat')
  })

  it.each(['/hr', '/it', '/employee/home', '/chat'])('signed out, %s goes to the login page', async (path) => {
    visit(path)
    expect(await screen.findByLabelText('Email')).toBeInTheDocument()
    expect(window.location.pathname).toBe('/login')
  })

  it('a signed-in user visiting /login is sent to their home', async () => {
    visit('/login', 'IT')
    expect(await screen.findByText('Welcome, Vikram!')).toBeInTheDocument()
    expect(window.location.pathname).toBe('/it')
  })
})

describe('refreshing a portal page', () => {
  it.each(ROLES)('keeps the %s signed in on the same page', async (role) => {
    visit(HOME_PATH[role], role)
    expect(screen.getByText('Loading…')).toBeInTheDocument() // waits for the session check, no redirect to login
    expect(await screen.findByText(LANDING[role])).toBeInTheDocument()
    expect(auth.me).toHaveBeenCalledTimes(1)
    expect(window.location.pathname).toBe(HOME_PATH[role])
    expect(screen.queryByLabelText('Email')).not.toBeInTheDocument()
  })
})

describe('shared navigation', () => {
  it.each(ROLES)('%s sees a Home link to their own page and a Buddy link to /chat', async (role) => {
    visit(HOME_PATH[role], role)
    await screen.findByText(LANDING[role])
    const nav = screen.getByRole('navigation', { name: 'Main' })
    expect(nav.querySelector('a[href="' + HOME_PATH[role] + '"]')).toHaveTextContent('Home')
    expect(nav.querySelector('a[href="/chat"]')).toHaveTextContent('Buddy')
  })

  it.each([['EMPLOYEE', 'PN'], ['HR', 'SK'], ['IT', 'VS']] as const)(
    '%s sees a round avatar with initials (%s) instead of the full name',
    async (role, letters) => {
      visit(HOME_PATH[role], role)
      await screen.findByText(LANDING[role])
      const header = within(screen.getByRole('banner'))
      const avatar = header.getByRole('img', { name: PEOPLE[role].full_name })
      expect(avatar).toHaveTextContent(letters)
      expect(avatar).toHaveClass('rounded-full', 'bg-brand', 'text-white')
      expect(header.queryByText(PEOPLE[role].full_name)).not.toBeInTheDocument()
    },
  )

  it('Sign out is an icon-only button that signs the user out and returns to the login page', async () => {
    auth.logout.mockResolvedValue(undefined)
    visit('/it', 'IT')
    await screen.findByText('Welcome, Vikram!')
    const button = screen.getByRole('button', { name: 'Sign out' })
    expect(button).toHaveTextContent('') // no visible text, just the icon
    expect(button.querySelector('svg')).not.toBeNull()
    await userEvent.setup().click(button)
    expect(auth.logout).toHaveBeenCalledTimes(1)
    expect(await screen.findByLabelText('Email')).toBeInTheDocument()
    expect(window.location.pathname).toBe('/login')
  })

  it('Buddy opens the assistant from a portal page', async () => {
    visit('/hr', 'HR')
    await screen.findByText('HR portal')
    await userEvent.setup().click(screen.getByRole('link', { name: 'Buddy' }))
    expect(await screen.findByText('chat page')).toBeInTheDocument()
    await userEvent.setup().click(screen.getByRole('link', { name: 'Home' }))
    expect(await screen.findByText('HR portal')).toBeInTheDocument()
  })
})
