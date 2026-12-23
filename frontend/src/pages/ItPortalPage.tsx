import { Link } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'

export default function ItPortalPage() {
  const { user } = useAuth()
  return (
    <div className="page">
      <div className="page-inner">
        <div>
          <p className="text-sm font-medium text-brand">IT portal</p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Welcome, {user?.full_name.split(' ')[0]}!</h1>
          <p className="mt-2 max-w-xl text-sm leading-relaxed text-muted">
            This is the IT team's home in Nexora Buddy. Use the assistant to look up IT policies, security procedures and
            asset guidelines, based on the documents available to the IT team.
          </p>
        </div>

        <section className="flex flex-col gap-4 rounded-card bg-brand-soft p-6 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-[15px] font-semibold text-ink">Ask Nexora Buddy</h2>
            <p className="mt-0.5 text-sm text-muted">Incident response, MFA resets, access reviews, asset handling and more.</p>
          </div>
          <Link to="/chat" className="btn-primary shrink-0">
            Chat with Nexora Buddy
          </Link>
        </section>
      </div>
    </div>
  )
}
