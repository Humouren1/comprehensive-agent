import { computed, onScopeDispose, ref, watch } from 'vue'
import { chatErrorMessage, chatRepository } from '../services/assistant'
import { sessionUser } from '../services/session'
import { MESSAGE_LIMIT, type ChatMessage, type Conversation, type SendMessageInput } from '../types/assistant'

export { MESSAGE_LIMIT }

export function useAssistantChat() {
  const conversations = ref<Conversation[]>([])
  const activeId = ref<string | null>(null)
  const currentConversation = ref<Conversation | null>(null)
  const messages = ref<ChatMessage[]>([])
  const draft = ref('')
  const sending = ref(false)
  const loadingHistory = ref(false)
  const loadingMessages = ref(false)
  const loadingOlder = ref(false)
  const historyError = ref('')
  const messageError = ref('')
  const olderError = ref('')
  const error = ref('')
  const nextCursor = ref<string | null>(null)
  const previousCursor = ref<string | null>(null)
  const scrollRevision = ref(0)
  const drafts = new Map<string, string>()
  const pending = new Map<string, SendMessageInput>()
  const busy = computed(() => sending.value || loadingMessages.value || loadingOlder.value)
  const canSend = computed(() => Boolean(sessionUser.value && draft.value.trim())
    && draft.value.length <= MESSAGE_LIMIT && !busy.value && !loadingHistory.value && !messageError.value)
  let lifetime = 0
  let selection = 0

  function mergeConversations(items: Conversation[]) {
    const merged = new Map(conversations.value.map(item => [item.id, item]))
    items.forEach(item => merged.set(item.id, item))
    conversations.value = [...merged.values()].sort((a, b) => b.updated_at.localeCompare(a.updated_at) || b.id.localeCompare(a.id))
  }

  async function loadHistory(more = false, openLatest = false) {
    const owner = sessionUser.value?.id
    if (owner === undefined || loadingHistory.value || (more && !nextCursor.value)) return
    const epoch = lifetime
    const selected = selection
    loadingHistory.value = true
    historyError.value = ''
    try {
      const page = await chatRepository.list(owner, more ? nextCursor.value! : undefined)
      if (epoch !== lifetime) return
      if (!more) conversations.value = []
      mergeConversations(page.items)
      nextCursor.value = page.next_cursor
      if (openLatest && selected === selection && !activeId.value && !draft.value && page.items[0]) {
        await selectConversation(page.items[0].id)
      }
    } catch (cause) {
      if (epoch === lifetime) historyError.value = chatErrorMessage(cause)
    } finally {
      if (epoch === lifetime) loadingHistory.value = false
    }
  }

  async function selectConversation(id: string) {
    const owner = sessionUser.value?.id
    if (owner === undefined || busy.value) return
    drafts.set(activeId.value || 'new', draft.value)
    const selected = ++selection
    const epoch = lifetime
    activeId.value = id
    currentConversation.value = conversations.value.find(item => item.id === id) || null
    draft.value = drafts.get(id) || ''
    messages.value = []
    previousCursor.value = null
    messageError.value = ''
    olderError.value = ''
    error.value = ''
    loadingMessages.value = true
    try {
      const page = await chatRepository.messages(owner, id)
      if (epoch !== lifetime || selected !== selection) return
      currentConversation.value = page.conversation
      mergeConversations([page.conversation])
      messages.value = page.messages
      previousCursor.value = page.previous_cursor
      scrollRevision.value++
    } catch (cause) {
      if (epoch === lifetime && selected === selection) messageError.value = chatErrorMessage(cause)
    } finally {
      if (epoch === lifetime && selected === selection) loadingMessages.value = false
    }
  }

  function newConversation() {
    if (busy.value) return
    drafts.set(activeId.value || 'new', draft.value)
    selection++
    activeId.value = null
    currentConversation.value = null
    draft.value = ''
    drafts.delete('new')
    pending.delete('new')
    messages.value = []
    previousCursor.value = null
    messageError.value = ''
    olderError.value = ''
    error.value = ''
  }

  async function loadOlder() {
    const owner = sessionUser.value?.id
    if (owner === undefined || !activeId.value || !previousCursor.value || busy.value) return
    const epoch = lifetime
    loadingOlder.value = true
    olderError.value = ''
    try {
      const page = await chatRepository.messages(owner, activeId.value, previousCursor.value)
      if (epoch !== lifetime) return
      const ids = new Set(messages.value.map(message => message.id))
      messages.value = [...page.messages.filter(message => !ids.has(message.id)), ...messages.value]
      previousCursor.value = page.previous_cursor
    } catch (cause) {
      if (epoch === lifetime) olderError.value = chatErrorMessage(cause)
    } finally {
      if (epoch === lifetime) loadingOlder.value = false
    }
  }

  async function send() {
    const owner = sessionUser.value?.id
    if (owner === undefined || !canSend.value) return
    const epoch = lifetime
    const key = activeId.value || 'new'
    const content = draft.value.trim()
    const prior = pending.get(key)
    const input = prior?.content === content ? prior : { request_id: crypto.randomUUID(), content }
    pending.set(key, input)
    error.value = ''
    sending.value = true
    try {
      const result = await chatRepository.send(owner, activeId.value, input)
      if (epoch !== lifetime) return
      activeId.value = result.conversation.id
      currentConversation.value = result.conversation
      const ids = new Set(messages.value.map(message => message.id))
      messages.value.push(...result.messages.filter(message => !ids.has(message.id)))
      mergeConversations([result.conversation])
      draft.value = ''
      drafts.delete(key)
      pending.delete(key)
      scrollRevision.value++
    } catch (cause) {
      if (epoch === lifetime) error.value = chatErrorMessage(cause)
    } finally {
      if (epoch === lifetime) sending.value = false
    }
  }

  function reset() {
    lifetime++
    selection++
    conversations.value = []
    activeId.value = null
    currentConversation.value = null
    messages.value = []
    draft.value = ''
    drafts.clear()
    pending.clear()
    error.value = historyError.value = messageError.value = olderError.value = ''
    nextCursor.value = previousCursor.value = null
    sending.value = loadingHistory.value = loadingMessages.value = loadingOlder.value = false
  }

  watch(() => sessionUser.value?.id, () => {
    reset()
    void loadHistory(false, true)
  }, { immediate: true, flush: 'sync' })
  onScopeDispose(reset)

  return { conversations, activeId, currentConversation, messages, draft, sending, busy,
    loadingHistory, loadingMessages, loadingOlder, historyError, messageError, olderError, error,
    nextCursor, previousCursor, scrollRevision, canSend, send, newConversation,
    loadHistory, selectConversation, loadOlder }
}
