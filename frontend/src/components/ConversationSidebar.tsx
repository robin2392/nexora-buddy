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
        className="rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium text-white hover:bg-indigo-700"
      >
        New conversation
      </button>
      <ul className="mt-1 flex-1 space-y-1 overflow-y-auto">
        {conversations.length === 0 && <li className="px-2 py-1 text-xs text-slate-400">No conversations yet.</li>}
        {conversations.map((c) => (
          <li key={c.id} className="group flex items-center gap-1">
            <button
              onClick={() => onOpen(c.id)}
              aria-current={c.id === activeId ? 'true' : undefined}
              className={`flex-1 truncate rounded-md px-2 py-1.5 text-left text-sm ${
                c.id === activeId ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-slate-700 hover:bg-slate-100'
              }`}
              title={c.title}
            >
              {c.title}
            </button>
            <button
              onClick={() => onDelete(c.id)}
              aria-label={`Delete conversation ${c.title}`}
              className="rounded px-1.5 py-1 text-xs text-slate-400 hover:bg-red-50 hover:text-red-600"
            >
              ✕
            </button>
          </li>
        ))}
      </ul>
    </nav>
  )
}
