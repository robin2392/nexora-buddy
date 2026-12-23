import { useEffect, useRef, useState } from 'react'
import ChatInput from '../components/ChatInput'
import ConversationSidebar from '../components/ConversationSidebar'
import MessageBubble from '../components/MessageBubble'
import TypingIndicator from '../components/TypingIndicator'
import { useAuth } from '../hooks/useAuth'
import { useChat } from '../hooks/useChat'

// Starter questions per role. HR and IT ones come from the documents only that team can read (HR Policy, IT Security
// Runbook); each was checked to retrieve its own document. Any other role gets the employee list.
const EMPLOYEE_SUGGESTIONS = [
  'How many days of annual leave do I get?',
  'How many days can I work from home each week?',
  'How do I request software access?',
  'What should I do on my first day?',
]
const SUGGESTIONS: Record<string, string[]> = {
  EMPLOYEE: EMPLOYEE_SUGGESTIONS,
  HR: [
    'What are the salary bands?',
    'What is the disciplinary procedure?',
    'What is the notice period?',
    'What is a performance improvement plan?',
  ],
  IT: [
    'How do I verify identity before an MFA reset?',
    'How fast must we respond to a P1 incident?',
    'What is the break-glass account procedure?',
    'How are returned laptops wiped?',
  ],
}

export default function ChatPage() {
  const { user, sessionExpired } = useAuth()
  const chat = useChat(sessionExpired)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' })
  }, [chat.messages.length, chat.sending])

  const sidebar = (
    <ConversationSidebar
      conversations={chat.conversations}
      activeId={chat.conversationId}
      onNew={() => { chat.newConversation(); setSidebarOpen(false) }}
      onOpen={(id) => { void chat.openConversation(id); setSidebarOpen(false) }}
      onDelete={(id) => void chat.deleteConversation(id)}
    />
  )

  return (
    <div className="flex h-full">
      <aside className="hidden w-64 shrink-0 border-r border-line bg-surface md:block">{sidebar}</aside>
      {sidebarOpen && (
        <div className="fixed inset-0 z-20 md:hidden" role="dialog" aria-label="Conversations">
          <div className="absolute inset-0 bg-ink/30" onClick={() => setSidebarOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-surface shadow-xl">{sidebar}</aside>
        </div>
      )}

      <section className="flex min-w-0 flex-1 flex-col" aria-label="Chat">
        <div className="flex items-center gap-2 border-b border-line bg-surface px-3 py-2 md:hidden">
          <button onClick={() => setSidebarOpen(true)} className="rounded-control px-2.5 py-1.5 text-sm text-muted transition-colors hover:bg-canvas hover:text-ink">
            ☰ Conversations
          </button>
        </div>

        {chat.assistantAvailable === false && (
          <p role="status" className="border-b border-line bg-danger-soft px-4 py-2 text-center text-sm text-danger">
            The assistant is offline right now. You can still read earlier conversations.
          </p>
        )}

        <div className="min-h-0 flex-1 overflow-y-auto px-3 py-6 sm:px-6" aria-live="polite">
          <div className="mx-auto max-w-3xl space-y-5">
            {chat.messages.length === 0 && (
              <div className="px-2 pt-10 text-center sm:pt-16">
                <h2 className="text-xl font-semibold tracking-tight text-ink">
                  Hi {user?.full_name.split(' ')[0]}, how can I help?
                </h2>
                <p className="mx-auto mt-1.5 max-w-md text-sm text-muted">
                  I answer questions about Nexora policies and onboarding, using the documents you have access to.
                </p>
                <div className="mt-6 flex flex-wrap justify-center gap-2.5">
                  {(SUGGESTIONS[user?.role ?? ''] ?? EMPLOYEE_SUGGESTIONS).map((s) => (
                    <button
                      key={s} onClick={() => void chat.send(s)} disabled={chat.sending}
                      className="rounded-full border border-line bg-surface px-4 py-2 text-left text-sm text-ink shadow-soft transition-colors hover:border-brand/40 hover:bg-brand-soft hover:text-brand disabled:opacity-50"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {chat.messages.map((m) => (
              <MessageBubble
                key={m.id} message={m}
                onConfirm={() => void chat.confirmAction(m.id)} onCancel={() => void chat.cancelAction(m.id)}
              />
            ))}

            {chat.sending && <TypingIndicator />}

            {chat.error && (
              <div role="alert" className="flex items-center justify-between gap-3 rounded-control border border-danger/20 bg-danger-soft px-4 py-2.5 text-sm text-danger">
                <span>{chat.error}</span>
                {chat.canRetry && (
                  <button onClick={() => void chat.retry()} className="shrink-0 rounded-control bg-danger px-3 py-1 text-xs font-medium text-white transition-colors hover:bg-danger/90">
                    Retry
                  </button>
                )}
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        </div>

        <ChatInput onSend={(t) => void chat.send(t)} disabled={chat.sending} />
      </section>
    </div>
  )
}
