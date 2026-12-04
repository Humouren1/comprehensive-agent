import assert from 'node:assert/strict'
import { before, after, describe, it } from 'node:test'
import { createServer } from 'vite'
import { effectScope } from 'vue'

let vite, local, api, transport, session, composable
const accountId = 101
const input = content => ({ request_id: crypto.randomUUID(), content })
function memoryStorage() {
  const values = new Map()
  return { values, getItem: key => values.get(key) ?? null, setItem: (key, value) => values.set(key, value) }
}

describe('Conversation persistence and API contract', () => {
  before(async () => {
    vite = await createServer({ configFile: false, envDir: false, logLevel: 'silent', appType: 'custom',
      server: { middlewareMode: true, watch: null, ws: false }, optimizeDeps: { noDiscovery: true, include: [] },
      define: { 'import.meta.env.VITE_CHAT_STORAGE_MODE': JSON.stringify('api') },
    })
    local = await vite.ssrLoadModule('/src/services/assistantLocal.ts')
    api = await vite.ssrLoadModule('/src/services/assistant.ts')
    transport = await vite.ssrLoadModule('/src/utils/request.ts')
    session = await vite.ssrLoadModule('/src/services/session.ts')
    composable = await vite.ssrLoadModule('/src/composables/useAssistantChat.ts')
  })
  after(async () => { await vite?.close() })

  it('persists multiple conversations across repository recreation and isolates accounts', async () => {
    const storage = memoryStorage()
    const repo = local.createLocalChatRepository(storage)
    const first = await repo.send(accountId, null, input('第一段对话'))
    const second = await repo.send(accountId, null, input('第二段对话'))
    await repo.send(accountId, first.conversation.id, input('继续第一段'))
    const restored = local.createLocalChatRepository(storage)
    assert.equal((await restored.list(accountId)).items.length, 2)
    const page = await restored.messages(accountId, first.conversation.id)
    assert.equal(page.messages.length, 4)
    assert.equal(page.messages[3].content, '模型暂未接入')
    assert.equal((await restored.messages(accountId, second.conversation.id)).messages.length, 2)
    assert.deepEqual((await restored.list(202)).items, [])
    await assert.rejects(restored.messages(202, first.conversation.id), /不存在/)
    await assert.rejects(restored.send(202, first.conversation.id, input('越权')), /不存在/)
  })

  it('deduplicates creation and append retries and rejects changed content with the same key', async () => {
    const repo = local.createLocalChatRepository(memoryStorage())
    const create = input('第一条消息')
    const first = await repo.send(accountId, null, create)
    const replay = await repo.send(accountId, null, create)
    assert.deepEqual(first, replay)
    const append = input('第二条消息')
    const result = await repo.send(accountId, first.conversation.id, append)
    assert.deepEqual(await repo.send(accountId, first.conversation.id, append), result)
    assert.equal((await repo.messages(accountId, first.conversation.id)).messages.length, 4)
    assert.equal((await repo.list(accountId)).items.length, 1)
    await assert.rejects(repo.send(accountId, first.conversation.id, { ...append, content: '不同内容' }), /不一致/)
  })

  it('paginates histories and older messages without overlapping boundaries', async () => {
    const repo = local.createLocalChatRepository(memoryStorage())
    for (let i = 0; i < 22; i++) await repo.send(accountId, null, input(`对话 ${i}`))
    const first = await repo.list(accountId)
    const next = await repo.list(accountId, first.next_cursor)
    assert.equal(first.items.length, 20)
    assert.equal(next.items.length, 2)
    assert.equal(new Set([...first.items, ...next.items].map(item => item.id)).size, 22)
    assert.equal(next.next_cursor, null)
    const id = first.items[0].id
    for (let i = 0; i < 26; i++) await repo.send(accountId, id, input(`消息 ${i}`))
    const latest = await repo.messages(accountId, id)
    const older = await repo.messages(accountId, id, latest.previous_cursor)
    assert.equal(latest.messages.length, 50)
    assert.equal(older.messages.length, 4)
    assert.equal(new Set([...older.messages, ...latest.messages].map(item => item.id)).size, 54)
    assert.equal(older.previous_cursor, null)
  })

  it('does not overwrite corrupted storage or claim successful writes when quota fails', async () => {
    const storage = memoryStorage()
    const key = `agent-workspace:chat:v1:${accountId}`
    storage.setItem(key, '{broken')
    const repo = local.createLocalChatRepository(storage)
    await assert.rejects(repo.list(accountId), /无法读取/)
    await assert.rejects(repo.send(accountId, null, input('不能覆盖')), /无法读取/)
    assert.equal(storage.getItem(key), '{broken')
    const blocked = local.createLocalChatRepository({ getItem: () => null, setItem: () => { throw new Error('quota') } })
    await assert.rejects(blocked.send(accountId, null, input('保存失败')), /保存失败/)
  })

  it('rejects empty and oversized messages before creating history', async () => {
    const repo = local.createLocalChatRepository(memoryStorage())
    await assert.rejects(repo.send(accountId, null, input('   ')), /1–4000/)
    await assert.rejects(repo.send(accountId, null, input('字'.repeat(4001))), /1–4000/)
    assert.equal((await repo.list(accountId)).items.length, 0)
  })

  it('uses documented Axios routes and sends only content and request ID', async () => {
    assert.equal(api.chatStorageMode, 'api')
    const repo = local.createLocalChatRepository(memoryStorage())
    const result = await repo.send(accountId, null, input('接口契约'))
    const requests = []
    let body = result
    transport.http.defaults.adapter = async config => {
      requests.push(config)
      return { data: { success: true, data: body }, status: 200, statusText: 'OK', headers: {}, config }
    }
    const payload = input('接口契约')
    await api.chatRepository.send(accountId, null, payload)
    assert.equal(requests.at(-1).url, '/api/ai/conversations')
    assert.deepEqual(JSON.parse(requests.at(-1).data), payload)
    assert.equal(requests.at(-1).withCredentials, true)
    await api.chatRepository.send(accountId, result.conversation.id, payload)
    assert.equal(requests.at(-1).url, `/api/ai/conversations/${result.conversation.id}/messages`)
    body = { items: [result.conversation], next_cursor: 'next' }
    await api.chatRepository.list(accountId, 'cursor')
    assert.deepEqual(requests.at(-1).params, { limit: 20, cursor: 'cursor' })
    body = { ...result, previous_cursor: 'older' }
    await api.chatRepository.messages(accountId, result.conversation.id, 'before')
    assert.deepEqual(requests.at(-1).params, { limit: 50, before: 'before' })
    body = { success: true }
    await assert.rejects(api.chatRepository.send(accountId, null, payload), /Invalid send result/)
  })

  it('does not fall back to local storage on API failures', async () => {
    transport.http.defaults.adapter = async () => { throw new Error('API unavailable') }
    await assert.rejects(api.chatRepository.send(accountId, null, input('不得本地伪保存')))
    await assert.rejects(api.chatRepository.list(accountId))
  })

  it('keeps the draft and reuses the request ID after an uncertain save failure', async () => {
    const repo = local.createLocalChatRepository(memoryStorage())
    const result = await repo.send(accountId, null, input('失败后重试'))
    const sent = []
    transport.http.defaults.adapter = async config => {
      let data
      if (config.url === '/api/auth/me') {
        data = { success: true, user: { id: accountId, email: 'preview@example.com', display_name: '测试' } }
      } else if (config.method === 'get') {
        data = { success: true, data: { items: [], next_cursor: null } }
      } else {
        sent.push(JSON.parse(config.data))
        if (sent.length === 1) throw new Error('Response lost after save')
        data = { success: true, data: result }
      }
      return { data, status: 200, statusText: 'OK', headers: {}, config }
    }
    await session.restoreSession()
    const scope = effectScope()
    const chat = scope.run(() => composable.useAssistantChat())
    try {
      await new Promise(setImmediate)
      chat.draft.value = '失败后重试'
      await chat.send()
      assert.equal(chat.draft.value, '失败后重试')
      assert.equal(chat.messages.value.length, 0)
      assert.ok(chat.error.value)
      await chat.send()
      assert.equal(sent.length, 2)
      assert.deepEqual(sent[0], sent[1])
      assert.equal(chat.messages.value.length, 2)
      assert.equal(chat.conversations.value.length, 1)
      assert.equal(chat.draft.value, '')
    } finally { scope.stop() }
  })

  it('ignores an old account response that arrives after switching accounts', async () => {
    const repo = local.createLocalChatRepository(memoryStorage())
    const first = await repo.send(accountId, null, input('旧账号记录'))
    let owner = accountId
    let releaseOld
    const oldResponse = new Promise(resolve => { releaseOld = resolve })
    let oldStarted
    const started = new Promise(resolve => { oldStarted = resolve })
    transport.http.defaults.adapter = async config => {
      let data
      if (config.url === '/api/auth/me') {
        data = { success: true, user: { id: owner, email: 'preview@example.com', display_name: '测试' } }
      } else if (owner === accountId) {
        oldStarted()
        await oldResponse
        data = { success: true, data: { items: [first.conversation], next_cursor: null } }
      } else {
        data = { success: true, data: { items: [], next_cursor: null } }
      }
      return { data, status: 200, statusText: 'OK', headers: {}, config }
    }
    await session.restoreSession()
    const scope = effectScope()
    const chat = scope.run(() => composable.useAssistantChat())
    try {
      await started
      chat.draft.value = '旧账号未发送草稿'
      owner = 202
      await session.restoreSession()
      await new Promise(setImmediate)
      releaseOld()
      await new Promise(setImmediate)
      assert.equal(session.sessionUser.value.id, 202)
      assert.deepEqual(chat.conversations.value, [])
      assert.deepEqual(chat.messages.value, [])
      assert.equal(chat.draft.value, '')
      assert.equal(chat.activeId.value, null)
      assert.equal(chat.loadingHistory.value, false)
    } finally { releaseOld(); scope.stop() }
  })
})
