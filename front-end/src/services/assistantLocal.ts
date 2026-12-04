import { MESSAGE_LIMIT, type ChatMessage, type ChatRepository, type Conversation } from '../types/assistant'

interface SavedConversation extends Conversation {
  messages: ChatMessage[]
  requests: Record<string, { content: string; message_ids: string[] }>
}

export class ChatStorageError extends Error {}

// Development adapter; account-separated keys are not an authorization boundary.
export function createLocalChatRepository(storage: Pick<Storage, 'getItem' | 'setItem'>): ChatRepository {
  function read(userId: number): SavedConversation[] {
    try {
      const raw = storage.getItem(`agent-workspace:chat:v1:${userId}`)
      if (!raw) return []
      const saved = JSON.parse(raw)
      if (saved.version !== 1 || !Array.isArray(saved.conversations) || !saved.conversations.every((item: SavedConversation) =>
        item && typeof item.id === 'string' && typeof item.title === 'string' && typeof item.preview === 'string'
        && Number.isInteger(item.message_count) && typeof item.created_at === 'string' && typeof item.updated_at === 'string'
        && Array.isArray(item.messages) && item.message_count === item.messages.length
        && item.messages.every(message => message && typeof message.id === 'string' && typeof message.content === 'string'
          && typeof message.created_at === 'string' && ['user', 'assistant'].includes(message.role))
        && item.requests && typeof item.requests === 'object' && !Array.isArray(item.requests)
        && Object.values(item.requests).every(request => request && typeof request.content === 'string'
          && Array.isArray(request.message_ids) && request.message_ids.every(id => typeof id === 'string')))) throw new Error('Invalid chat storage')
      return saved.conversations
    } catch {
      throw new ChatStorageError('无法读取本地历史记录，请检查浏览器存储设置。现有记录未被覆盖。')
    }
  }

  function write(userId: number, conversations: SavedConversation[]) {
    try {
      storage.setItem(`agent-workspace:chat:v1:${userId}`, JSON.stringify({ version: 1, conversations }))
    } catch {
      throw new ChatStorageError('历史记录保存失败，浏览器存储可能已满或被禁用，请检查后重试。')
    }
  }

  function summary(item: SavedConversation): Conversation {
    const { messages: _messages, requests: _requests, ...conversation } = item
    return conversation
  }

  return {
    async list(userId, cursor) {
      const items = read(userId).sort((a, b) => b.updated_at.localeCompare(a.updated_at) || b.id.localeCompare(a.id))
      const start = cursor ? Math.max(0, items.findIndex(item => item.id === cursor) + 1) : 0
      const page = items.slice(start, start + 20)
      return { items: page.map(summary), next_cursor: start + page.length < items.length ? page.at(-1)!.id : null }
    },
    async messages(userId, conversationId, before) {
      const conversation = read(userId).find(item => item.id === conversationId)
      if (!conversation) throw new ChatStorageError('这段对话不存在，请刷新历史记录。')
      const end = before ? conversation.messages.findIndex(message => message.id === before) : conversation.messages.length
      if (end < 0) throw new ChatStorageError('历史消息位置已失效，请重新打开对话。')
      const start = Math.max(0, end - 50)
      const messages = conversation.messages.slice(start, end)
      return { conversation: summary(conversation), messages, previous_cursor: start > 0 ? messages[0]!.id : null }
    },
    async send(userId, conversationId, input) {
      const content = input.content.trim()
      if (!content || input.content.length > MESSAGE_LIMIT) throw new ChatStorageError('请输入 1–4000 字符的消息。')
      const conversations = read(userId)
      let conversation = conversationId
        ? conversations.find(item => item.id === conversationId)
        : conversations.find(item => Object.hasOwn(item.requests, input.request_id))
      if (conversationId && !conversation) throw new ChatStorageError('这段对话不存在，请刷新历史记录。')
      const previous = conversation && Object.hasOwn(conversation.requests, input.request_id) ? conversation.requests[input.request_id] : undefined
      if (previous && conversation) {
        if (previous.content !== content) throw new ChatStorageError('重试内容与原消息不一致，请重新发送。')
        return { conversation: summary(conversation), messages: conversation.messages.filter(message => previous.message_ids.includes(message.id)) }
      }
      const now = new Date().toISOString()
      if (!conversation) {
        conversation = { id: crypto.randomUUID(), title: Array.from(content).slice(0, 24).join(''), preview: '', message_count: 0, created_at: now, updated_at: now, messages: [], requests: {} }
        conversations.push(conversation)
      }
      const messages: ChatMessage[] = [
        { id: crypto.randomUUID(), role: 'user', content, created_at: now },
        { id: crypto.randomUUID(), role: 'assistant', content: '模型暂未接入', created_at: now },
      ]
      conversation.messages.push(...messages)
      conversation.preview = Array.from(content).slice(0, 80).join('')
      conversation.message_count = conversation.messages.length
      conversation.updated_at = now
      conversation.requests[input.request_id] = { content, message_ids: messages.map(message => message.id) }
      write(userId, conversations)
      return { conversation: summary(conversation), messages }
    },
  }
}
