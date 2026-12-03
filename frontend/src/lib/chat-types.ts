import type { UIMessage } from "ai"

export type ChatThread = {
  id: string
  title: string | null
  created_at: string
  updated_at: string
}

export type ChatMessage = UIMessage & {
  position: number
  created_at: string
}

export type ChatSearchResult = {
  thread_id: string
  title: string | null
  message_id: string
  role: string
  excerpt: string
  created_at: string
}
