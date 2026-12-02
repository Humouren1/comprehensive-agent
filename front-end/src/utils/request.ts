import axios, { type AxiosRequestConfig, type AxiosResponse } from 'axios'

export type RequestErrorKind = 'http' | 'timeout' | 'network' | 'canceled' | 'unknown'

/** Transport errors contain no request body, credentials, or server error details. */
export class RequestError extends Error {
  readonly kind: RequestErrorKind
  readonly status: number | undefined
  readonly code: string | undefined

  constructor(message: string, kind: RequestErrorKind, status?: number, code?: string) {
    super(message)
    this.name = 'RequestError'
    this.kind = kind
    this.status = status
    this.code = code
  }
}

export const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL?.trim() || undefined,
  timeout: 15_000,
  withCredentials: true,
  headers: { Accept: 'application/json' },
  transitional: { clarifyTimeoutError: true },
})

function normalizeError(error: unknown): RequestError {
  if (error instanceof RequestError) return error
  if (axios.isCancel(error)) return new RequestError('请求已取消。', 'canceled', undefined, error.code)
  if (axios.isAxiosError(error)) {
    if (error.code === 'ETIMEDOUT' || error.code === 'ECONNABORTED') {
      return new RequestError('请求超时，请稍后重试。', 'timeout', undefined, error.code)
    }
    if (error.response) {
      return new RequestError('请求失败，请稍后重试。', 'http', error.response.status, error.code)
    }
    return new RequestError('无法连接服务，请检查网络后重试。', 'network', undefined, error.code)
  }
  return new RequestError('请求发生异常，请稍后重试。', 'unknown')
}

// Keep routing and business messages in services; a login 401 is not a session redirect.
http.interceptors.response.use(response => response, (error: unknown) => Promise.reject(normalizeError(error)))

/** Return the response body with its declared type; services validate API success explicitly. */
export async function request<T = unknown, D = unknown>(config: AxiosRequestConfig<D>): Promise<T> {
  const response = await http.request<T, AxiosResponse<T>, D>(config)
  return response.data
}
