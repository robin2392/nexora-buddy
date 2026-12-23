import { FiTrash2 } from 'react-icons/fi'
import type { ConversationSummary } from '../types'

interface Props {
  conversations: ConversationSummary[]
  activeId: string | null
  onNew: () => void
  onOpen: (id: string) => void
  onDelete: (id: string) => void
}

export default function ConversationSidebar({ conversations, activeId, onNew, onOpen, onDelete }: Props) {
  return (
    <nav aria-label="Conversations" className="flex h-full flex-col gap-2 p-3">
      <button
        onClick={onNew}
        className="btn-primary w-full"
      >
        New conversation
      </button>
      <ul className="mt-2 flex-1 space-y-0.5 overflow-y-auto">
        {conversations.length === 0 && <li className="px-2 py-1 text-xs text-muted">No conversations yet.</li>}
        {conversations.map((c) => (
          <li key={c.id} className="group flex items-center gap-1">
            <button
              onClick={() => onOpen(c.id)}
              aria-current={c.id === activeId ? 'true' : undefined}
              className={`flex-1 truncate rounded-control px-2.5 py-2 text-left text-sm transition-colors ${
                c.id === activeId ? 'bg-brand-soft font-medium text-brand' : 'text-ink hover:bg-canvas'
              }`}
              title={c.title}
            >
              {c.title}
            </button>
            <button
              onClick={() => onDelete(c.id)}
              aria-label={`Delete conversation ${c.title}`}
              title="Delete conversation"
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-control text-muted transition-colors hover:bg-danger-soft hover:text-danger focus-visible:ring-2 focus-visible:ring-danger/30 focus-visible:outline-none"
            >
              <FiTrash2 className="h-4 w-4" aria-hidden="true" />
            </button>
          </li>
        ))}
      </ul>
    </nav>
  )
}
