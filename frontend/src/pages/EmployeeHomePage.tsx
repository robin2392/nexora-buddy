import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../services/api'

interface Dashboard {
  welcome: string
  progress: { done: number; total: number; percent: number }
  checklist: { id: number; title: string; description: string; owner_department: string; is_done: boolean }[]
  upcoming_meetings: { id: number; title: string; with_person: string; scheduled_for: string }[]
}

export default function EmployeeHomePage() {
  const [data, setData] = useState<Dashboard | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .get<Dashboard>('/api/employee/dashboard')
      .then(setData)
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.'))
  }, [])

  return (
    <div className="page">
      <div className="page-inner">
        {error && (
          <p role="alert" className="alert-error">
            {error}
          </p>
        )}
        {!data && !error && <p className="text-sm text-muted">Loading…</p>}

        {data && (
          <>
            <h1 className="text-2xl font-semibold tracking-tight text-ink">{data.welcome}</h1>

            <section className="flex flex-col gap-4 rounded-card bg-brand-soft p-5 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-[15px] font-semibold text-ink">Got a question about your first weeks?</h2>
                <p className="mt-0.5 text-sm text-muted">Ask about leave, working from home, IT access and more.</p>
              </div>
              <Link to="/chat" className="btn-primary shrink-0">
                Chat with Nexora Buddy
              </Link>
            </section>

            <section className="card p-5" aria-label="Onboarding progress">
              <div className="flex items-center justify-between gap-3">
                <h2 className="text-[15px] font-semibold text-ink">Onboarding progress</h2>
                {data.progress.total > 0 && data.progress.done === data.progress.total && (
                  <span className="badge bg-ok-soft text-ok">Complete</span>
                )}
              </div>
              <p className="mt-1 text-sm text-muted">
                {data.progress.done} of {data.progress.total} done ({data.progress.percent}%)
              </p>
              <div className="progress-track mt-3">
                <div className="progress-bar" style={{ width: `${data.progress.percent}%` }} />
              </div>
            </section>

            <section className="card p-5" aria-label="Checklist">
              <h2 className="text-[15px] font-semibold text-ink">Your checklist</h2>
              <ul className="mt-2 divide-y divide-line">
                {data.checklist.map((item) => (
                  <li key={item.id} className="flex items-start gap-3 py-3">
                    <span
                      aria-label={item.is_done ? 'Done' : 'Not done'}
                      className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-xs ${
                        item.is_done ? 'bg-ok-soft text-ok' : 'border border-line text-transparent'
                      }`}
                    >
                      {item.is_done ? '✓' : ''}
                    </span>
                    <div className="min-w-0">
                      <p className={`text-sm ${item.is_done ? 'text-muted line-through' : 'text-ink'}`}>{item.title}</p>
                      <p className="mt-0.5 text-xs text-muted">{item.owner_department}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </section>

            <section className="card p-5" aria-label="Upcoming meetings">
              <h2 className="text-[15px] font-semibold text-ink">Upcoming meetings</h2>
              {data.upcoming_meetings.length === 0 ? (
                <p className="mt-3 text-sm text-muted">No meetings scheduled.</p>
              ) : (
                <ul className="mt-2 divide-y divide-line">
                  {data.upcoming_meetings.map((m) => (
                    <li key={m.id} className="py-3">
                      <p className="text-sm text-ink">{m.title}</p>
                      <p className="mt-0.5 text-xs text-muted">
                        with {m.with_person} ·{' '}
                        {new Date(m.scheduled_for).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </>
        )}
      </div>
    </div>
  )
}
