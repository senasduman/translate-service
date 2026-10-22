const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/+$/, '')
const API_PREFIX = `${API_BASE}/api/v1`

export interface User {
  id: string
  username: string
  created_at: string
}

export interface AuthResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  refresh_token: string
  user: User
}

export interface RefreshResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  refresh_token: string
}

export interface Language {
  code: string
  name: string
}

export interface LanguagesResponse {
  version: string
  auto_detect: boolean
  languages: Language[]
}

export interface Usage {
  date: string
  requests: number
  cache_hits: number
  provider_attempts: number
  input_characters: number
  output_characters: number
  input_tokens: number
  output_tokens: number
}

export interface TranslationResponse {
  id: string
  translation: string
  source_language: string
  target_language: string
  provider: string
  model: string
  cached: boolean
  latency_ms: number
}

export interface RateLimitState {
  limit: number
  remaining: number
  resetSeconds: number
}

export interface RequestResult<T> {
  data: T
  rateLimit: RateLimitState | null
  retryAfterSeconds: number | null
}

interface ValidationIssue {
  location: string
  message: string
}

interface ProblemDetail {
  type?: string
  title?: string
  status?: number
  detail?: string
  code?: string
  request_id?: string
  errors?: ValidationIssue[] | null
}

interface RequestOptions {
  method?: string
  body?: unknown
  auth?: boolean
  retryOnUnauthorized?: boolean
  signal?: AbortSignal
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly requestId: string | null
  readonly retryAfterSeconds: number | null
  readonly issues: ValidationIssue[]

  constructor(
    message: string,
    options: {
      status: number
      code: string
      requestId?: string | null
      retryAfterSeconds?: number | null
      issues?: ValidationIssue[]
    },
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = options.status
    this.code = options.code
    this.requestId = options.requestId ?? null
    this.retryAfterSeconds = options.retryAfterSeconds ?? null
    this.issues = options.issues ?? []
  }
}

const ERROR_MESSAGES: Record<string, string> = {
  AUTH_INVALID_CREDENTIALS: 'Username or password is incorrect.',
  AUTH_USERNAME_TAKEN: 'That username is already taken.',
  AUTH_INVALID_USERNAME:
    'Use 3–32 characters: letters, digits, dots, underscores, or hyphens.',
  AUTH_INVALID_PASSWORD: 'Use a password between 12 and 128 characters.',
  AUTH_BOT_CHECK_FAILED: 'The bot check failed. Please try again.',
  AUTH_BOT_CHECK_UNAVAILABLE:
    'The bot check is temporarily unavailable. Please try again shortly.',
  TRANSLATION_TEXT_INVALID: 'Enter between 1 and 5,000 non-whitespace characters.',
  TRANSLATION_LANGUAGE_UNSUPPORTED: 'Choose a language from the supported list.',
  TRANSLATION_SAME_LANGUAGE: 'Choose a target language different from the source.',
  TRANSLATION_RATE_LIMITED: 'Translation rate limit reached. Try again shortly.',
  TRANSLATION_PROVIDER_QUOTA_EXHAUSTED:
    'The shared Gemini quota is exhausted. Try again later.',
  TRANSLATION_PROVIDER_UNAVAILABLE:
    'Gemini is temporarily unavailable. TranslaGuard will not fall back silently.',
  TRANSLATION_RESPONSE_INVALID:
    'The provider returned an invalid response and it was rejected.',
  TRANSLATION_INFRASTRUCTURE_UNAVAILABLE:
    'Translation infrastructure is unavailable. This can happen during a cold start.',
  TRANSLATION_USAGE_UNAVAILABLE: 'Usage is temporarily unavailable.',
  REQUEST_VALIDATION_FAILED: 'The request was not valid.',
}

export function describeApiError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 0) {
      return 'Could not reach the API. The free-tier service may be waking up; try again in a moment.'
    }
    if (error.status === 429) {
      const retry = error.retryAfterSeconds
      return retry
        ? `Rate limit reached. Try again in ${retry} second${retry === 1 ? '' : 's'}.`
        : ERROR_MESSAGES.TRANSLATION_RATE_LIMITED
    }
    if (error.status === 503 && !ERROR_MESSAGES[error.code]) {
      return 'The service is unavailable or starting. Please try again shortly.'
    }
    return ERROR_MESSAGES[error.code] ?? error.message
  }
  return 'Something went wrong. Please try again.'
}

function parseNumber(value: string | null): number | null {
  if (!value) return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function parseRateLimit(headers: Headers): RateLimitState | null {
  const limit = parseNumber(headers.get('X-RateLimit-Limit'))
  const remaining = parseNumber(headers.get('X-RateLimit-Remaining'))
  const resetSeconds = parseNumber(headers.get('X-RateLimit-Reset'))
  if (limit === null || remaining === null || resetSeconds === null) {
    return null
  }
  return { limit, remaining, resetSeconds }
}

async function readProblem(
  response: Response,
): Promise<{ message: string; problem: ProblemDetail | null }> {
  const contentType = response.headers.get('content-type') ?? ''
  if (!contentType.includes('json')) {
    return {
      message: response.statusText || `Request failed with ${response.status}.`,
      problem: null,
    }
  }

  try {
    const problem = (await response.json()) as ProblemDetail
    return {
      message: problem.detail || response.statusText || 'Request failed.',
      problem,
    }
  } catch {
    return {
      message: response.statusText || `Request failed with ${response.status}.`,
      problem: null,
    }
  }
}

export class ApiClient {
  private accessToken: string | null = null
  private refreshTimer: ReturnType<typeof setTimeout> | null = null
  private refreshInFlight: Promise<string | null> | null = null
  private sessionExpiredHandler: (() => void) | null = null

  setSessionExpiredHandler(handler: (() => void) | null): void {
    this.sessionExpiredHandler = handler
  }

  async restoreSession(): Promise<User | null> {
    try {
      const token = await this.refreshAccessToken()
      if (!token) return null
      const response = await this.request<User>('/auth/me')
      return response.data
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        return null
      }
      throw error
    }
  }

  async login(username: string, password: string): Promise<User> {
    const response = await this.rawRequest<AuthResponse>('/auth/login', {
      method: 'POST',
      auth: false,
      body: { username, password },
    })
    this.setAccessToken(response.data.access_token, response.data.expires_in)
    return response.data.user
  }

  async register(
    username: string,
    password: string,
    turnstileToken: string,
  ): Promise<User> {
    const response = await this.rawRequest<AuthResponse>('/auth/register', {
      method: 'POST',
      auth: false,
      body: {
        username,
        password,
        turnstile_token: turnstileToken,
      },
    })
    this.setAccessToken(response.data.access_token, response.data.expires_in)
    return response.data.user
  }

  async logout(): Promise<void> {
    try {
      if (this.accessToken) {
        await this.request<void>('/auth/logout', { method: 'POST' })
      }
    } finally {
      this.clearSession()
    }
  }

  async getLanguages(): Promise<Language[]> {
    const response = await this.request<LanguagesResponse>('/languages', {
      auth: false,
    })
    return response.data.languages
  }

  async getUsage(): Promise<Usage> {
    const response = await this.request<Usage>('/usage')
    return response.data
  }

  async translate(
    text: string,
    sourceLanguage: string,
    targetLanguage: string,
  ): Promise<RequestResult<TranslationResponse>> {
    return this.request<TranslationResponse>('/translations', {
      method: 'POST',
      body: {
        text,
        source_language: sourceLanguage,
        target_language: targetLanguage,
      },
    })
  }

  private async refreshAccessToken(): Promise<string | null> {
    if (this.refreshInFlight) return this.refreshInFlight

    this.refreshInFlight = (async () => {
      try {
        const response = await this.rawRequest<RefreshResponse>('/auth/refresh', {
          method: 'POST',
          auth: false,
        })
        this.setAccessToken(response.data.access_token, response.data.expires_in)
        return response.data.access_token
      } catch (error) {
        if (
          error instanceof ApiError &&
          (error.status === 401 || error.status === 403)
        ) {
          this.clearSession()
          return null
        }
        throw error
      } finally {
        this.refreshInFlight = null
      }
    })()

    return this.refreshInFlight
  }

  private setAccessToken(token: string, expiresInSeconds: number): void {
    this.accessToken = token
    this.scheduleRefresh(expiresInSeconds)
  }

  private scheduleRefresh(expiresInSeconds: number): void {
    const delay = Math.max(1_000, (expiresInSeconds - 60) * 1_000)
    this.scheduleRefreshAfter(delay)
  }

  private scheduleRefreshAfter(delayMs: number): void {
    if (this.refreshTimer !== null) clearTimeout(this.refreshTimer)
    this.refreshTimer = setTimeout(() => {
      void this.handleScheduledRefresh()
    }, delayMs)
  }

  private async handleScheduledRefresh(): Promise<void> {
    try {
      const token = await this.refreshAccessToken()
      if (!token) this.expireSession()
    } catch {
      this.scheduleRefreshAfter(30_000)
    }
  }

  private expireSession(): void {
    this.clearSession()
    this.sessionExpiredHandler?.()
  }

  private clearSession(): void {
    this.accessToken = null
    if (this.refreshTimer !== null) {
      clearTimeout(this.refreshTimer)
      this.refreshTimer = null
    }
  }

  private async request<T>(
    path: string,
    options: RequestOptions = {},
  ): Promise<RequestResult<T>> {
    const auth = options.auth !== false
    if (auth && !this.accessToken) {
      const token = await this.refreshAccessToken()
      if (!token) {
        throw new ApiError('Sign in to continue.', {
          status: 401,
          code: 'AUTH_REQUIRED',
        })
      }
    }

    try {
      return await this.rawRequest<T>(path, options)
    } catch (error) {
      if (
        auth &&
        options.retryOnUnauthorized !== false &&
        error instanceof ApiError &&
        error.status === 401
      ) {
        const token = await this.refreshAccessToken()
        if (token) {
          try {
            return await this.rawRequest<T>(path, {
              ...options,
              retryOnUnauthorized: false,
            })
          } catch (retryError) {
            if (retryError instanceof ApiError && retryError.status === 401) {
              this.expireSession()
            }
            throw retryError
          }
        }
        this.expireSession()
      }
      throw error
    }
  }

  private async rawRequest<T>(
    path: string,
    options: RequestOptions = {},
  ): Promise<RequestResult<T>> {
    const headers = new Headers({ Accept: 'application/json' })
    if (options.body !== undefined) {
      headers.set('Content-Type', 'application/json')
    }
    if (options.auth !== false && this.accessToken) {
      headers.set('Authorization', `Bearer ${this.accessToken}`)
    }

    let response: Response
    try {
      response = await fetch(`${API_PREFIX}${path}`, {
        method: options.method ?? 'GET',
        headers,
        body:
          options.body === undefined ? undefined : JSON.stringify(options.body),
        credentials: 'include',
        signal: options.signal,
      })
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') throw error
      throw new ApiError('Network request failed.', {
        status: 0,
        code: 'NETWORK_ERROR',
      })
    }

    if (!response.ok) {
      const { message, problem } = await readProblem(response)
      throw new ApiError(message, {
        status: response.status,
        code: problem?.code ?? `HTTP_${response.status}`,
        requestId: problem?.request_id ?? null,
        retryAfterSeconds: parseNumber(response.headers.get('Retry-After')),
        issues: problem?.errors ?? [],
      })
    }

    const data =
      response.status === 204
        ? (undefined as T)
        : ((await response.json()) as T)
    return {
      data,
      rateLimit: parseRateLimit(response.headers),
      retryAfterSeconds: parseNumber(response.headers.get('Retry-After')),
    }
  }
}

export const api = new ApiClient()
