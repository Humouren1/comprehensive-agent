export const MESSAGE_LIMIT = 4000

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  created_at: string
}

export interface Conversation {
  id: string
  title: string
  preview: string
  message_count: number
  created_at: string
  updated_at: string
}

export interface ConversationPage { items: Conversation[]; next_cursor: string | null }
export interface MessagePage { conversation: Conversation; messages: ChatMessage[]; previous_cursor: string | null }
export interface SendMessageInput { request_id: string; content: string }
export interface SendMessageResult { conversation: Conversation; messages: ChatMessage[] }

export interface ChatRepository {
  list(userId: number, cursor?: string): Promise<ConversationPage>
  messages(userId: number, conversationId: string, before?: string): Promise<MessagePage>
  send(userId: number, conversationId: string | null, input: SendMessageInput): Promise<SendMessageResult>
}
