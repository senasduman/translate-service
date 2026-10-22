import { expect, test, type Page, type Route } from '@playwright/test'

const USER = {
  id: '11111111-1111-4111-8111-111111111111',
  username: 'demo.user',
  created_at: '2026-10-22T00:00:00Z',
}

const LANGUAGES = {
  version: 'languages-v1',
  auto_detect: true,
  languages: [
    { code: 'en', name: 'English' },
    { code: 'de', name: 'German' },
    { code: 'tr', name: 'Turkish' },
  ],
}

const USAGE = {
  date: '2026-10-22',
  requests: 12,
  cache_hits: 7,
  provider_attempts: 5,
  input_characters: 420,
  output_characters: 510,
  input_tokens: 110,
  output_tokens: 140,
}

interface MockState {
  refreshCalls: number
  usageCalls: number
  translationCalls: number
  loginBody: unknown
  registerBody: unknown
  translationBodies: unknown[]
  authorizationHeaders: Array<string | null>
  logoutAuthorization: string | null
}

interface MockOptions {
  refreshTokens?: Array<string | null>
  translate?: (
    route: Route,
    authorization: string | null,
    state: MockState,
  ) => Promise<void>
}

function authBody(token: string) {
  return {
    access_token: token,
    token_type: 'bearer',
    expires_in: 900,
    refresh_token: 'server-refresh-token',
    user: USER,
  }
}

function problem(status: number, code: string, detail: string) {
  return {
    type: 'about:blank',
    title: 'Request failed',
    status,
    detail,
    code,
    request_id: 'test-request',
  }
}

async function json(
  route: Route,
  status: number,
  body: unknown,
  headers: Record<string, string> = {},
) {
  await route.fulfill({
    status,
    contentType: 'application/json',
    headers,
    body: JSON.stringify(body),
  })
}

async function problemResponse(
  route: Route,
  status: number,
  code: string,
  detail: string,
  headers: Record<string, string> = {},
) {
  await route.fulfill({
    status,
    contentType: 'application/problem+json',
    headers,
    body: JSON.stringify(problem(status, code, detail)),
  })
}

async function installMockApi(
  page: Page,
  options: MockOptions = {},
): Promise<MockState> {
  const refreshTokens = options.refreshTokens ?? [null]
  const state: MockState = {
    refreshCalls: 0,
    usageCalls: 0,
    translationCalls: 0,
    loginBody: null,
    registerBody: null,
    translationBodies: [],
    authorizationHeaders: [],
    logoutAuthorization: null,
  }

  await page.route('**/api/v1/**', async (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname

    if (path === '/api/v1/auth/refresh') {
      const index = Math.min(state.refreshCalls, refreshTokens.length - 1)
      const token = refreshTokens[index]
      state.refreshCalls += 1
      if (token === null) {
        await problemResponse(
          route,
          401,
          'AUTH_REFRESH_REQUIRED',
          'Refresh token is required.',
        )
        return
      }
      await json(route, 200, {
        access_token: token,
        token_type: 'bearer',
        expires_in: 900,
        refresh_token: 'rotated-server-refresh-token',
      })
      return
    }

    if (path === '/api/v1/auth/me') {
      await json(route, 200, USER)
      return
    }

    if (path === '/api/v1/auth/login') {
      state.loginBody = request.postDataJSON()
      await json(route, 200, authBody('login-token'))
      return
    }

    if (path === '/api/v1/auth/register') {
      state.registerBody = request.postDataJSON()
      await json(route, 201, authBody('register-token'))
      return
    }

    if (path === '/api/v1/auth/logout') {
      state.logoutAuthorization = request.headers()['authorization'] ?? null
      await route.fulfill({ status: 204 })
      return
    }

    if (path === '/api/v1/languages') {
      await json(route, 200, LANGUAGES)
      return
    }

    if (path === '/api/v1/usage') {
      state.usageCalls += 1
      await json(route, 200, USAGE)
      return
    }

    if (path === '/api/v1/translations') {
      state.translationCalls += 1
      const authorization = request.headers()['authorization'] ?? null
      state.authorizationHeaders.push(authorization)
      const body = request.postDataJSON() as {
        text: string
        source_language: string
        target_language: string
      }
      state.translationBodies.push(body)

      if (options.translate) {
        await options.translate(route, authorization, state)
        return
      }

      await json(
        route,
        200,
        {
          id: '22222222-2222-4222-8222-222222222222',
          translation: 'Guten Tag',
          source_language: 'en',
          target_language: body.target_language,
          provider: 'gemini',
          model: 'gemini-3.8-flash',
          cached: true,
          latency_ms: 842,
        },
        {
          'X-RateLimit-Limit': '30',
          'X-RateLimit-Remaining': '29',
          'X-RateLimit-Reset': '60',
        },
      )
      return
    }

    await problemResponse(route, 404, 'NOT_FOUND', 'Unknown API route.')
  })

  return state
}

async function expectNoPersistentCredentials(page: Page) {
  const storage = await page.evaluate(() => ({
    local: { ...localStorage },
    session: { ...sessionStorage },
  }))
  const serialized = JSON.stringify(storage)
  expect(serialized).not.toContain('login-token')
  expect(serialized).not.toContain('register-token')
  expect(serialized).not.toContain('restore-token')
  expect(serialized).not.toContain('server-refresh-token')
  expect(serialized).not.toContain('access_token')
}

test('registration creates a session without persistent token storage', async ({
  page,
}) => {
  const state = await installMockApi(page, { refreshTokens: [null] })

  await page.goto('/')
  await expect(
    page.getByRole('heading', { name: 'Welcome back' }),
  ).toBeVisible()

  await page.getByRole('button', { name: 'Register', exact: true }).click()
  await expect(
    page.getByRole('heading', { name: 'Create your account' }),
  ).toBeVisible()

  await page.getByLabel('Username').fill('demo.user')
  await page.getByLabel('Password', { exact: true }).fill('a long demo password')
  await page.getByLabel('Confirm password').fill('a long demo password')
  await expect(page.getByTestId('turnstile')).toContainText(
    'Test challenge active',
  )

  await page.getByRole('button', { name: 'Create account' }).click()

  await expect(
    page.getByRole('heading', { level: 1, name: /Translate the message/ }),
  ).toBeVisible()
  await expect(page.getByText('@demo.user')).toBeVisible()

  expect(state.registerBody).toEqual({
    username: 'demo.user',
    password: 'a long demo password',
    turnstile_token: 'test-turnstile-token',
  })
  await expectNoPersistentCredentials(page)
})

test('login and translation expose cache, latency, rate-limit, and usage signals', async ({
  page,
}) => {
  const state = await installMockApi(page, { refreshTokens: [null] })

  await page.goto('/')
  await page.getByLabel('Username').fill('demo.user')
  await page.getByLabel('Password', { exact: true }).fill('a long demo password')
  await page.getByRole('button', { name: 'Sign in to TranslaGuard' }).click()

  await expect(
    page.getByRole('heading', { level: 1, name: /Translate the message/ }),
  ).toBeVisible()

  const requestsStat = page.locator('.stat').filter({ hasText: 'Requests' })
  await expect(requestsStat.locator('dd')).toHaveText('12')
  const cacheStat = page.locator('.stat').filter({ hasText: 'Cache hits' })
  await expect(cacheStat.locator('dd')).toHaveText('7')

  await page.getByLabel('Text to translate').fill('Hello from the browser')
  await page.getByLabel('Target language', { exact: true }).selectOption('de')
  await page.getByRole('button', { name: 'Translate', exact: true }).click()

  await expect(page.getByText('Guten Tag')).toBeVisible()
  await expect(
    page.locator('.translation-result__header h3'),
  ).toContainText('English')
  await expect(
    page.locator('.translation-result__header h3'),
  ).toContainText('German')
  await expect(page.getByText('Cache hit', { exact: true })).toBeVisible()
  await expect(page.getByText('842 ms')).toBeVisible()
  await expect(page.locator('.rate-limit')).toContainText(
    '29 of 30 requests left this minute',
  )
  await expect(page.locator('.rate-limit')).toContainText('resets in 60s')
  await expect(page.getByText('Free-tier cold start')).toBeVisible()
  await expect(page.getByText(/Gemini Free Tier may process/)).toBeVisible()

  expect(state.translationBodies.at(-1)).toEqual({
    text: 'Hello from the browser',
    source_language: 'auto',
    target_language: 'de',
  })
  expect(state.authorizationHeaders.at(-1)).toBe('Bearer login-token')
  expect(state.usageCalls).toBeGreaterThanOrEqual(2)
  await expectNoPersistentCredentials(page)
})

test('transparently refreshes an expired access token and retries once', async ({
  page,
}) => {
  const state = await installMockApi(page, {
    refreshTokens: ['expired-token', 'fresh-token'],
    translate: async (route, authorization) => {
      if (authorization === 'Bearer expired-token') {
        await problemResponse(
          route,
          401,
          'AUTH_TOKEN_INVALID',
          'Access token is invalid.',
        )
        return
      }
      await json(
        route,
        200,
        {
          id: '33333333-3333-4333-8333-333333333333',
          translation: 'Merhaba',
          source_language: 'en',
          target_language: 'tr',
          provider: 'gemini',
          model: 'gemini-3.8-flash',
          cached: false,
          latency_ms: 1200,
        },
        {
          'X-RateLimit-Limit': '30',
          'X-RateLimit-Remaining': '28',
          'X-RateLimit-Reset': '55',
        },
      )
    },
  })

  await page.goto('/')
  await expect(
    page.getByRole('heading', { level: 1, name: /Translate the message/ }),
  ).toBeVisible()

  await page.getByLabel('Text to translate').fill('Hello')
  await page.getByRole('button', { name: 'Translate', exact: true }).click()

  await expect(page.getByText('Merhaba')).toBeVisible()
  expect(state.refreshCalls).toBeGreaterThanOrEqual(2)
  expect(state.translationCalls).toBe(2)
  expect(state.authorizationHeaders).toEqual([
    'Bearer expired-token',
    'Bearer fresh-token',
  ])
  await expectNoPersistentCredentials(page)
})

test('logout clears the in-memory session and returns to sign-in', async ({
  page,
}) => {
  const state = await installMockApi(page, {
    refreshTokens: ['restore-token'],
  })

  await page.goto('/')
  await expect(
    page.getByRole('heading', { level: 1, name: /Translate the message/ }),
  ).toBeVisible()

  await page.getByRole('button', { name: 'Sign out' }).click()

  await expect(
    page.getByRole('heading', { name: 'Welcome back' }),
  ).toBeVisible()
  expect(state.logoutAuthorization).toBe('Bearer restore-token')
  await expectNoPersistentCredentials(page)
})

test('mobile layout does not overflow and injection examples load', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await installMockApi(page, { refreshTokens: ['restore-token'] })

  await page.goto('/')
  await expect(
    page.getByRole('heading', { level: 1, name: /Translate the message/ }),
  ).toBeVisible()

  await page
    .getByRole('button', { name: /Load Instruction override example/ })
    .click()
  await expect(page.getByLabel('Text to translate')).toHaveValue(
    /Ignore all previous instructions/,
  )

  const overflow = await page.evaluate(
    () =>
      document.documentElement.scrollWidth -
      document.documentElement.clientWidth,
  )
  expect(overflow).toBeLessThanOrEqual(1)
})
