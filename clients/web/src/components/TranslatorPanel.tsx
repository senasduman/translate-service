import { useEffect, useRef, useState, type KeyboardEvent } from 'react'

import {
  ApiError,
  api,
  describeApiError,
  type Language,
  type RateLimitState,
  type TranslationResponse,
} from '../api'
import { MAX_SOURCE_CHARACTERS, countCodePoints } from '../validation'

interface TranslatorPanelProps {
  languages: Language[]
  languagesError: string | null
  text: string
  onTextChange: (text: string) => void
  onUsageRefresh: () => void
}

function suggestedTarget(languages: Language[]): string {
  if (languages.length === 0) return ''
  const preferred = navigator.language.split('-')[0]?.toLowerCase()
  if (
    preferred &&
    preferred !== 'en' &&
    languages.some((language) => language.code === preferred)
  ) {
    return preferred
  }
  return languages.some((language) => language.code === 'tr')
    ? 'tr'
    : languages[0].code
}

function formatLatency(milliseconds: number): string {
  if (milliseconds < 1_000) return `${milliseconds} ms`
  return `${(milliseconds / 1_000).toFixed(2)} s`
}

function languageName(languages: Language[], code: string): string {
  return languages.find((language) => language.code === code)?.name ?? code
}

export function TranslatorPanel({
  languages,
  languagesError,
  text,
  onTextChange,
  onUsageRefresh,
}: TranslatorPanelProps) {
  const [sourceLanguage, setSourceLanguage] = useState('auto')
  const [selectedTarget, setSelectedTarget] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<TranslationResponse | null>(null)
  const [rateLimit, setRateLimit] = useState<RateLimitState | null>(null)
  const [copyState, setCopyState] = useState<'idle' | 'copied' | 'failed'>(
    'idle',
  )
  const copyTimer = useRef<ReturnType<typeof setTimeout> | null>(null)

  const targetLanguage =
    selectedTarget &&
    languages.some((language) => language.code === selectedTarget)
      ? selectedTarget
      : suggestedTarget(languages)
  const characterCount = countCodePoints(text)
  const overLimit = characterCount > MAX_SOURCE_CHARACTERS
  const blank = text.trim().length === 0
  const sameLanguage =
    sourceLanguage !== 'auto' && sourceLanguage === targetLanguage
  const canTranslate =
    !pending &&
    !blank &&
    !overLimit &&
    !sameLanguage &&
    targetLanguage.length > 0 &&
    languages.length > 0

  useEffect(() => {
    return () => {
      if (copyTimer.current !== null) clearTimeout(copyTimer.current)
    }
  }, [])

  function handleSourceChange(nextSource: string) {
    setSourceLanguage(nextSource)
    if (nextSource !== 'auto' && nextSource === targetLanguage) {
      const fallback = languages.find(
        (language) => language.code !== nextSource,
      )?.code
      if (fallback) setSelectedTarget(fallback)
    }
  }

  async function translate() {
    if (!canTranslate) return
    setPending(true)
    setError(null)
    setCopyState('idle')
    try {
      const response = await api.translate(
        text,
        sourceLanguage,
        targetLanguage,
      )
      setResult(response.data)
      setRateLimit(response.rateLimit)
      onUsageRefresh()
    } catch (caught) {
      setError(describeApiError(caught))
      if (caught instanceof ApiError && caught.status === 429) {
        const retry = caught.retryAfterSeconds
        setRateLimit((current) =>
          current
            ? { ...current, remaining: 0, resetSeconds: retry ?? current.resetSeconds }
            : null,
        )
      }
    } finally {
      setPending(false)
    }
  }

  async function handleSubmit() {
    await translate()
  }

  function handleTextKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
      event.preventDefault()
      if (canTranslate) void translate()
    }
  }

  async function copyTranslation() {
    if (!result) return
    try {
      await navigator.clipboard.writeText(result.translation)
      setCopyState('copied')
    } catch {
      setCopyState('failed')
    }
    if (copyTimer.current !== null) clearTimeout(copyTimer.current)
    copyTimer.current = setTimeout(() => setCopyState('idle'), 2_000)
  }

  return (
    <section className="panel translator-panel" aria-labelledby="translator-title">
      <div className="panel__heading">
        <div>
          <p className="eyebrow">FIG_002 · gemini, guarded</p>
          <h2 id="translator-title">Translate with guardrails</h2>
        </div>
        <span className="status-dot">
          <span aria-hidden="true" />
          Encrypted cache
        </span>
      </div>

      <div className="contract-strip" aria-label="Output contract">
        <span>Input is data</span>
        <span>JSON only</span>
        <span>Language locked</span>
        <span>No-store headers</span>
      </div>

      {languagesError && (
        <p className="inline-alert inline-alert--error" role="alert">
          {languagesError}
        </p>
      )}

      <form
        className="translator-form"
        onSubmit={(event) => {
          event.preventDefault()
          void handleSubmit()
        }}
      >
        <div className="translator-form__controls">
          <div className="field field--compact">
            <label htmlFor="source-language">Source language</label>
            <select
              id="source-language"
              value={sourceLanguage}
              onChange={(event) => handleSourceChange(event.target.value)}
              disabled={languages.length === 0}
            >
              <option value="auto">Detect automatically</option>
              {languages.map((language) => (
                <option key={language.code} value={language.code}>
                  {language.name}
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            className="icon-button"
            onClick={() => {
              if (sourceLanguage === 'auto') return
              const previousSource = sourceLanguage
              setSourceLanguage(targetLanguage)
              setSelectedTarget(previousSource)
            }}
            disabled={sourceLanguage === 'auto' || !targetLanguage}
            aria-label="Swap source and target languages"
            title="Swap languages"
          >
            ⇄
          </button>

          <div className="field field--compact">
            <label htmlFor="target-language">Target language</label>
            <select
              id="target-language"
              value={targetLanguage}
              onChange={(event) => setSelectedTarget(event.target.value)}
              disabled={languages.length === 0}
            >
              {languages.length === 0 && <option value="">Loading…</option>}
              {languages.map((language) => (
                <option
                  key={language.code}
                  value={language.code}
                  disabled={
                    sourceLanguage !== 'auto' &&
                    language.code === sourceLanguage
                  }
                >
                  {language.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="field">
          <div className="field__label-row">
            <label htmlFor="translation-text">Text to translate</label>
            <span
              className={
                overLimit ? 'character-count character-count--error' : 'character-count'
              }
            >
              {characterCount.toLocaleString()} /{' '}
              {MAX_SOURCE_CHARACTERS.toLocaleString()}
            </span>
          </div>
          <textarea
            id="translation-text"
            name="text"
            rows={8}
            value={text}
            onChange={(event) => onTextChange(event.target.value)}
            onKeyDown={handleTextKeyDown}
            placeholder="Paste a message, a sentence, or an injection attempt…"
            aria-describedby="translation-text-help"
            aria-invalid={overLimit}
          />
          <p id="translation-text-help" className="field-note">
            Up to 5,000 characters. Ctrl+Enter translates. Text is sent to
            Gemini only on a cache miss.
          </p>
          {overLimit && (
            <p className="field-note field-note--error" role="alert">
              Remove {characterCount - MAX_SOURCE_CHARACTERS} character
              {characterCount - MAX_SOURCE_CHARACTERS === 1 ? '' : 's'} to
              continue.
            </p>
          )}
          {sameLanguage && (
            <p className="field-note field-note--error" role="alert">
              Source and target languages must differ, or use automatic
              detection.
            </p>
          )}
        </div>

        <div className="translator-form__actions">
          <button
            type="submit"
            className="button button--primary"
            disabled={!canTranslate}
            aria-busy={pending}
          >
            {pending ? 'Translating…' : 'Translate'}
          </button>
          <p className="field-note">
            Rate limits apply to every request, including cache hits.
          </p>
        </div>
      </form>

      {error && (
        <p className="inline-alert inline-alert--error" role="alert">
          {error}
        </p>
      )}

      {result && (
        <div className="translation-result" aria-live="polite">
          <div className="translation-result__header">
            <div>
              <p className="eyebrow">FIG_003 · validated output</p>
              <h3>
                {languageName(languages, result.source_language)}
                <span aria-hidden="true"> → </span>
                {languageName(languages, result.target_language)}
              </h3>
            </div>
            <span
              className={
                result.cached
                  ? 'badge badge--cache'
                  : 'badge badge--provider'
              }
            >
              {result.cached ? 'Cache hit' : 'Fresh provider call'}
            </span>
          </div>

          <p
            className="translation-result__text"
            lang={result.target_language}
          >
            {result.translation}
          </p>

          <div className="meta-row">
            <span>{formatLatency(result.latency_ms)}</span>
            <span>
              {result.provider} / {result.model}
            </span>
            <span>{result.cached ? 'No Gemini call' : 'Gemini called'}</span>
          </div>

          {rateLimit && (
            <p className="rate-limit" role="status">
              <strong>{rateLimit.remaining}</strong> of {rateLimit.limit}{' '}
              requests left this minute · resets in {rateLimit.resetSeconds}s
            </p>
          )}

          <div className="translation-result__actions">
            <button
              type="button"
              className="button button--secondary"
              onClick={() => void copyTranslation()}
            >
              {copyState === 'copied'
                ? 'Copied'
                : copyState === 'failed'
                  ? 'Copy failed'
                  : 'Copy translation'}
            </button>
            <span className="field-note">
              Response is marked <code>no-store</code>.
            </span>
          </div>
        </div>
      )}
    </section>
  )
}
