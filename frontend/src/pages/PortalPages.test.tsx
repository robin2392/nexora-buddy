import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, api } from '../services/api'
import EmployeeHomePage from './EmployeeHomePage'
import HrPortalPage from './HrPortalPage'
import ItPortalPage from './ItPortalPage'

vi.mock('../services/api', async (importOriginal) => ({ ...(await importOriginal<typeof import('../services/api')>()), api: { get: vi.fn() } }))
vi.mock('../hooks/useAuth', () => ({ useAuth: () => ({ user: { full_name: 'Vikram Singh', role: 'IT' } }) }))

const get = vi.mocked(api.get)
const show = (page: React.ReactNode) => render(<MemoryRouter>{page}</MemoryRouter>)

beforeEach(() => vi.clearAllMocks())

describe('EmployeeHomePage', () => {
  it('shows the welcome, progress, checklist, meetings and a link to Buddy from the dashboard endpoint', async () => {
    get.mockResolvedValue({
      welcome: 'Welcome to Nexora, Priya!',
      progress: { done: 1, total: 2, percent: 50 },
      checklist: [
        { id: 1, title: 'Sign employment contract', description: '', owner_department: 'Human Resources', is_done: true },
        { id: 2, title: 'Collect laptop and ID badge', description: '', owner_department: 'Information Technology', is_done: false },
      ],
      upcoming_meetings: [{ id: 1, title: 'Welcome session with HR', with_person: 'Sneha Kapoor', scheduled_for: '2030-01-01T10:00:00Z' }],
    })
    show(<EmployeeHomePage />)

    expect(await screen.findByRole('heading', { name: 'Welcome to Nexora, Priya!' })).toBeInTheDocument()
    expect(get).toHaveBeenCalledWith('/api/employee/dashboard')
    expect(screen.getByText('1 of 2 done (50%)')).toBeInTheDocument()
    const list = within(screen.getByRole('region', { name: 'Checklist' }))
    expect(list.getByText('Sign employment contract')).toBeInTheDocument()
    expect(list.getByText('Collect laptop and ID badge')).toBeInTheDocument()
    expect(list.getByLabelText('Done')).toBeInTheDocument()
    expect(list.getByLabelText('Not done')).toBeInTheDocument()
    expect(screen.getByText('Welcome session with HR')).toBeInTheDocument()
    expect(screen.getByText(/with Sneha Kapoor/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Chat with Nexora Buddy' })).toHaveAttribute('href', '/chat')
  })

  const dash = (over: object = {}) => ({
    welcome: 'Welcome!', progress: { done: 0, total: 0, percent: 0 }, checklist: [], upcoming_meetings: [],
    pending_requests: [], resolved_requests: [], ...over,
  })

  it('lists "Your requests" from the dashboard data, newest first, with a readable status', async () => {
    get.mockResolvedValue(dash({
      pending_requests: [{ id: 12, type: 'WFH', status: 'PENDING_APPROVAL', summary: 'Work from home: Mon 28 Dec 2026', created_at: '2026-12-23T09:00:00Z' }],
      resolved_requests: [{ id: 3, type: 'ACCESS', status: 'APPROVED', summary: 'Software access: GitHub', created_at: '2026-12-20T09:00:00Z' }],
    }))
    show(<EmployeeHomePage />)
    const region = within(await screen.findByRole('region', { name: 'Your requests' }))
    const items = region.getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[0]).toHaveTextContent('Work from home: Mon 28 Dec 2026')
    expect(items[0]).toHaveTextContent('Reference #12')
    expect(items[0]).toHaveTextContent('Pending review')
    expect(items[1]).toHaveTextContent('Software access: GitHub')
    expect(items[1]).toHaveTextContent('Approved')
    expect(get).toHaveBeenCalledTimes(1) // the existing dashboard endpoint only: no new API
  })

  it('says so when there are no requests, and shows at most five', async () => {
    get.mockResolvedValue(dash())
    const first = show(<EmployeeHomePage />)
    expect(await screen.findByText(/No requests yet/)).toBeInTheDocument()
    first.unmount()
    const many = Array.from({ length: 7 }, (_, i) => ({ id: i + 1, type: 'ASSET', status: 'PENDING_APPROVAL', summary: `Asset: Item ${i + 1}`, created_at: `2026-12-1${i}T09:00:00Z` }))
    get.mockResolvedValue(dash({ pending_requests: many }))
    show(<EmployeeHomePage />)
    const region = within(await screen.findByRole('region', { name: 'Your requests' }))
    expect(region.getAllByRole('listitem')).toHaveLength(5)
    expect(region.getByText('Asset: Item 7')).toBeInTheDocument()
    expect(region.queryByText('Asset: Item 1')).not.toBeInTheDocument()
  })

  it('says so when there are no upcoming meetings', async () => {
    get.mockResolvedValue({ welcome: 'Welcome!', progress: { done: 0, total: 0, percent: 0 }, checklist: [], upcoming_meetings: [] })
    show(<EmployeeHomePage />)
    expect(await screen.findByText('No meetings scheduled.')).toBeInTheDocument()
  })

  it('shows the error instead of a blank page when the request fails', async () => {
    get.mockRejectedValue(new ApiError(403, 'You do not have permission to perform this action.'))
    show(<EmployeeHomePage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('You do not have permission')
  })
})

describe('HrPortalPage', () => {
  it('shows a table of employees and their onboarding progress from the HR endpoint', async () => {
    get.mockResolvedValue([
      { user_id: 1, full_name: 'Priya Nair', department: 'Engineering', job_title: 'Software Engineer', join_date: '2026-01-01', progress: { done: 2, total: 8, percent: 25 } },
      { user_id: 3, full_name: 'Meera Joseph', department: 'Engineering', job_title: 'QA Engineer', join_date: '2025-11-01', progress: { done: 8, total: 8, percent: 100 } },
    ])
    show(<HrPortalPage />)

    expect(await screen.findByText('Priya Nair')).toBeInTheDocument()
    expect(get).toHaveBeenCalledWith('/api/hr/onboarding')
    for (const header of ['Employee', 'Department', 'Job title', 'Joined', 'Onboarding progress']) {
      expect(screen.getByRole('columnheader', { name: header })).toBeInTheDocument()
    }
    const row = within(screen.getByText('Priya Nair').closest('tr')!)
    expect(row.getByText('Software Engineer')).toBeInTheDocument()
    expect(row.getByText('2026-01-01')).toBeInTheDocument()
    expect(row.getByText('2/8 (25%)')).toBeInTheDocument()
    expect(screen.getByText('8/8 (100%)')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Chat with Nexora Buddy' })).toHaveAttribute('href', '/chat')
  })

  it('shows the error when the request fails', async () => {
    get.mockRejectedValue(new ApiError(403, 'You do not have permission to perform this action.'))
    show(<HrPortalPage />)
    expect(await screen.findByRole('alert')).toHaveTextContent('You do not have permission')
    expect(screen.getByRole('link', { name: 'Chat with Nexora Buddy' })).toBeInTheDocument()
  })
})

describe('ItPortalPage', () => {
  it('is a static welcome page with a link to Buddy and no data calls', () => {
    show(<ItPortalPage />)
    expect(screen.getByRole('heading', { name: 'Welcome, Vikram!' })).toBeInTheDocument()
    expect(screen.getByText('IT portal')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Chat with Nexora Buddy' })).toHaveAttribute('href', '/chat')
    expect(get).not.toHaveBeenCalled()
  })
})
