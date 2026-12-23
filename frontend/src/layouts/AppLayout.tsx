import { FiLogOut } from 'react-icons/fi'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { homePath } from '../types'

const ROLE_LABEL = { EMPLOYEE: 'Employee', HR: 'HR', IT: 'IT' } as const

/** First letter of the first and last name: "Sneha Kapoor" -> "SK". A single name gives one letter. */
function initials(fullName: string): string {
  const parts = fullName.trim().split(/\s+/).filter(Boolean)
  const letters = parts.length > 1 ? parts[0][0] + parts[parts.length - 1][0] : (parts[0]?.[0] ?? '')
  return letters.toUpperCase()
}

export default function AppLayout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  async function onLogout() {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex h-full flex-col">
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-line bg-surface px-3 sm:px-5">
        <div className="flex min-w-0 items-center gap-3 sm:gap-6">
          <span className="flex items-center gap-2">
            <span aria-hidden="true" className="flex h-8 w-8 items-center justify-center rounded-control bg-brand text-sm font-semibold text-white">
              N
            </span>
            <span className="hidden text-[15px] font-semibold tracking-tight text-ink sm:inline">Nexora Buddy</span>
          </span>
          <nav aria-label="Main" className="flex items-center gap-1">
            {[{ to: homePath(user?.role), label: 'Home' }, { to: '/chat', label: 'Buddy' }].map((link) => (
              <NavLink
                key={link.label}
                to={link.to}
                className={({ isActive }) =>
                  `rounded-control px-3 py-1.5 text-sm transition-colors ${
                    isActive ? 'bg-brand-soft font-medium text-brand' : 'text-muted hover:bg-canvas hover:text-ink'
                  }`
                }
              >
                {link.label}
              </NavLink>
            ))}
          </nav>
        </div>
        <div className="flex items-center gap-2.5">
          {user && (
            <span
              role="img"
              aria-label={user.full_name}
              title={user.full_name}
              className="flex h-9 w-9 items-center justify-center rounded-full bg-brand text-sm font-semibold text-white"
            >
              {initials(user.full_name)}
            </span>
          )}
          {user && <span className="badge bg-brand-soft text-brand">{ROLE_LABEL[user.role]}</span>}
          <button
            onClick={onLogout}
            aria-label="Sign out"
            title="Sign out"
            className="flex h-9 w-9 items-center justify-center rounded-full text-muted transition-colors hover:bg-canvas hover:text-ink focus-visible:ring-2 focus-visible:ring-brand/40 focus-visible:outline-none"
          >
            <FiLogOut className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>
      </header>
      <main className="min-h-0 flex-1">
        <Outlet />
      </main>
    </div>
  )
}
