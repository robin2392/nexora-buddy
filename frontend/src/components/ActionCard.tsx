import type { ActionPreview, ActionState } from '../types'

interface Props {
  action: ActionPreview
  state: ActionState
  error?: string
  requestId?: number
  onConfirm: () => void
  onCancel: () => void
}

/** A request waiting for the user's explicit decision. Plain text only: React escapes everything it shows. */
export default function ActionCard({ action, state, error, requestId, onConfirm, onCancel }: Props) {
  const busy = state === 'submitting'
  return (
    <section aria-label={action.title} className="mt-3 rounded-control border border-line bg-canvas p-4">
      <h3 className="text-sm font-semibold text-ink">{action.title}</h3>
      <dl className="mt-3 space-y-2 text-sm">
        {action.fields.map((f) => (
          <div key={f.label} className="flex flex-col gap-0.5 sm:flex-row sm:gap-3">
            <dt className="w-20 shrink-0 text-muted">{f.label}</dt>
            <dd className="min-w-0 break-words text-ink">{f.value}</dd>
          </div>
        ))}
      </dl>
      {action.notes.length > 0 && (
        <ul className="mt-3 list-disc space-y-1 pl-5 text-xs text-muted">
          {action.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}

      {error && (
        <p role="alert" className="mt-3 rounded-control bg-danger-soft px-3 py-2 text-xs text-danger">
          {error}
        </p>
      )}

      {(state === 'ready' || state === 'submitting') && (
        <div className="mt-4 flex gap-2">
          <button type="button" onClick={onConfirm} disabled={busy} className="btn-primary">
            {busy ? 'Submitting…' : 'Confirm'}
          </button>
          <button
            type="button" onClick={onCancel} disabled={busy}
            className="rounded-control border border-line bg-surface px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-canvas disabled:opacity-50"
          >
            Cancel
          </button>
        </div>
      )}
      {state === 'submitted' && (
        <p className="mt-3 text-sm font-medium text-ok">Submitted{requestId ? ` · Reference #${requestId}` : ''}</p>
      )}
      {state === 'cancelled' && <p className="mt-3 text-sm text-muted">Cancelled. Nothing was submitted.</p>}
    </section>
  )
}
