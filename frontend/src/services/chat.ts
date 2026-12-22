import { api } from './api'
import type { ChatResponse, ConversationDetail, ConversationSummary } from '../types'

export const chatApi = {
  /** Only the message (and optional conversation id) is sent: identity and role come from the session cookie. */
  sendMessage: (message: string, conversationId: string | null) =>
    api.post<ChatResponse>('/api/chat', { message, ...(conversationId ? { conversation_id: conversationId } : {}) }),
  listConversations: () => api.get<ConversationSummary[]>('/api/chat/conversations'),
  getConversation: (id: string) => api.get<ConversationDetail>(`/api/chat/conversations/${id}`),
  deleteConversation: (id: string) => api.del(`/api/chat/conversations/${id}`),
  status: () => api.get<{ assistant_available: boolean }>('/api/chat/status'),
}
