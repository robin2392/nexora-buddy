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

/** A request preview from the assistant. `token` is the only thing sent back when the user presses Confirm. */
export interface ActionPreview {
  kind: string
  title: string
  intro: string
  fields: { label: string; value: string }[]
  notes: string[]
  token: string
  expires_at: string
}

/** ready -> submitting -> submitted | cancelled | failed. A network error returns the card to ready with a message. */
export type ActionState = 'ready' | 'submitting' | 'submitted' | 'cancelled' | 'failed'

/** A message as shown in the UI: server messages plus optimistic/failed local ones. */
export interface UiMessage extends Omit<ChatMessage, 'id'> {
  id: number | string
  outcome?: string
  failed?: boolean
  action?: ActionPreview
  actionState?: ActionState
  actionError?: string
  actionRequestId?: number
}

export interface ConfirmResponse {
  request: { id: number; type: string; status: string; summary: string; assigned_role: string }
  message: ChatMessage | null
  already_submitted: boolean
}

export interface ChatResponse {
  conversation_id: string
  message: ChatMessage
  outcome: string
  prompt_version: string
  request_id: string
  latency_ms: number
  action?: ActionPreview | null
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
