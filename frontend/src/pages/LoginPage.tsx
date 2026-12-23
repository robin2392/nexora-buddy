import { useState, type FormEvent } from 'react'
import { FiArrowRight, FiEye, FiEyeOff, FiLayers, FiLock, FiMail, FiMonitor, FiUsers } from 'react-icons/fi'
import { Navigate, useNavigate } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { ApiError } from '../services/api'
import { homePath } from '../types'

const FEATURES = [
  { label: 'Onboarding', Icon: FiUsers },
  { label: 'HR & People', Icon: FiLayers },
  { label: 'IT Services', Icon: FiMonitor },
]

/** A small, muted office building with two trees. Purely decorative. */
function BuildingIllustration() {
  // Tower windows are drawn before the front wing so the wing sits cleanly in front of them.
  const tower = [0, 1, 2, 3, 4].flatMap((c) => [0, 1, 2].map((r) => ({ x: 148 + c * 52, y: 92 + r * 40 })))
  const wing = [0, 1, 2, 3].flatMap((c) => [0, 1].map((r) => ({ x: 42 + c * 56, y: 176 + r * 44 })))
  return (
    <svg viewBox="0 0 560 320" className="h-auto w-full" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id="fade" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#f7f8fc" stopOpacity="0" />
          <stop offset="1" stopColor="#f7f8fc" stopOpacity="0.95" />
        </linearGradient>
      </defs>
      {/* back tower */}
      <rect x="128" y="60" width="300" height="240" rx="6" fill="#dedafb" />
      <rect x="128" y="60" width="300" height="10" rx="5" fill="#cfc9f6" />
      {tower.map((w) => (
        <rect key={`t${w.x}-${w.y}`} x={w.x} y={w.y} width="34" height="26" rx="3" fill="#c9c3f4" opacity="0.75" />
      ))}
      {/* front wing */}
      <rect x="20" y="150" width="236" height="150" rx="6" fill="#e9e7ff" />
      <rect x="20" y="150" width="236" height="9" rx="4.5" fill="#d6d1f9" />
      {wing.map((w) => (
        <rect key={`w${w.x}-${w.y}`} x={w.x} y={w.y} width="38" height="30" rx="3" fill="#c9c3f4" opacity="0.8" />
      ))}
      <text x="36" y="136" fontSize="26" fontWeight="600" fill="#a59de8" opacity="0.85" fontFamily="system-ui, sans-serif">
        Nexora
      </text>
      {/* entrance */}
      <rect x="298" y="236" width="30" height="64" rx="3" fill="#cfc9f6" />
      {/* trees, clear of the building */}
      <rect x="470" y="262" width="7" height="38" fill="#cfc9f6" />
      <circle cx="473" cy="248" r="30" fill="#d6d1f9" />
      <rect x="526" y="276" width="6" height="24" fill="#cfc9f6" />
      <circle cx="529" cy="266" r="22" fill="#dedafb" />
      <rect x="0" y="236" width="560" height="84" fill="url(#fade)" />
    </svg>
  )
}

export default function LoginPage() {
  const { user, loading, login } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (!loading && user) return <Navigate to={homePath(user.role)} replace />

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      const signedIn = await login(email.trim(), password)
      navigate(homePath(signedIn.role), { replace: true }) // role comes from the server's response
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not sign in. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="relative min-h-full overflow-hidden">
      {/* Soft lavender shapes. Smaller on phones. */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0">
        <div className="absolute -top-24 -right-24 h-64 w-64 rounded-full bg-brand-soft/70 sm:-top-40 sm:-right-32 sm:h-[26rem] sm:w-[26rem]" />
        <div className="absolute -top-10 -right-6 hidden h-48 w-48 rounded-full bg-brand-soft/60 sm:block lg:h-72 lg:w-72" />
        <div className="absolute -right-32 -bottom-40 hidden h-[28rem] w-[28rem] rounded-full bg-brand-soft/60 lg:block" />
        <div className="absolute bottom-0 left-0 hidden w-[min(30rem,42vw)] lg:block">
          <BuildingIllustration />
        </div>
      </div>

      <div className="relative mx-auto grid min-h-screen max-w-6xl content-center items-center gap-8 px-5 py-10 sm:px-8 lg:grid-cols-[1fr_auto_1fr] lg:gap-0 lg:px-10">
        {/* Left: portal introduction */}
        <section className="lg:pr-16">
          <div className="flex items-center gap-3">
            <span aria-hidden="true" className="flex h-11 w-11 items-center justify-center rounded-control bg-brand text-xl font-semibold text-white shadow-soft">
              N
            </span>
            <span className="text-2xl font-semibold tracking-tight text-ink">Nexora</span>
          </div>

          <h2 className="mt-8 text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
            Nexora <span className="text-brand">Company Portal</span>
          </h2>
          <p className="mt-3 max-w-md text-base leading-relaxed text-muted">
            Your gateway to onboarding, people, IT services and the Nexora Buddy assistant.
          </p>

          <ul className="mt-7 flex flex-wrap gap-3">
            {FEATURES.map(({ label, Icon }) => (
              <li
                key={label}
                className="flex min-w-[6.5rem] flex-col items-center gap-2 rounded-card border border-line/70 bg-surface/70 px-4 py-3 text-center shadow-soft backdrop-blur-sm"
              >
                <Icon className="h-5 w-5 text-brand" aria-hidden="true" />
                <span className="text-xs font-medium text-ink">{label}</span>
              </li>
            ))}
          </ul>
        </section>

        <div aria-hidden="true" className="hidden h-72 w-px self-center bg-line lg:block" />

        {/* Right: sign-in card */}
        <section className="lg:pl-16">
          <form
            onSubmit={onSubmit}
            className="card mx-auto w-full max-w-md space-y-5 p-7 shadow-[0_12px_40px_-12px_rgb(81_69_205/0.22)] sm:p-9"
          >
            <div>
              <h1 className="text-2xl font-semibold tracking-tight text-ink">Sign in to Nexora</h1>
              <p className="mt-1 text-sm text-muted">Access your company portal</p>
            </div>

            {error && (
              <p role="alert" className="alert-error">
                {error}
              </p>
            )}

            <div className="space-y-1.5">
              <label htmlFor="email" className="block text-sm font-medium text-ink">
                Email
              </label>
              <div className="relative">
                <FiMail className="pointer-events-none absolute top-1/2 left-3.5 h-[18px] w-[18px] -translate-y-1/2 text-ink" aria-hidden="true" />
                <input
                  id="email" type="email" autoComplete="username" required value={email}
                  placeholder="Enter your work email"
                  onChange={(e) => setEmail(e.target.value)}
                  className="input py-2.5 pl-11"
                />
              </div>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="password" className="block text-sm font-medium text-ink">
                Password
              </label>
              <div className="relative">
                <FiLock className="pointer-events-none absolute top-1/2 left-3.5 h-[18px] w-[18px] -translate-y-1/2 text-ink" aria-hidden="true" />
                <input
                  id="password" type={showPassword ? 'text' : 'password'} autoComplete="current-password" required value={password}
                  placeholder="Enter your password"
                  onChange={(e) => setPassword(e.target.value)}
                  className="input py-2.5 pr-11 pl-11"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  aria-pressed={showPassword}
                  className="absolute top-1/2 right-2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-full text-muted transition-colors hover:bg-canvas hover:text-ink focus-visible:ring-2 focus-visible:ring-brand/40 focus-visible:outline-none"
                >
                  {showPassword ? <FiEye className="h-[18px] w-[18px]" aria-hidden="true" /> : <FiEyeOff className="h-[18px] w-[18px]" aria-hidden="true" />}
                </button>
              </div>
            </div>

            <button type="submit" disabled={busy} className="btn-primary w-full py-3 text-[15px]">
              {busy ? 'Signing in…' : 'Sign in'}
              {!busy && <FiArrowRight className="h-4 w-4" aria-hidden="true" />}
            </button>
          </form>
        </section>
      </div>
    </div>
  )
}
