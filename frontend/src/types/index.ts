export type Role = 'EMPLOYEE' | 'HR' | 'IT'

const ROLE_HOME: Record<string, string> = { EMPLOYEE: '/employee/home', HR: '/hr', IT: '/it' }

/** Landing page for a role. Anything unrecognised falls back to the shared assistant, which every role may open. */
export const homePath = (role?: string): string => ROLE_HOME[role ?? ''] ?? '/chat'

export interface User {
  id: number
  email: string
  full_name: string
  role: Role
  department: string
  job_title: string
  manager_name: string | null
  join_date: string
}

export interface Citation {
  ref: number
  document_id: string
  document_name: string
  page: number | null
  version: string
  chunk_index: number
  snippet: string
}

export interface ChatMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
  created_at: string
}

/** A message as shown in the UI: server messages plus optimistic/failed local ones. */
export interface UiMessage extends Omit<ChatMessage, 'id'> {
  id: number | string
  outcome?: string
  failed?: boolean
}

export interface ChatResponse {
  conversation_id: string
  message: ChatMessage
  outcome: string
  prompt_version: string
  request_id: string
  latency_ms: number
}

export interface ConversationSummary {
  id: string
  title: string
  updated_at: string
}

export interface ConversationDetail {
  id: string
  title: string
  messages: ChatMessage[]
}
