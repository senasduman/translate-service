import type { Usage } from '../api'

interface UsagePanelProps {
  usage: Usage | null
  loading: boolean
  error: string | null
  onRefresh: () => void
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat().format(value)
}

export function UsagePanel({
  usage,
  loading,
  error,
  onRefresh,
}: UsagePanelProps) {
  const cacheHitRate =
    usage && usage.requests > 0
      ? Math.round((usage.cache_hits / usage.requests) * 100)
      : 0

  return (
    <section className="panel usage-panel" aria-labelledby="usage-title">
      <div className="panel__heading">
        <div>
          <p className="eyebrow">FIG_004 · metadata only</p>
          <h2 id="usage-title">Today&apos;s usage</h2>
        </div>
        <button
          type="button"
          className="text-button"
          onClick={onRefresh}
          disabled={loading}
          aria-label="Refresh usage"
        >
          {loading ? 'Refreshing…' : 'Refresh'}
        </button>
      </div>

      {error && (
        <p className="inline-alert inline-alert--error" role="status">
          {error}
        </p>
      )}

      {usage ? (
        <>
          <p className="usage-panel__date">
            UTC date: <time dateTime={usage.date}>{usage.date}</time>
          </p>
          <dl className="stats">
            <div className="stat">
              <dt>Requests</dt>
              <dd>{formatNumber(usage.requests)}</dd>
            </div>
            <div className="stat">
              <dt>Cache hits</dt>
              <dd>{formatNumber(usage.cache_hits)}</dd>
            </div>
            <div className="stat">
              <dt>Provider attempts</dt>
              <dd>{formatNumber(usage.provider_attempts)}</dd>
            </div>
            <div className="stat">
              <dt>Cache hit rate</dt>
              <dd>{cacheHitRate}%</dd>
            </div>
          </dl>
          <div className="usage-panel__characters">
            <span>
              Input characters: <strong>{formatNumber(usage.input_characters)}</strong>
            </span>
            <span>
              Output characters:{' '}
              <strong>{formatNumber(usage.output_characters)}</strong>
            </span>
            <span>
              Tokens in / out:{' '}
              <strong>
                {formatNumber(usage.input_tokens)} /{' '}
                {formatNumber(usage.output_tokens)}
              </strong>
            </span>
          </div>
          <p className="field-note">
            Counts include metadata only. Source text and translations are never
            stored in this usage record.
          </p>
        </>
      ) : (
        !error && <p className="muted">Loading usage…</p>
      )}
    </section>
  )
}
