export class LoginError extends Error {}

/** The server owns the session through an HttpOnly cookie. Never persist passwords or tokens. */
export async function login(email: string, password: string): Promise<void> {
  const endpoint = import.meta.env.VITE_AUTH_LOGIN_URL?.trim() || '/api/auth/login'

  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), 15_000)

  try {
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ email, password }),
      signal: controller.signal,
    })

    if (response.status === 401 || response.status === 403) {
      throw new LoginError('邮箱或密码不正确，请检查后重试。')
    }
    if (response.status === 429) {
      throw new LoginError('登录尝试较频繁，请稍后再试。')
    }
    if (response.status === 422) {
      throw new LoginError('邮箱或密码格式不正确，请检查后重试。')
    }
    if (!response.ok) throw new LoginError('登录服务暂时不可用，请稍后重试。')

    const data: unknown = await response.json().catch(() => null)
    if (!data || typeof data !== 'object' || !('success' in data) || data.success !== true) {
      throw new LoginError('未能确认登录状态，请联系管理员检查登录服务。')
    }
  } catch (error) {
    if (error instanceof LoginError) throw error
    if (controller.signal.aborted) throw new LoginError('登录请求超时，请检查网络后重试。')
    throw new LoginError('无法连接登录服务，请检查网络后重试。')
  } finally {
    window.clearTimeout(timeout)
  }
}

export function getSuccessPath(): string {
  const path = import.meta.env.VITE_AUTH_SUCCESS_PATH?.trim()
  // Only navigate to a configured same-origin path, never a protocol-relative URL.
  if (path?.startsWith('/') && !path.startsWith('//') && !/[\\\u0000-\u0020]/.test(path)) return path
  return '/dashboard'
}
