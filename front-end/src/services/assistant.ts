import { request, RequestError } from '../utils/request'
import { createLocalChatRepository, ChatStorageError } from './assistantLocal'
import type { ChatMessage, ChatRepository, Conversation, ConversationPage, MessagePage, SendMessageResult } from '../types/assistant'

export const chatStorageMode = import.meta.env.VITE_CHAT_STORAGE_MODE?.trim() || (import.meta.env.DEV ? 'local' : 'api')
const root = '/api/ai/conversations'

function isConversation(value: unknown): value is Conversation {
  if (!value || typeof value !== 'object') return false
  const item = value as Conversation
  return typeof item.id === 'string' && typeof item.title === 'string' && typeof item.preview === 'string'
    && Number.isInteger(item.message_count) && item.message_count >= 0
    && typeof item.created_at === 'string' && !Number.isNaN(Date.parse(item.created_at))
    && typeof item.updated_at === 'string' && !Number.isNaN(Date.parse(item.updated_at))
}

function isMessages(value: unknown): value is ChatMessage[] {
  return Array.isArray(value) && value.every(item => item && typeof item.id === 'string'
    && ['user', 'assistant'].includes(item.role) && typeof item.content === 'string'
    && typeof item.created_at === 'string' && !Number.isNaN(Date.parse(item.created_at)))
}

function unwrap(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== 'object' || !('success' in value) || value.success !== true
    || !('data' in value) || !value.data || typeof value.data !== 'object') throw new Error('Invalid chat response')
  return value.data as Record<string, unknown>
}

const apiRepository: ChatRepository = {
  async list(_userId, cursor): Promise<ConversationPage> {
    const data = unwrap(await request({ url: root, params: { limit: 20, cursor }, headers: { 'Cache-Control': 'no-cache' } }))
    if (!Array.isArray(data.items) || !data.items.every(isConversation)
      || !(data.next_cursor === null || typeof data.next_cursor === 'string')) throw new Error('Invalid conversation list')
    return { items: data.items, next_cursor: data.next_cursor }
  },
  async messages(_userId, conversationId, before): Promise<MessagePage> {
    const data = unwrap(await request({ url: `${root}/${encodeURIComponent(conversationId)}/messages`, params: { limit: 50, before }, headers: { 'Cache-Control': 'no-cache' } }))
    if (!isConversation(data.conversation) || data.conversation.id !== conversationId || !isMessages(data.messages)
      || !(data.previous_cursor === null || typeof data.previous_cursor === 'string')) throw new Error('Invalid conversation messages')
    return { conversation: data.conversation, messages: data.messages, previous_cursor: data.previous_cursor }
  },
  async send(_userId, conversationId, input): Promise<SendMessageResult> {
    const data = unwrap(await request({ url: conversationId ? `${root}/${encodeURIComponent(conversationId)}/messages` : root, method: 'POST', data: input }))
    if (!isConversation(data.conversation) || (conversationId && data.conversation.id !== conversationId)
      || !isMessages(data.messages) || data.messages.length !== 2
      || data.messages[0]?.role !== 'user' || data.messages[1]?.role !== 'assistant') throw new Error('Invalid send result')
    return { conversation: data.conversation, messages: data.messages }
  },
}

// API failures never silently switch to browser storage.
export const chatRepository: ChatRepository = chatStorageMode === 'local'
  ? createLocalChatRepository({
      getItem: key => window.localStorage.getItem(key),
      setItem: (key, value) => window.localStorage.setItem(key, value),
    })
  : apiRepository

export function chatErrorMessage(error: unknown): string {
  if (error instanceof ChatStorageError) return error.message
  if (error instanceof RequestError) {
    if (error.status === 401) return '登录已过期，请重新登录后查看或保存对话。'
    if (error.status === 403 || error.status === 404) return '对话不存在或接口暂不可用，请刷新记录或联系管理员。'
    if (error.status === 409) return '请求标识冲突，请检查消息内容后重试。'
    if (error.status === 422) return '消息不符合接口要求，请检查后重试。'
    if (error.status === 429) return '发送过于频繁，请稍后重试。'
    if (error.kind === 'timeout') return '保存请求超时，请重试。同一消息重试不会重复保存。'
    return '无法连接对话服务，请检查网络后重试。'
  }
  return '对话服务返回的数据不符合约定，请联系管理员。'
}
