import { useState, type FormEvent, type KeyboardEvent } from 'react'
import { FiSend } from 'react-icons/fi'

export const MAX_MESSAGE_CHARS = 1000

export default function ChatInput({ onSend, disabled }: { onSend: (text: string) => void; disabled: boolean }) {
  const [text, setText] = useState('')
  const canSend = !disabled && text.trim().length > 0

  function submit(e?: FormEvent) {
    e?.preventDefault()
    if (!canSend) return
    onSend(text)
    setText('')
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      submit()
    }
  }

  return (
    <form onSubmit={submit} className="border-t border-slate-200 bg-white p-3 sm:p-4">
      <div className="mx-auto max-w-3xl">
        <div className="flex items-center gap-2">
          <label htmlFor="chat-message" className="sr-only">
            Your question
          </label>
          <textarea
            id="chat-message"
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKeyDown}
            maxLength={MAX_MESSAGE_CHARS}
            rows={2}
            placeholder="Ask about leave, working from home, IT access, assets, onboarding…"
            className="flex-1 resize-none rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none focus:ring-1 focus:ring-indigo-500"
          />
          <button
            type="submit"
            disabled={!canSend}
            aria-label="Send"
            title="Send"
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-indigo-600 text-white shadow-sm transition-colors hover:bg-indigo-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:bg-slate-300"
          >
            <FiSend className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>
        <p className="mt-0.5 pr-14 text-right text-xs text-slate-400">
          {text.length}/{MAX_MESSAGE_CHARS}
        </p>
      </div>
    </form>
  )
}
