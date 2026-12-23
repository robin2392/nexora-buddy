import { useCallback, useEffect, useRef, useState } from 'react'
import { ApiError } from '../services/api'
import { chatApi } from '../services/chat'
import type { ActionState, ConversationSummary, UiMessage } from '../types'

export function useChat(onUnauthorized: () => void) {
  const [messages, setMessages] = useState<UiMessage[]>([])
  const [conversationId, setConversationId] = useState<string | null>(null)
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [assistantAvailable, setAssistantAvailable] = useState<boolean | null>(null)
  const failedText = useRef<string | null>(null)
  const localId = useRef(0)
  const resolving = useRef(new Set<number | string>()) // cards with a Confirm/Cancel call in flight

  const handleError = useCallback(
    (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) onUnauthorized()
      setError(e instanceof ApiError ? e.message : 'Something went wrong. Please try again.')
    },
    [onUnauthorized],
  )

  const refreshConversations = useCallback(async () => {
    try {
      setConversations(await chatApi.listConversations())
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) onUnauthorized()
    }
  }, [onUnauthorized])

  useEffect(() => {
    void refreshConversations()
    chatApi
      .status()
      .then((s) => setAssistantAvailable(s.assistant_available))
      .catch(() => setAssistantAvailable(null))
  }, [refreshConversations])

  const send = useCallback(
    async (text: string) => {
      const content = text.trim()
      if (!content || sending) return
      setError(null)
      setSending(true)
      const tempId = `local-${++localId.current}`
      setMessages((m) => [...m, { id: tempId, role: 'user', content, citations: [], created_at: new Date().toISOString() }])
      try {
        const res = await chatApi.sendMessage(content, conversationId)
        failedText.current = null
        setConversationId(res.conversation_id)
        setMessages((m) => [...m, { ...res.message, outcome: res.outcome, ...(res.action ? { action: res.action, actionState: 'ready' as const } : {}) }])
        void refreshConversations()
      } catch (e) {
        failedText.current = content
        setMessages((m) => m.map((x) => (x.id === tempId ? { ...x, failed: true } : x)))
        handleError(e)
      } finally {
        setSending(false)
      }
    },
    [sending, conversationId, refreshConversations, handleError],
  )

  const patchMessage = useCallback((id: number | string, patch: Partial<UiMessage>) => {
    setMessages((m) => m.map((x) => (x.id === id ? { ...x, ...patch } : x)))
  }, [])

  /** The Confirm / Cancel buttons on a request card. Typing in the chat never does this. */
  const resolveAction = useCallback(
    async (id: number | string, kind: 'confirm' | 'cancel') => {
      const card = messages.find((x) => x.id === id)
      // A ref, not state: two clicks in the same tick must still produce one call.
      if (!card?.action || !conversationId || resolving.current.has(id)) return
      resolving.current.add(id)
      patchMessage(id, { actionState: 'submitting', actionError: undefined })
      try {
        if (kind === 'confirm') {
          const res = await chatApi.confirmAction(card.action.token, conversationId)
          patchMessage(id, { actionState: 'submitted', actionRequestId: res.request.id })
          if (res.message) setMessages((m) => [...m, { ...res.message!, outcome: 'action_submitted' }])
        } else {
          const res = await chatApi.cancelAction(card.action.token, conversationId)
          patchMessage(id, { actionState: 'cancelled' })
          setMessages((m) => [...m, { ...res.message, outcome: 'action_cancelled' }])
        }
        void refreshConversations()
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) onUnauthorized()
        const message = e instanceof ApiError ? e.message : 'Something went wrong. Please try again.'
        // A lost connection or a server error can simply be tried again; anything else (expired, invalid, a
        // policy rule) will not change by pressing the button again, so the card is closed with the reason.
        const retryable = e instanceof ApiError && (e.status === 0 || e.status >= 500)
        const next: ActionState = retryable ? 'ready' : 'failed'
        patchMessage(id, { actionState: next, actionError: message })
      } finally {
        resolving.current.delete(id)
      }
    },
    [messages, conversationId, patchMessage, refreshConversations, onUnauthorized],
  )
  const confirmAction = useCallback((id: number | string) => resolveAction(id, 'confirm'), [resolveAction])
  const cancelAction = useCallback((id: number | string) => resolveAction(id, 'cancel'), [resolveAction])

  /** Re-send the last message that failed (the failed copy is removed first). */
  const retry = useCallback(async () => {
    const text = failedText.current
    if (!text) return
    setMessages((m) => m.filter((x) => !x.failed))
    await send(text)
  }, [send])

  const newConversation = useCallback(() => {
    setMessages([])
    setConversationId(null)
    setError(null)
    failedText.current = null
  }, [])

  const openConversation = useCallback(
    async (id: string) => {
      setError(null)
      failedText.current = null
      try {
        const detail = await chatApi.getConversation(id)
        setConversationId(detail.id)
        setMessages(detail.messages)
      } catch (e) {
        handleError(e)
      }
    },
    [handleError],
  )

  const deleteConversation = useCallback(
    async (id: string) => {
      try {
        await chatApi.deleteConversation(id)
        if (id === conversationId) newConversation()
        await refreshConversations()
      } catch (e) {
        handleError(e)
      }
    },
    [conversationId, newConversation, refreshConversations, handleError],
  )

  return {
    messages, conversationId, conversations, sending, error, assistantAvailable,
    send, retry, confirmAction, cancelAction, newConversation, openConversation, deleteConversation,
    canRetry: failedText.current !== null && !sending,
  }
}
