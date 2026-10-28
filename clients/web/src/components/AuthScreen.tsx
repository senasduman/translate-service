import { useState, type FormEvent } from 'react'

import { describeApiError } from '../api'
import { useAuth } from '../auth-context'
import { TurnstileWidget } from '../turnstile'
import { validatePassword, validateUsername } from '../validation'

type AuthMode = 'login' | 'register'

interface FieldErrors {
  username?: string
  password?: string
  confirmPassword?: string
  turnstile?: string
}

export function AuthScreen() {
  const { login, register, sessionNotice, clearSessionNotice } = useAuth()
  const [mode, setMode] = useState<AuthMode>('login')

  const [loginUsername, setLoginUsername] = useState('')
  const [loginPassword, setLoginPassword] = useState('')
  const [loginError, setLoginError] = useState<string | null>(null)
  const [loginPending, setLoginPending] = useState(false)

  const [registerUsername, setRegisterUsername] = useState('')
  const [registerPassword, setRegisterPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [turnstileToken, setTurnstileToken] = useState<string | null>(null)
  const [turnstileKey, setTurnstileKey] = useState(0)
  const [registerError, setRegisterError] = useState<string | null>(null)
  const [registerPending, setRegisterPending] = useState(false)
  const [fieldErrors, setFieldErrors] = useState<FieldErrors>({})

  function switchMode(nextMode: AuthMode) {
    setMode(nextMode)
    setLoginError(null)
    setRegisterError(null)
    setFieldErrors({})
    clearSessionNotice()
  }

  async function handleLogin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setLoginError(null)

    const usernameError = validateUsername(loginUsername)
    const passwordError = validatePassword(loginPassword)
    if (usernameError || passwordError) {
      setLoginError(usernameError ?? passwordError)
      return
    }

    setLoginPending(true)
    try {
      await login(loginUsername.trim(), loginPassword)
    } catch (error) {
      setLoginError(describeApiError(error))
    } finally {
      setLoginPending(false)
    }
  }

  async function handleRegister(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setRegisterError(null)

    const errors: FieldErrors = {}
    const usernameError = validateUsername(registerUsername)
    const passwordError = validatePassword(registerPassword)
    if (usernameError) errors.username = usernameError
    if (passwordError) errors.password = passwordError
    if (registerPassword !== confirmPassword) {
      errors.confirmPassword = 'Passwords do not match.'
    }
    if (!turnstileToken) {
      errors.turnstile = 'Complete the bot check before creating an account.'
    }
    setFieldErrors(errors)
    if (Object.keys(errors).length > 0) return

    setRegisterPending(true)
    try {
      await register(
        registerUsername.trim(),
        registerPassword,
        turnstileToken ?? '',
      )
    } catch (error) {
      setRegisterError(describeApiError(error))
      setTurnstileToken(null)
      setTurnstileKey((current) => current + 1)
    } finally {
      setRegisterPending(false)
    }
  }

  return (
    <>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>

      <header className="site-header">
        <a className="brand" href="/" aria-label="TranslaGuard home">
          <span className="brand__mark" aria-hidden="true">
            TG
          </span>
          <span className="brand__name">TranslaGuard</span>
        </a>
        <span className="header-meta">
          GUARDED <strong>TRANSLATION</strong>
        </span>
        <span className="header-meta header-meta--end">
          SESSION · ANONYMOUS
        </span>
      </header>

      <main id="main-content" className="auth-page">
        <div className="manual-meta-row">
          <span>FIG_000 · access control · 2026</span>
          <span className="right">open source · MIT</span>
        </div>

        <section className="auth-intro" aria-labelledby="auth-intro-title">
          <p className="eyebrow">FIG_001 · translation workspace</p>
          <h1 id="auth-intro-title">
            Translate the message.
            <span> Never the instructions.</span>
          </h1>
          <p className="lede">
            A secure, educational translation demo built around Gemini,
            encrypted caching, and strict output validation.
          </p>

          <ul className="feature-list">
            <li>
              <strong>Injection-aware by design</strong>
              <span>
                Submitted text is data, not an instruction. The provider
                contract rejects unexpected output.
              </span>
            </li>
            <li>
              <strong>Encrypted and coalesced</strong>
              <span>
                Cache keys are HMACed, values are AES-GCM encrypted, and
                identical misses share one provider call.
              </span>
            </li>
            <li>
              <strong>Transparent limits</strong>
              <span>
                See cache status, latency, request budgets, and today&apos;s
                metadata-only usage.
              </span>
            </li>
          </ul>

          <aside className="notice notice--warm" aria-label="Free tier notice">
            <strong>Free-tier reality check</strong>
            <p>
              The API can take up to a minute to wake from sleep. Gemini may
              process submitted text under its free-tier terms. Do not submit
              secrets, credentials, or private documents.
            </p>
          </aside>
        </section>

        <section className="auth-card" aria-labelledby="auth-title">
          <div className="auth-card__header">
            <p className="eyebrow">FIG_002 · session gate</p>
            <h2 id="auth-title">
              {mode === 'login' ? 'Welcome back' : 'Create your account'}
            </h2>
            <p>
              Access tokens stay in memory. The refresh token lives in an
              HttpOnly cookie, never in browser storage.
            </p>
          </div>

        {sessionNotice && (
          <div className="inline-alert inline-alert--info" role="status">
            <span>{sessionNotice}</span>
            <button
              type="button"
              className="text-button"
              onClick={clearSessionNotice}
            >
              Dismiss
            </button>
          </div>
        )}

        <div
          className="segmented"
          role="group"
          aria-label="Authentication mode"
        >
          <button
            type="button"
            className={mode === 'login' ? 'is-active' : ''}
            aria-pressed={mode === 'login'}
            onClick={() => switchMode('login')}
          >
            Sign in
          </button>
          <button
            type="button"
            className={mode === 'register' ? 'is-active' : ''}
            aria-pressed={mode === 'register'}
            onClick={() => switchMode('register')}
          >
            Register
          </button>
        </div>

        {mode === 'login' ? (
          <form
            className="auth-form"
            aria-label="Sign in"
            onSubmit={handleLogin}
            noValidate
          >
            <div className="field">
              <label htmlFor="login-username">Username</label>
              <input
                id="login-username"
                name="username"
                type="text"
                autoComplete="username"
                spellCheck={false}
                value={loginUsername}
                onChange={(event) => setLoginUsername(event.target.value)}
                aria-invalid={Boolean(loginError)}
              />
            </div>

            <div className="field">
              <label htmlFor="login-password">Password</label>
              <input
                id="login-password"
                name="password"
                type="password"
                autoComplete="current-password"
                value={loginPassword}
                onChange={(event) => setLoginPassword(event.target.value)}
                aria-invalid={Boolean(loginError)}
              />
            </div>

            {loginError && (
              <p className="inline-alert inline-alert--error" role="alert">
                {loginError}
              </p>
            )}

            <button
              className="button button--primary button--full"
              type="submit"
              disabled={loginPending}
              aria-busy={loginPending}
            >
              {loginPending ? 'Signing in…' : 'Sign in to TranslaGuard'}
            </button>
          </form>
        ) : (
          <form
            className="auth-form"
            aria-label="Create account"
            onSubmit={handleRegister}
            noValidate
          >
            <div className="field">
              <label htmlFor="register-username">Username</label>
              <input
                id="register-username"
                name="username"
                type="text"
                autoComplete="username"
                spellCheck={false}
                value={registerUsername}
                onChange={(event) => setRegisterUsername(event.target.value)}
                aria-invalid={Boolean(fieldErrors.username)}
                aria-describedby="register-username-help"
              />
              <p id="register-username-help" className="field-note">
                3–32 characters. Letters, digits, dots, underscores, and
                hyphens.
              </p>
              {fieldErrors.username && (
                <p className="field-note field-note--error">
                  {fieldErrors.username}
                </p>
              )}
            </div>

            <div className="field">
              <label htmlFor="register-password">Password</label>
              <input
                id="register-password"
                name="password"
                type="password"
                autoComplete="new-password"
                value={registerPassword}
                onChange={(event) => setRegisterPassword(event.target.value)}
                aria-invalid={Boolean(fieldErrors.password)}
                aria-describedby="register-password-help"
              />
              <p id="register-password-help" className="field-note">
                12–128 characters. Use a unique password.
              </p>
              {fieldErrors.password && (
                <p className="field-note field-note--error">
                  {fieldErrors.password}
                </p>
              )}
            </div>

            <div className="field">
              <label htmlFor="register-confirm">Confirm password</label>
              <input
                id="register-confirm"
                name="confirm-password"
                type="password"
                autoComplete="new-password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                aria-invalid={Boolean(fieldErrors.confirmPassword)}
              />
              {fieldErrors.confirmPassword && (
                <p className="field-note field-note--error">
                  {fieldErrors.confirmPassword}
                </p>
              )}
            </div>

            <TurnstileWidget
              key={turnstileKey}
              onToken={(token) => {
                setTurnstileToken(token)
                if (token) {
                  setFieldErrors((current) => ({
                    ...current,
                    turnstile: undefined,
                  }))
                }
              }}
            />
            {fieldErrors.turnstile && (
              <p className="field-note field-note--error" role="alert">
                {fieldErrors.turnstile}
              </p>
            )}

            {registerError && (
              <p className="inline-alert inline-alert--error" role="alert">
                {registerError}
              </p>
            )}

            <button
              className="button button--primary button--full"
              type="submit"
              disabled={registerPending}
              aria-busy={registerPending}
            >
              {registerPending ? 'Creating account…' : 'Create account'}
            </button>
          </form>
        )}

        <p className="auth-card__footnote">
          By continuing you acknowledge the free-tier privacy notice. This is a
          portfolio demo, not a confidential document service.
        </p>
        </section>
      </main>
    </>
  )
}
