import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../services/api'

interface Row {
  user_id: number
  full_name: string
  department: string
  job_title: string
  join_date: string
  progress: { done: number; total: number; percent: number }
}

/** Subtle status next to the progress bar, derived from the numbers the API already returns. */
function status(p: Row['progress']) {
  if (p.total > 0 && p.done === p.total) return { label: 'Complete', style: 'bg-ok-soft text-ok' }
  if (p.done === 0) return { label: 'Not started', style: 'bg-canvas text-muted' }
  return { label: 'In progress', style: 'bg-brand-soft text-brand' }
}

// Table cell: a normal cell from the md breakpoint up; on phones each row becomes a small card with "label  value" lines.
const cell =
  "flex items-center justify-between gap-4 py-1 before:text-xs before:uppercase before:tracking-wide before:text-muted before:content-[attr(data-label)] " +
  "md:table-cell md:px-4 md:py-3.5 md:before:content-none"

export default function HrPortalPage() {
  const [rows, setRows] = useState<Row[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api
      .get<Row[]>('/api/hr/onboarding')
      .then(setRows)
      .catch((e) => setError(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.'))
  }, [])

  return (
    <div className="page">
      <div className="page-inner max-w-5xl">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-ink">HR portal</h1>
            <p className="mt-1 text-sm text-muted">Onboarding progress of new employees.</p>
          </div>
          <Link to="/chat" className="btn-primary shrink-0 self-start sm:self-auto">
            Chat with Nexora Buddy
          </Link>
        </div>

        {error && (
          <p role="alert" className="alert-error">
            {error}
          </p>
        )}
        {!rows && !error && <p className="text-sm text-muted">Loading…</p>}

        {rows && (
          <div className="card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm md:min-w-[40rem]">
                <thead className="hidden border-b border-line bg-canvas text-xs uppercase tracking-wide text-muted md:table-header-group">
                  <tr>
                    <th className="px-4 py-3 font-medium">Employee</th>
                    <th className="px-4 py-3 font-medium">Department</th>
                    <th className="px-4 py-3 font-medium">Job title</th>
                    <th className="px-4 py-3 font-medium">Joined</th>
                    <th className="px-4 py-3 font-medium">Onboarding progress</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {rows.map((r) => {
                    const s = status(r.progress)
                    return (
                      <tr key={r.user_id} className="block px-4 py-3.5 transition-colors hover:bg-canvas/70 md:table-row md:p-0">
                        <td className="block pb-1.5 text-[15px] font-medium text-ink md:table-cell md:px-4 md:py-3.5 md:text-sm">{r.full_name}</td>
                        <td data-label="Department" className={`${cell} text-muted`}>{r.department}</td>
                        <td data-label="Job title" className={`${cell} text-muted`}>{r.job_title}</td>
                        <td data-label="Joined" className={`${cell} whitespace-nowrap text-muted`}>{r.join_date}</td>
                        <td data-label="Progress" className={cell}>
                          <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-1.5 md:justify-start">
                            <div className="progress-track w-24 shrink-0">
                              <div className="progress-bar" style={{ width: `${r.progress.percent}%` }} />
                            </div>
                            <span className="whitespace-nowrap text-xs text-muted">
                              {r.progress.done}/{r.progress.total} ({r.progress.percent}%)
                            </span>
                            <span className={`badge ${s.style}`}>{s.label}</span>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                  {rows.length === 0 && (
                    <tr>
                      <td colSpan={5} className="block px-4 py-6 text-center text-muted md:table-cell">
                        No employees to show.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
