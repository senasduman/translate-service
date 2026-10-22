import { useCallback, useEffect, useState } from 'react'

import { api, describeApiError, type Language, type Usage } from '../api'
import { useAuth } from '../auth-context'
import type { InjectionExample } from '../injectionExamples'
import { InjectionLab } from './InjectionLab'
import { TranslatorPanel } from './TranslatorPanel'
import { UsagePanel } from './UsagePanel'

export function Workspace() {
  const { user, logout } = useAuth()
  const [languages, setLanguages] = useState<Language[]>([])
  const [languagesError, setLanguagesError] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [usage, setUsage] = useState<Usage | null>(null)
  const [usageLoading, setUsageLoading] = useState(true)
  const [usageError, setUsageError] = useState<string | null>(null)
  const [logoutPending, setLogoutPending] = useState(false)

  useEffect(() => {
    let active = true
    void api
      .getLanguages()
      .then((items) => {
        if (active) setLanguages(items)
      })
      .catch((error: unknown) => {
        if (active) setLanguagesError(describeApiError(error))
      })
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    let active = true
    void api
      .getUsage()
      .then((currentUsage) => {
        if (!active) return
        setUsage(currentUsage)
        setUsageLoading(false)
      })
      .catch((error: unknown) => {
        if (!active) return
        setUsageError(describeApiError(error))
        setUsageLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const refreshUsage = useCallback(async () => {
    setUsageLoading(true)
    setUsageError(null)
    try {
      const currentUsage = await api.getUsage()
      setUsage(currentUsage)
    } catch (error) {
      setUsageError(describeApiError(error))
    } finally {
      setUsageLoading(false)
    }
  }, [])

  function useExample(example: InjectionExample) {
    setText(example.text)
    window.requestAnimationFrame(() => {
      const field = document.getElementById('translation-text')
      const reduceMotion = window.matchMedia(
        '(prefers-reduced-motion: reduce)',
      ).matches
      field?.scrollIntoView({
        behavior: reduceMotion ? 'auto' : 'smooth',
        block: 'center',
      })
      field?.focus()
    })
  }

  async function handleLogout() {
    setLogoutPending(true)
    await logout()
    setLogoutPending(false)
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

        <nav className="site-nav" aria-label="Page sections">
          <a href="#translator">Translator</a>
          <a href="#usage">Usage</a>
          <a href="#lab">Injection Lab</a>
        </nav>

        <div className="account">
          <span
            className="account__name"
            title={user?.username ? `@${user.username}` : undefined}
          >
            <span className="account__label">Signed in as</span> @{user?.username}
          </span>
          <button
            type="button"
            className="button button--quiet button--small"
            onClick={() => void handleLogout()}
            disabled={logoutPending}
            aria-busy={logoutPending}
          >
            {logoutPending ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      </header>

      <main id="main-content" className="workspace">
        <section className="hero" aria-labelledby="workspace-title">
          <p className="eyebrow">Translation workspace</p>
          <h1 id="workspace-title">
            Translate the message. <span>Keep the instructions inert.</span>
          </h1>
          <p className="lede">
            Submit text for translation, then inspect cache status, latency, and
            quota signals. Use the lab to try harmless prompt-injection payloads.
          </p>
        </section>

        <div className="notice-row">
          <aside className="notice notice--warm" aria-label="Cold start notice">
            <strong>Free-tier cold start</strong>
            <p>
              The API may take up to a minute to wake after inactivity. A slow
              first request is not counted as warm performance.
            </p>
          </aside>
          <aside className="notice notice--quiet" aria-label="Privacy notice">
            <strong>Privacy</strong>
            <p>
              Gemini Free Tier may process submitted text under its own terms.
              Do not submit secrets, credentials, or confidential documents.
            </p>
          </aside>
        </div>

        <div className="workspace-grid">
          <div id="translator" className="workspace-grid__main">
            <TranslatorPanel
              languages={languages}
              languagesError={languagesError}
              text={text}
              onTextChange={setText}
              onUsageRefresh={() => void refreshUsage()}
            />
          </div>

          <aside className="workspace-grid__side" aria-label="Usage and limits">
            <div id="usage">
              <UsagePanel
                usage={usage}
                loading={usageLoading}
                error={usageError}
                onRefresh={() => void refreshUsage()}
              />
            </div>

            <section className="panel flow-panel" aria-labelledby="flow-title">
              <p className="eyebrow">Request path</p>
              <h2 id="flow-title">What happens on submit</h2>
              <ol className="flow-list">
                <li>
                  <strong>Session check</strong>
                  <span>
                    The access token stays in memory. Refresh is transparent
                    through an HttpOnly cookie.
                  </span>
                </li>
                <li>
                  <strong>Encrypted cache</strong>
                  <span>
                    HMAC keys and AES-GCM values keep source text out of Redis
                    plaintext.
                  </span>
                </li>
                <li>
                  <strong>Single provider call</strong>
                  <span>
                    Cache misses take a distributed lock, then reserve budget
                    before calling Gemini.
                  </span>
                </li>
                <li>
                  <strong>Strict validation</strong>
                  <span>
                    The provider response must match the requested language and
                    the fixed JSON envelope.
                  </span>
                </li>
              </ol>
            </section>
          </aside>
        </div>

        <div id="lab">
          <InjectionLab onUseExample={useExample} />
        </div>
      </main>

      <footer className="site-footer">
        <span>TranslaGuard · FastAPI, React, Gemini</span>
        <a href="/docs">API documentation</a>
      </footer>
    </>
  )
}
