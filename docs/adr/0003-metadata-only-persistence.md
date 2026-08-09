# ADR-0003: Persist translation metadata but not text

- Status: Accepted
- Date: 2026-08-09

## Context

Translation text can contain personal, confidential, or regulated information.
The project needs usage reporting and performance evidence, but it does not need
translation history. Persisting content would create retention, access-control,
deletion, breach-impact, and privacy obligations that do not support the v1
goal.

Caching is still necessary to reduce latency and protect the Gemini quota, so a
blanket statement that the service never stores text would be inaccurate.

## Decision

PostgreSQL and logs store metadata only: user, languages, character count,
provider/model, cache status, duration, outcome, and stable error code.

Redis may temporarily hold translation results for 24 hours. Cache keys use
HMAC-SHA256 and values use AES-GCM with separate server-side secrets. No
reversible text fingerprint is persisted in PostgreSQL.

## Consequences

- The service cannot provide translation history in v1.
- Usage and latency can still be measured without retaining content.
- A Redis disclosure does not directly expose plaintext cached translations.
- The application must manage cache-key rotation and encryption-key rotation.
- Content is still sent to Gemini, so users must be warned about the provider's
  Free Tier data terms.

## Alternatives considered

- Store full history by default: rejected because it adds risk without a v1
  requirement.
- Store opt-in history: deferred until consent, deletion, export, and retention
  behavior can be designed together.
- Disable caching: rejected because it weakens performance and quota protection.

