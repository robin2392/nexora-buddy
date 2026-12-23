import type { UiMessage } from '../types'
import ActionCard from './ActionCard'
import CitationList from './CitationList'

interface Props {
  message: UiMessage
  onConfirm?: () => void
  onCancel?: () => void
}

export default function MessageBubble({ message, onConfirm, onCancel }: Props) {
  const isUser = message.role === 'user'
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[88%] rounded-2xl px-4 py-3 text-[15px] leading-relaxed sm:max-w-[78%] ${
          isUser
            ? message.failed
              ? 'border border-danger/30 bg-danger-soft text-danger'
              : 'rounded-br-md bg-brand text-white'
            : 'rounded-bl-md border border-line bg-surface text-ink shadow-soft'
        }`}
        data-testid={isUser ? 'user-message' : 'assistant-message'}
      >
        {/* React escapes text; whitespace-pre-wrap keeps the model's line breaks. No HTML is ever injected. */}
        {/* A request preview shows its intro and the card; the full readable text is kept for the saved history. */}
        <p className="whitespace-pre-wrap break-words">{message.action ? message.action.intro : message.content}</p>
        {message.action && (
          <ActionCard
            action={message.action} state={message.actionState ?? 'ready'} error={message.actionError}
            requestId={message.actionRequestId} onConfirm={() => onConfirm?.()} onCancel={() => onCancel?.()}
          />
        )}
        {message.failed && <p className="mt-1 text-xs">Not sent.</p>}
        {!isUser && <CitationList citations={message.citations} />}
      </div>
    </div>
  )
}
