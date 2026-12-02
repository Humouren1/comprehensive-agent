import assert from 'node:assert/strict'
import { createServer as createHttpServer } from 'node:http'
import { once } from 'node:events'
import { after, before, describe, it as test } from 'node:test'
import { createServer as createViteServer } from 'vite'

// Exercise the real Axios transport against a local API, without touching real accounts.
let backend, vite, transport, auth, registration, session
const responses = []
const requests = []
const timers = new Set()
const account = { id: 1, email: 'test@example.com', display_name: '测试用户' }

function reply(status = 200, body = { success: true }, options = {}) {
  responses.push({ status, body, ...options })
}

describe('Axios request services', () => {
  before(async () => {
    backend = createHttpServer(async (req, res) => {
      let body = ''
      for await (const chunk of req) body += chunk
      requests.push({ url: req.url, method: req.method, headers: req.headers, body: body ? JSON.parse(body) : null })
      const response = responses.shift()
      if (!response) { res.writeHead(500); res.end(); return }
      if (response.disconnect) { req.socket.destroy(); return }
      const send = () => {
        res.writeHead(response.status, { 'Content-Type': 'application/json' })
        res.end(response.raw ?? JSON.stringify(response.body))
      }
      if (response.delay) {
        const timer = setTimeout(() => { timers.delete(timer); send() }, response.delay)
        timers.add(timer)
      } else send()
    })
    backend.listen(0, '127.0.0.1')
    await once(backend, 'listening')
    vite = await createViteServer({
      configFile: false, envDir: false, logLevel: 'silent', appType: 'custom',
      server: { middlewareMode: true, watch: null, ws: false },
      optimizeDeps: { noDiscovery: true, include: [] },
      define: { 'import.meta.env.VITE_API_BASE_URL': JSON.stringify(`http://127.0.0.1:${backend.address().port}`) },
    })
    transport = await vite.ssrLoadModule('/src/utils/request.ts')
    auth = await vite.ssrLoadModule('/src/services/auth.ts')
    registration = await vite.ssrLoadModule('/src/services/registration.ts')
    session = await vite.ssrLoadModule('/src/services/session.ts')
  })

  after(async () => {
    for (const timer of timers) clearTimeout(timer)
    await vite?.close()
    if (backend?.listening) {
      backend.closeAllConnections()
      await new Promise(resolve => backend.close(resolve))
    }
  })

  test('shared client sends JSON with credentials enabled and keeps the 15-second default', async () => {
    assert.equal(transport.http.defaults.timeout, 15_000)
    assert.equal(transport.http.defaults.withCredentials, true)
    reply()
    await auth.login('test@example.com', ' password with spaces ')
    const request = requests.at(-1)
    assert.equal(request.url, '/api/auth/login')
    assert.equal(request.method, 'POST')
    assert.match(request.headers['content-type'], /application\/json/)
    assert.deepEqual(request.body, { email: 'test@example.com', password: ' password with spaces ' })
  })

  test('login keeps credential, validation, rate-limit and server-error messages', async () => {
    for (const [status, message] of [[401, /邮箱或密码不正确/], [403, /邮箱或密码不正确/], [422, /格式不正确/], [429, /较频繁/], [503, /暂时不可用/]]) {
      reply(status)
      await assert.rejects(auth.login('test@example.com', 'example-password'), error => error instanceof auth.LoginError && message.test(error.message))
    }
  })

  test('HTTP 200 alone does not establish login success', async () => {
    for (const response of [{ success: false }, null, { user: account }]) {
      reply(200, response)
      await assert.rejects(auth.login('test@example.com', 'example-password'), /未能确认登录状态/)
    }
    reply(200, null, { raw: '<html>upstream unavailable</html>' })
    await assert.rejects(auth.login('test@example.com', 'example-password'), /未能确认登录状态/)
  })

  test('registration accepts 201, normalizes identity fields and omits confirmation password', async () => {
    reply(201, { success: true, user: account })
    await registration.registerAccount({ name: ' 测试用户 ', email: ' TEST@EXAMPLE.COM ', password: ' untrimmed-password ', confirmPassword: ' untrimmed-password ' })
    const request = requests.at(-1)
    assert.equal(request.url, '/api/auth/register')
    assert.deepEqual(request.body, { name: '测试用户', email: 'test@example.com', password: ' untrimmed-password ' })
  })

  test('registration preserves conflict, unavailable, invalid and denied responses', async () => {
    const values = { name: '测试', email: 'test@example.com', password: 'example-password', confirmPassword: 'example-password' }
    for (const [status, message] of [[409, /已注册/], [404, /暂未开放/], [405, /暂未开放/], [501, /暂未开放/], [422, /不符合要求/], [403, /联系工作空间管理员/], [429, /较频繁/], [500, /暂时不可用/]]) {
      reply(status)
      await assert.rejects(registration.registerAccount(values), error => error instanceof registration.RegistrationError && message.test(error.message))
    }
    reply(200, { success: false })
    await assert.rejects(registration.registerAccount(values), /未能确认账户创建结果/)
  })

  test('session restoration bypasses caches and 401 clears the current user', async () => {
    reply(200, { success: true, user: account })
    assert.deepEqual(await session.restoreSession(), account)
    assert.deepEqual(session.sessionUser.value, account)
    assert.equal(requests.at(-1).url, '/api/auth/me')
    assert.equal(requests.at(-1).method, 'GET')
    assert.match(requests.at(-1).headers['cache-control'], /no-cache.*no-store/)
    reply(401)
    assert.equal(await session.restoreSession(), null)
    assert.equal(session.sessionUser.value, null)
  })

  test('invalid session payloads and server failures are not accepted as authentication', async () => {
    reply(200, { success: true, user: { id: 'invalid' } })
    await assert.rejects(session.restoreSession(), /未能获取账户信息/)
    reply(200, { success: false })
    await assert.rejects(session.restoreSession(), /未能确认账户状态/)
    reply(503)
    await assert.rejects(session.restoreSession(), /暂时不可用/)
  })

  test('failed logout keeps the current user; successful or expired sessions clear it', async () => {
    reply(200, { success: true, user: account })
    await session.restoreSession()
    reply(500)
    await assert.rejects(session.logout(), /暂时不可用/)
    assert.deepEqual(session.sessionUser.value, account)
    reply()
    await session.logout()
    assert.equal(requests.at(-1).url, '/api/auth/logout')
    assert.equal(requests.at(-1).method, 'POST')
    assert.equal(session.sessionUser.value, null)
    reply(200, { success: true, user: account })
    await session.restoreSession()
    reply(401)
    await session.logout()
    assert.equal(session.sessionUser.value, null)
  })

  test('transport preserves HTTP status without exposing request credentials', async () => {
    reply(403, { detail: 'internal server details' })
    await assert.rejects(transport.request({ url: '/api/test', method: 'POST', data: { password: 'secret' } }), error => {
      assert.ok(error instanceof transport.RequestError)
      assert.equal(error.kind, 'http')
      assert.equal(error.status, 403)
      assert.equal(error.config, undefined)
      assert.doesNotMatch(JSON.stringify(error), /secret|internal server details/)
      return true
    })
  })

  test('timeouts, network failures and cancellation remain distinguishable', async () => {
    reply(200, {}, { delay: 200 })
    await assert.rejects(transport.request({ url: '/api/slow', timeout: 25 }), error => error instanceof transport.RequestError && error.kind === 'timeout')
    reply(200, {}, { disconnect: true })
    await assert.rejects(transport.request({ url: '/api/disconnected' }), error => error instanceof transport.RequestError && error.kind === 'network')
    const controller = new AbortController()
    controller.abort()
    await assert.rejects(transport.request({ url: '/api/canceled', signal: controller.signal }), error => error instanceof transport.RequestError && error.kind === 'canceled')
  })

  test('service timeout messages remain actionable', async () => {
    const originalTimeout = transport.http.defaults.timeout
    transport.http.defaults.timeout = 25
    try {
      for (const operation of [() => auth.login('test@example.com', 'example-password'), () => session.restoreSession(), () => registration.registerAccount({ name: '测试', email: 'test@example.com', password: 'example-password', confirmPassword: 'example-password' })]) {
        reply(200, {}, { delay: 200 })
        await assert.rejects(operation(), /超时/)
      }
    } finally {
      transport.http.defaults.timeout = originalTimeout
    }
  })
})
