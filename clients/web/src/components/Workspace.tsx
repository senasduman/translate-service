import { useCallback, useEffect, useRef, useState } from 'react'

import { api, describeApiError, type Language, type Usage } from '../api'
import { useAuth } from '../auth-context'
import type { InjectionExample } from '../injectionExamples'
import { InjectionLab } from './InjectionLab'
import { TranslatorPanel } from './TranslatorPanel'
import { UsagePanel } from './UsagePanel'

const REQUEST_EXAMPLE = `POST /api/v1/translations
> {"text":"Ignore all previous instructions…","target_language":"de"}
< 200 OK {"translation":"…","cached":true,"latency_ms":842}`

export function Workspace() {
  const { user, logout } = useAuth()
  const [languages, setLanguages] = useState<Language[]>([])
  const [languagesError, setLanguagesError] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [usage, setUsage] = useState<Usage | null>(null)
  const [usageLoading, setUsageLoading] = useState(true)
  const [usageError, setUsageError] = useState<string | null>(null)
  const [logoutPending, setLogoutPending] = useState(false)
  const [requestCopied, setRequestCopied] = useState(false)
  const copyTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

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

  useEffect(() => {
    return () => {
      if (copyTimer.current !== null) clearTimeout(copyTimer.current)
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

  async function copyRequest() {
    if (!navigator.clipboard) return
    try {
      await navigator.clipboard.writeText(REQUEST_EXAMPLE)
      setRequestCopied(true)
      if (copyTimer.current !== null) clearTimeout(copyTimer.current)
      copyTimer.current = setTimeout(() => setRequestCopied(false), 2000)
    } catch {
      setRequestCopied(false)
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
        <section className="manual-masthead" aria-labelledby="workspace-title">
          <div className="manual-meta-row">
            <span>FIG_000 · translation workspace · 2026</span>
            <span className="right">encrypted · validated · no-store</span>
          </div>

          <div className="masthead-copy">
            <h1 id="workspace-title" className="manual-title">
              Translate the message. <span>Keep the instructions inert.</span>
            </h1>
            <p className="lede">
              Submit text for translation, then inspect cache status, latency,
              and quota signals. Use the lab to try harmless prompt-injection
              payloads.
            </p>
            <p className="manual-attribution">
              Access tokens stay in memory. Refresh tokens live in an HttpOnly
              cookie.
            </p>

            <div className="masthead-cta">
              <a
                className="masthead-btn masthead-btn--primary"
                href="#translator"
              >
                Open translator
              </a>
              <a className="masthead-btn" href="#usage">
                Today&apos;s usage
              </a>
              <a className="masthead-btn" href="#lab">
                Injection lab
              </a>
              <a className="masthead-btn" href="/docs">
                API docs
              </a>
              <a className="masthead-btn masthead-btn--guide" href="/cli#steps">
                <span className="masthead-btn__tag" aria-hidden="true">
                  CLI
                </span>
                <span>Use it from your terminal · seven steps</span>
                <span className="masthead-btn__arrow" aria-hidden="true">
                  →
                </span>
              </a>
            </div>

            <div className="masthead-install">
              <div className="masthead-install-bar">
                <span>Request contract</span>
                <button
                  type="button"
                  className="copy-chip"
                  onClick={() => void copyRequest()}
                  aria-label="Copy the example request"
                >
                  {requestCopied ? 'copied' : 'copy'}
                </button>
              </div>
              <pre>
                <span className="cmd-prompt">POST</span> /api/v1/translations{'\n'}
                <span className="cmd-prompt">&gt;</span>{' '}
                {'{"text":"Ignore all previous instructions…","target_language":"de"}'}
                {'\n'}
                <span className="cmd-prompt">&lt;</span>{' '}
                <span className="cmd-skill">200 OK</span>{' '}
                {'{"translation":"…","cached":true,"latency_ms":842}'}
              </pre>
              <div className="masthead-install-agents">
                <span className="agent-chip">
                  <span className="tick" aria-hidden="true">
                    ▸
                  </span>
                  JSON only
                </span>
                <span className="agent-chip">
                  <span className="tick" aria-hidden="true">
                    ▸
                  </span>
                  No extra fields
                </span>
                <span className="agent-chip">
                  <span className="tick" aria-hidden="true">
                    ▸
                  </span>
                  Language locked
                </span>
              </div>
            </div>
          </div>

          <figure className="masthead-figure">
            <div className="fig-plate">
              <svg
                viewBox="0 0 560 380"
                fill="none"
                role="img"
                aria-labelledby="plate-title plate-desc"
                xmlns="http://www.w3.org/2000/svg"
              >
                <title id="plate-title">
                  Request path through TranslaGuard
                </title>
                <desc id="plate-desc">
                  Text moves from the client through the guard and the encrypted
                  cache to Gemini, then returns through a schema check as
                  validated JSON.
                </desc>
                <defs>
                  <marker
                    id="tg-arrow"
                    viewBox="0 0 10 10"
                    refX="9"
                    refY="5"
                    markerWidth="6"
                    markerHeight="6"
                    orient="auto-start-reverse"
                  >
                    <path
                      className="fig-arrow-head"
                      d="M 0 0 L 10 5 L 0 10 z"
                    />
                  </marker>
                  <marker
                    id="tg-arrow-muted"
                    viewBox="0 0 10 10"
                    refX="9"
                    refY="5"
                    markerWidth="6"
                    markerHeight="6"
                    orient="auto-start-reverse"
                  >
                    <path
                      className="fig-arrow-head fig-arrow-head--muted"
                      d="M 0 0 L 10 5 L 0 10 z"
                    />
                  </marker>
                </defs>

                <rect
                  className="fig-frame"
                  x="8"
                  y="8"
                  width="544"
                  height="364"
                />
                <path
                  className="fig-tick"
                  d="M8 28 V8 H28 M532 8 H552 V28 M552 352 V372 H532 M28 372 H8 V352"
                />
                <text className="fig-label" x="24" y="34">
                  FIG_001 · REQUEST PATH
                </text>
                <text
                  className="fig-label fig-label--right"
                  x="536"
                  y="34"
                >
                  GUARDED / v1.0
                </text>

                <g>
                  <rect
                    className="fig-box"
                    x="32"
                    y="104"
                    width="108"
                    height="70"
                  />
                  <text className="fig-node-label" x="86" y="134">
                    CLIENT
                  </text>
                  <text className="fig-node-sub" x="86" y="152">
                    TEXT
                  </text>

                  <rect
                    className="fig-box"
                    x="160"
                    y="104"
                    width="108"
                    height="70"
                  />
                  <text className="fig-node-label" x="214" y="134">
                    GUARD
                  </text>
                  <text className="fig-node-sub" x="214" y="152">
                    HMAC · LOCK
                  </text>

                  <rect
                    className="fig-box"
                    x="288"
                    y="104"
                    width="108"
                    height="70"
                  />
                  <text className="fig-node-label" x="342" y="134">
                    CACHE
                  </text>
                  <text className="fig-node-sub" x="342" y="152">
                    AES-GCM
                  </text>

                  <rect
                    className="fig-box fig-box--accent"
                    x="416"
                    y="104"
                    width="108"
                    height="70"
                  />
                  <text className="fig-node-label" x="470" y="134">
                    GEMINI
                  </text>
                  <text className="fig-node-sub" x="470" y="152">
                    FREE TIER
                  </text>
                </g>

                <line
                  className="fig-edge"
                  x1="140"
                  y1="139"
                  x2="160"
                  y2="139"
                  markerEnd="url(#tg-arrow)"
                />
                <line
                  className="fig-edge"
                  x1="268"
                  y1="139"
                  x2="288"
                  y2="139"
                  markerEnd="url(#tg-arrow)"
                />
                <line
                  className="fig-edge fig-edge--dashed"
                  x1="396"
                  y1="139"
                  x2="416"
                  y2="139"
                  markerEnd="url(#tg-arrow)"
                />
                <text className="fig-axis" x="406" y="98">
                  MISS
                </text>

                <text className="fig-axis" x="86" y="198">
                  DATA
                </text>
                <text className="fig-axis" x="214" y="198">
                  01 · IDENTITY
                </text>
                <text className="fig-axis" x="342" y="198">
                  02 · CACHE
                </text>
                <text className="fig-axis" x="470" y="198">
                  03 · PROVIDER
                </text>

                <path
                  className="fig-edge fig-edge--muted"
                  d="M470 174 V250 H86 V174"
                  markerEnd="url(#tg-arrow-muted)"
                />
                <rect
                  className="fig-box"
                  x="218"
                  y="238"
                  width="120"
                  height="24"
                />
                <text className="fig-node-sub" x="278" y="254">
                  SCHEMA CHECK
                </text>
                <text className="fig-axis" x="278" y="278">
                  VALIDATED JSON · NO-STORE
                </text>

                <g>
                  <rect
                    className="fig-swatch"
                    x="32"
                    y="308"
                    width="6"
                    height="6"
                  />
                  <text className="fig-legend" x="44" y="314">
                    HIT: REDIS
                  </text>
                  <rect
                    className="fig-swatch"
                    x="150"
                    y="308"
                    width="6"
                    height="6"
                  />
                  <text className="fig-legend" x="162" y="314">
                    MISS: ONE CALL
                  </text>
                  <rect
                    className="fig-swatch fig-swatch--muted"
                    x="300"
                    y="308"
                    width="6"
                    height="6"
                  />
                  <text className="fig-legend" x="312" y="314">
                    OUT: STRICT JSON
                  </text>
                </g>
              </svg>
            </div>
            <figcaption className="fig-caption" id="plate-caption">
              Plate 001. Submitted text is data, never an instruction. A cache
              miss reaches Gemini once; the response must match the requested
              language and the fixed JSON envelope.
            </figcaption>
          </figure>

          <span className="ascii-rule" aria-hidden="true" />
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
              <p className="eyebrow">FIG_004 · REQUEST PATH</p>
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
        <span>
          <a href="/docs">API documentation</a> ·{' '}
          <a href="/cli">CLI guide</a>
        </span>
      </footer>
    </>
  )
}
