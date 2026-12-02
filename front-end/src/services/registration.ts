export interface RegistrationValues {
  name: string
  email: string
  password: string
  confirmPassword: string
}

export type RegistrationField = keyof RegistrationValues
export type RegistrationErrors = Record<RegistrationField, string>

// Match the existing backend's account provisioning limits; never trim a password.
export function validateRegistration(values: RegistrationValues): RegistrationErrors {
  const nameLength = Array.from(values.name.trim()).length
  const passwordLength = Array.from(values.password).length
  const email = values.email.trim()
  return {
    name: nameLength === 0 ? '请输入你的昵称。' : nameLength > 255 ? '昵称不能超过 255 个字符。' : '',
    email: !email ? '请输入你的邮箱地址。'
      : email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ? '请输入有效的邮箱地址。' : '',
    password: !values.password ? '请设置你的密码。'
      : passwordLength < 12 ? '密码至少需要 12 个字符。'
        : passwordLength > 1024 ? '密码不能超过 1024 个字符。' : '',
    confirmPassword: !values.confirmPassword ? '请再次输入密码。'
      : values.confirmPassword !== values.password ? '两次输入的密码不一致。' : '',
  }
}

export class RegistrationError extends Error {}

export async function registerAccount(values: RegistrationValues): Promise<void> {
  const endpoint = import.meta.env.VITE_AUTH_REGISTER_URL?.trim() || '/api/auth/register'
  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), 15_000)

  try {
    const response = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ name: values.name.trim(), email: values.email.trim().toLowerCase(), password: values.password }),
      signal: controller.signal,
    })

    if (response.status === 404 || response.status === 405 || response.status === 501) {
      throw new RegistrationError('新增账户服务暂未开放，请稍后再试或联系管理员。')
    }
    if (response.status === 409) throw new RegistrationError('该邮箱已注册，请使用其他邮箱，或返回登录。')
    if (response.status === 422) throw new RegistrationError('账户信息不符合要求，请检查昵称、邮箱和密码后重试。')
    if (response.status === 429) throw new RegistrationError('操作较频繁，请稍后再试。')
    if (response.status === 403) throw new RegistrationError('暂时无法新增账户，请联系工作空间管理员。')
    if (!response.ok) throw new RegistrationError('新增账户服务暂时不可用，请稍后重试。')

    const data: unknown = await response.json().catch(() => null)
    if (!data || typeof data !== 'object' || !('success' in data) || data.success !== true) {
      throw new RegistrationError('未能确认账户创建结果，请联系管理员核实后再试。')
    }
  } catch (error) {
    if (error instanceof RegistrationError) throw error
    if (controller.signal.aborted) throw new RegistrationError('请求超时，请检查网络后重试。')
    throw new RegistrationError('无法连接账户服务，请检查网络后重试。')
  } finally {
    window.clearTimeout(timeout)
  }
}
