import type { UiMessage } from '../types'
import CitationList from './CitationList'

export default function MessageBubble({ message }: { message: UiMessage }) {
  const isUser = message.role === 'user'
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm shadow-sm sm:max-w-[75%] ${
          isUser
            ? message.failed
              ? 'bg-red-50 text-red-900 ring-1 ring-red-300'
              : 'bg-indigo-600 text-white'
            : 'bg-white text-slate-800 ring-1 ring-slate-200'
        }`}
        data-testid={isUser ? 'user-message' : 'assistant-message'}
      >
        {/* React escapes text; whitespace-pre-wrap keeps the model's line breaks. No HTML is ever injected. */}
        <p className="whitespace-pre-wrap break-words">{message.content}</p>
        {message.failed && <p className="mt-1 text-xs">Not sent.</p>}
        {!isUser && <CitationList citations={message.citations} />}
      </div>
    </div>
  )
}
