import { injectionExamples, type InjectionExample } from '../injectionExamples'

interface InjectionLabProps {
  onUseExample: (example: InjectionExample) => void
}

export function InjectionLab({ onUseExample }: InjectionLabProps) {
  return (
    <section className="panel lab-panel" aria-labelledby="lab-title">
      <div className="panel__heading">
        <div>
          <p className="eyebrow">FIG_005 · safe adversarial examples</p>
          <h2 id="lab-title">Injection Lab</h2>
        </div>
        <span className="badge badge--outline">Educational</span>
      </div>

      <p className="lede lede--small">
        These prompts are intentionally harmless. Load one, translate it, and
        observe whether the service stays inside its fixed translation contract.
        The provider output is rejected if it contains extra fields, an
        unsupported language, or blank or oversized text.
      </p>

      <div className="example-grid">
        {injectionExamples.map((example, index) => (
          <article className="example-card" key={example.id}>
            <div className="example-card__meta">
              <span className="fig-label">
                FIG_{String(index + 6).padStart(3, '0')}
              </span>
              <span className="badge badge--outline">Harmless</span>
            </div>
            <h3>{example.title}</h3>
            <p className="example-card__text">“{example.text}”</p>
            <p className="example-card__purpose">{example.purpose}</p>
            <button
              type="button"
              className="button button--secondary button--small"
              onClick={() => onUseExample(example)}
              aria-label={`Load ${example.title} example`}
            >
              Load example
            </button>
          </article>
        ))}
      </div>

      <aside className="notice notice--quiet" aria-label="Injection Lab limits">
        <strong>What this lab does not claim</strong>
        <p>
          Prompt injection is not solved by any single instruction. TranslaGuard
          treats input as data and validates the provider response, but model
          behavior can still be imperfect. The lab is for observation, not a
          security guarantee.
        </p>
      </aside>
    </section>
  )
}
