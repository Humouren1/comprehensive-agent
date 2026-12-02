import { request, RequestError } from '../utils/request'

export class LoginError extends Error {}

/** The server owns the session through an HttpOnly cookie. Never persist passwords or tokens. */
export async function login(email: string, password: string): Promise<void> {
  const endpoint = import.meta.env.VITE_AUTH_LOGIN_URL?.trim() || '/api/auth/login'

  try {
    const data = await request({
      url: endpoint,
      method: 'POST',
      data: { email, password },
    })
    if (!data || typeof data !== 'object' || !('success' in data) || data.success !== true) {
      throw new LoginError('未能确认登录状态，请联系管理员检查登录服务。')
    }
  } catch (error) {
    if (error instanceof LoginError) throw error
    if (error instanceof RequestError) {
      if (error.status === 401 || error.status === 403) throw new LoginError('邮箱或密码不正确，请检查后重试。')
      if (error.status === 429) throw new LoginError('登录尝试较频繁，请稍后再试。')
      if (error.status === 422) throw new LoginError('邮箱或密码格式不正确，请检查后重试。')
      if (error.status) throw new LoginError('登录服务暂时不可用，请稍后重试。')
      if (error.kind === 'timeout') throw new LoginError('登录请求超时，请检查网络后重试。')
    }
    throw new LoginError('无法连接登录服务，请检查网络后重试。')
  }
}

export function getSuccessPath(): string {
  const path = import.meta.env.VITE_AUTH_SUCCESS_PATH?.trim()
  // Only navigate to a configured same-origin path, never a protocol-relative URL.
  if (path?.startsWith('/') && !path.startsWith('//') && !/[\\\u0000-\u0020]/.test(path)) return path
  return '/dashboard'
}
