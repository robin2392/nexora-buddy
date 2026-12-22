import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'

const ROLE_LABEL = { EMPLOYEE: 'Employee', HR: 'HR', IT: 'IT' } as const

export default function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  async function onLogout() {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-4 py-2.5">
        <div className="flex items-center gap-6">
          <span className="text-base font-semibold text-indigo-700">Nexora Buddy</span>
          <nav aria-label="Main">
            <NavLink
              to="/chat"
              className={({ isActive }) =>
                `rounded-md px-2 py-1 text-sm ${isActive ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-slate-600 hover:bg-slate-100'}`
              }
            >
              Assistant
            </NavLink>
          </nav>
        </div>
        <div className="flex items-center gap-3 text-sm">
          <span className="hidden text-slate-600 sm:inline">{user?.full_name}</span>
          {user && (
            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
              {ROLE_LABEL[user.role]}
            </span>
          )}
          <button onClick={onLogout} className="rounded-md px-2 py-1 text-slate-600 hover:bg-slate-100">
            Sign out
          </button>
        </div>
      </header>
      <main className="min-h-0 flex-1">
        <Outlet />
      </main>
    </div>
  )
}
