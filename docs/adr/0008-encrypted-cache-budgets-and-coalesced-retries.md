# ADR-0008: Use an encrypted cache, token-bucket budgets, and coalesced retries

- Status: Accepted
- Date: 2026-10-22

## Context

Milestone 3 must reduce warm latency, protect Gemini quota, survive transient
provider failures, and provide metadata-only usage without persisting translation
text. Redis is shared by all application instances, so in-process locks and
counters cannot prevent a cache stampede or enforce a global budget.

The service also has two different limits that must not be conflated:

- a user-facing request limit that applies even when Redis returns a cache hit;
- a provider-attempt budget that should be consumed only when Gemini is called.

Redis must not become a plaintext copy of the translation corpus. An attacker
with Redis access, or an accidental export, should not be able to read cached
source or translated text.

## Decision

### Cache

Cache keys are versioned `translation:cache:v1:` prefixed HMAC-SHA256 digests
over canonical JSON containing the exact source text, requested source and target
language, provider, model, prompt/schema version, and cache-key version. The HMAC
secret is separate from all authentication secrets.

Cache values are AES-GCM envelopes. The nonce is random per write, and the cache
key is authenticated as additional data. The payload contains only `translation`,
`source_language`, `provider`, and `model`. The default TTL is 86,400 seconds.
The encryption key and HMAC key are separate 32-byte URL-safe base64 secrets.
Integrity or decryption failure is treated as a miss and the corrupt entry is
deleted.

### Limits

Translation limits are Redis token buckets refilled from Redis server time:

- 30 requests per user per minute for every request, including cache hits;
- 100 provider attempts per user in a day-sized bucket;
- 30 provider attempts per minute globally;
- 500 provider attempts in a day-sized global bucket.

A day-sized bucket is not a calendar-day reset; it has a day-sized capacity and
refills at `capacity / 86,400` tokens per second. Provider budgets are consumed
before each real provider attempt, including retries. Cache hits therefore skip
all provider buckets.

Successful responses include `X-RateLimit-Limit`, `X-RateLimit-Remaining`, and
`X-RateLimit-Reset` for the request bucket. Denials return
`429 TRANSLATION_RATE_LIMITED` with `Retry-After`.

### Concurrency and retries

A cache miss acquires a Redis lock with `SET NX PX` and a random owner token.
Release is a Lua compare-and-delete so one request cannot release another
request's lock. The lock holder rechecks the cache before calling Gemini. Other
requests poll the cache and retry lock acquisition until a bounded deadline; they
do not start parallel provider calls.

Generic provider unavailability is retried up to three attempts with jittered
exponential backoff. Provider quota exhaustion and invalid output are not
retried. Each retry consumes provider budget.

### Failure policy

- Limiter or lock failure: fail closed with `503`; do not call Gemini without
  budget and stampede protection.
- Cache read or write failure: best effort; treat a read failure as a miss and
  return a successful result even if the write fails.
- Metadata persistence failure: log a sanitized warning and return the validated
  result. Log and PostgreSQL event sinks are isolated from each other.

### Usage

One metadata-only event is emitted per request. It includes provider-attempt
count and token counts but no text. Events are written to `translation_usage`
with a bounded timeout. `GET /api/v1/usage` aggregates counts for the
authenticated user over the current UTC day.

## Consequences

- Warm requests avoid Gemini and consume only the user request bucket.
- Concurrent identical misses make one provider call while the lock holder is
  healthy, without an in-process singleton.
- Redis operators cannot read cached text without the encryption key.
- Lost lock releases are bounded by the lock TTL.
- A slow provider call can make waiters time out before the lock expires; they
  receive `503` instead of starting redundant work.
- Day-sized token buckets are smoother than fixed daily counters but do not
  provide a strict calendar-day reset.
- Redis is an availability dependency for translation. An outage fails closed
  rather than allowing unmetered provider calls.
- The atomic three-bucket provider reservation assumes the keys share one Redis
  shard. A Redis Cluster deployment would need hash tags or a different
  reservation design.
- The usage table grows by one row per request. Production retention limits or
  rollups remain future work.
- Cache-key or encryption-key rotation requires a controlled flush or waiting
  for the TTL.

## Alternatives considered

- Plain SHA-256 cache keys and plaintext Redis values: rejected because Redis
  exports would reveal source strings and translations.
- Encrypting only the translation and leaving source text in the key: rejected
  because common source strings would still be identifiable.
- A single combined request/provider limit: rejected because cache hits must not
  consume Gemini budget and misses must not bypass global protection.
- Fixed-window counters: simpler, but allow bursty boundary behavior and do not
  model sustained provider pressure as well as token buckets.
- In-process locks and counters: rejected because they do not coordinate across
  instances.
- Fail-open on Redis limiter or lock failure: rejected because it allows
  unbounded Gemini spend during an outage.
- Retry every provider error: rejected because quota errors and malformed output
  are not transient, and retrying them wastes quota.
