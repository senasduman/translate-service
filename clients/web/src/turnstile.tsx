import { useEffect, useRef, useState } from 'react'

interface TurnstileOptions {
  sitekey: string
  action: string
  theme: 'auto'
  size: 'flexible'
  appearance: 'always'
  callback: (token: string) => void
  'expired-callback': () => void
  'error-callback': () => void
}

interface TurnstileApi {
  render: (container: HTMLElement, options: TurnstileOptions) => string
  remove: (widgetId: string) => void
}

declare global {
  interface Window {
    turnstile?: TurnstileApi
  }
}

let scriptPromise: Promise<void> | null = null

function loadTurnstileScript(): Promise<void> {
  if (window.turnstile) return Promise.resolve()
  if (scriptPromise) return scriptPromise

  scriptPromise = new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>(
      'script[data-translaguard-turnstile]',
    )
    const script = existing ?? document.createElement('script')
    script.dataset.translaguardTurnstile = 'true'
    script.src =
      'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit'
    script.async = true
    script.defer = true
    script.addEventListener('load', () => resolve(), { once: true })
    script.addEventListener(
      'error',
      () => {
        script.remove()
        scriptPromise = null
        reject(new Error('Turnstile failed to load'))
      },
      { once: true },
    )
    if (!existing) document.head.appendChild(script)
  })

  return scriptPromise
}

export function TurnstileWidget({
  onToken,
}: {
  onToken: (token: string | null) => void
}) {
  const containerRef = useRef<HTMLDivElement>(null)
  const onTokenRef = useRef(onToken)
  const mode =
    import.meta.env.VITE_TURNSTILE_MODE ??
    (import.meta.env.DEV ? 'mock' : 'live')
  const siteKey = import.meta.env.VITE_TURNSTILE_SITE_KEY?.trim() ?? ''
  const [message, setMessage] = useState(() => {
    if (mode === 'mock') {
      return 'Test challenge active. Production uses Cloudflare Turnstile.'
    }
    if (!siteKey) {
      return 'Turnstile is not configured. Set VITE_TURNSTILE_SITE_KEY for this build.'
    }
    return 'Loading bot check…'
  })
  const [failed, setFailed] = useState(mode === 'live' && !siteKey)

  useEffect(() => {
    onTokenRef.current = onToken
  }, [onToken])

  useEffect(() => {
    if (mode === 'mock') {
      onTokenRef.current('test-turnstile-token')
      return
    }

    if (!siteKey) {
      onTokenRef.current(null)
      return
    }

    let active = true
    let widgetId: string | null = null

    void loadTurnstileScript()
      .then(() => {
        if (!active || !containerRef.current || !window.turnstile) return
        widgetId = window.turnstile.render(containerRef.current, {
          sitekey: siteKey,
          action: 'register',
          theme: 'auto',
          size: 'flexible',
          appearance: 'always',
          callback: (token) => {
            onTokenRef.current(token)
            setFailed(false)
            setMessage('Bot check complete.')
          },
          'expired-callback': () => {
            onTokenRef.current(null)
            setMessage('The bot check expired. Complete it again.')
          },
          'error-callback': () => {
            onTokenRef.current(null)
            setFailed(true)
            setMessage('The bot check failed. Please retry.')
          },
        })
      })
      .catch(() => {
        if (!active) return
        setFailed(true)
        setMessage('The bot check could not load. Check your connection and retry.')
        onTokenRef.current(null)
      })

    return () => {
      active = false
      if (widgetId && window.turnstile) {
        window.turnstile.remove(widgetId)
      }
    }
  }, [mode, siteKey])

  return (
    <div className="turnstile" data-testid="turnstile">
      {mode === 'live' && (
        <div ref={containerRef} className="turnstile__widget" />
      )}
      <p
        className={failed ? 'field-note field-note--error' : 'field-note'}
        aria-live="polite"
      >
        {message}
      </p>
    </div>
  )
}
