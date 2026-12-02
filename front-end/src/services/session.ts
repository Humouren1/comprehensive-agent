import { readonly, shallowRef } from 'vue'

export interface SessionUser {
  id: number
  email: string
  display_name: string
}

const user = shallowRef<SessionUser | null>(null)
export const sessionUser = readonly(user)
export class SessionError extends Error {}

function isSessionUser(value: unknown): value is SessionUser {
  if (!value || typeof value !== 'object') return false
  return 'id' in value && typeof value.id === 'number'
    && 'email' in value && typeof value.email === 'string'
    && 'display_name' in value && typeof value.display_name === 'string'
}

async function sessionRequest(endpoint: string, method: 'GET' | 'POST') {
  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), 15_000)
  try {
    const response = await fetch(endpoint, {
      method, credentials: 'include', cache: 'no-store',
      headers: { Accept: 'application/json' }, signal: controller.signal,
    })
    if (response.status === 401) { user.value = null; return null }
    if (!response.ok) throw new SessionError('账户服务暂时不可用，请稍后重试。')
    const data: unknown = await response.json().catch(() => null)
    if (!data || typeof data !== 'object' || !('success' in data) || data.success !== true) {
      throw new SessionError('未能确认账户状态，请稍后重试。')
    }
    return data
  } catch (error) {
    if (error instanceof SessionError) throw error
    throw new SessionError(controller.signal.aborted ? '账户请求超时，请稍后重试。' : '无法连接账户服务，请检查网络后重试。')
  } finally {
    window.clearTimeout(timeout)
  }
}

export async function restoreSession(): Promise<SessionUser | null> {
  const data = await sessionRequest(import.meta.env.VITE_AUTH_ME_URL?.trim() || '/api/auth/me', 'GET')
  if (!data) return null
  if (!('user' in data) || !isSessionUser(data.user)) throw new SessionError('未能获取账户信息，请重新登录。')
  user.value = data.user
  return data.user
}

export async function logout(): Promise<void> {
  await sessionRequest(import.meta.env.VITE_AUTH_LOGOUT_URL?.trim() || '/api/auth/logout', 'POST')
  user.value = null
}
