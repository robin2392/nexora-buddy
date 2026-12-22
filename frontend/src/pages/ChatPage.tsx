import { useEffect, useRef, useState } from 'react'
import ChatInput from '../components/ChatInput'
import ConversationSidebar from '../components/ConversationSidebar'
import MessageBubble from '../components/MessageBubble'
import TypingIndicator from '../components/TypingIndicator'
import { useAuth } from '../hooks/useAuth'
import { useChat } from '../hooks/useChat'

const SUGGESTIONS = [
  'How many days of annual leave do I get?',
  'How many days can I work from home each week?',
  'How do I request software access?',
  'What should I do on my first day?',
]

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
      <aside className="hidden w-64 shrink-0 border-r border-slate-200 bg-white md:block">{sidebar}</aside>
      {sidebarOpen && (
        <div className="fixed inset-0 z-20 md:hidden" role="dialog" aria-label="Conversations">
          <div className="absolute inset-0 bg-black/30" onClick={() => setSidebarOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 bg-white shadow-xl">{sidebar}</aside>
        </div>
      )}

      <section className="flex min-w-0 flex-1 flex-col" aria-label="Chat">
        <div className="flex items-center gap-2 border-b border-slate-200 bg-white px-3 py-2 md:hidden">
          <button onClick={() => setSidebarOpen(true)} className="rounded-md px-2 py-1 text-sm text-slate-600 hover:bg-slate-100">
            ☰ Conversations
          </button>
        </div>

        {chat.assistantAvailable === false && (
          <p role="status" className="bg-amber-50 px-4 py-2 text-center text-sm text-amber-800">
            The assistant is offline right now. You can still read earlier conversations.
          </p>
        )}

        <div className="min-h-0 flex-1 overflow-y-auto px-3 py-4 sm:px-6" aria-live="polite">
          <div className="mx-auto max-w-3xl space-y-4">
            {chat.messages.length === 0 && (
              <div className="pt-8 text-center">
                <h2 className="text-lg font-semibold text-slate-800">
                  Hi {user?.full_name.split(' ')[0]}, how can I help?
                </h2>
                <p className="mt-1 text-sm text-slate-500">
                  I answer questions about Nexora policies and onboarding, using the documents you have access to.
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-2">
                  {SUGGESTIONS.map((s) => (
                    <button
                      key={s} onClick={() => void chat.send(s)} disabled={chat.sending}
                      className="rounded-full border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-700 hover:border-indigo-400 hover:text-indigo-700 disabled:opacity-50"
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            )}

            {chat.messages.map((m) => (
              <MessageBubble key={m.id} message={m} />
            ))}

            {chat.sending && <TypingIndicator />}

            {chat.error && (
              <div role="alert" className="flex items-center justify-between gap-3 rounded-lg bg-red-50 px-4 py-2.5 text-sm text-red-800 ring-1 ring-red-200">
                <span>{chat.error}</span>
                {chat.canRetry && (
                  <button onClick={() => void chat.retry()} className="shrink-0 rounded-md bg-red-600 px-3 py-1 text-xs font-medium text-white hover:bg-red-700">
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
