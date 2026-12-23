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
    <form onSubmit={submit} className="border-t border-line bg-surface p-3 sm:p-4">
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
            className="input flex-1 resize-none"
          />
          <button
            type="submit"
            disabled={!canSend}
            aria-label="Send"
            title="Send"
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-brand text-white transition-colors hover:bg-brand-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-brand/40 focus-visible:ring-offset-2 disabled:cursor-not-allowed disabled:bg-line disabled:text-muted"
          >
            <FiSend className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>
        <p className="mt-1 pr-14 text-right text-xs text-muted/70">
          {text.length}/{MAX_MESSAGE_CHARS}
        </p>
      </div>
    </form>
  )
}
