/** Shown while an answer is being prepared: three bouncing dots and one friendly word. */
export default function TypingIndicator() {
  return (
    <div className="flex justify-start" role="status" aria-live="polite" data-testid="typing-indicator">
      <div className="flex items-center gap-2.5 rounded-2xl rounded-bl-md border border-line bg-surface px-4 py-3 shadow-soft">
        <span className="flex items-center gap-1" aria-hidden="true">
          {[0, 150, 300].map((delay) => (
            <span
              key={delay}
              className="h-2 w-2 animate-bounce rounded-full bg-brand/70 motion-reduce:animate-pulse"
              style={{ animationDelay: `${delay}ms` }}
            />
          ))}
        </span>
        <span className="text-sm text-muted">Thinking…</span>
      </div>
    </div>
  )
}
