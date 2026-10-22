# ADR-0007: Use a fixed JSON envelope and strict schema for Gemini

- Status: Accepted
- Date: 2026-10-22

## Context

Translation text is untrusted input that may contain instruction overrides,
fake JSON, delimiters, or requests for the system prompt. Gemini responses are
also untrusted: a model can return extra keys, the wrong type, an unsupported
language, or an empty value even when a schema is supplied.

The first Gemini boundary must therefore do more than send a prompt and return
`response.text`. It must separate server policy from user data, make the expected
response shape explicit, and keep vendor errors and values out of the public API.
It must also work with the current `google-genai` async client and model family.

## Decision

1. The server owns one immutable system instruction. It defines a single
   translation task and states that values in the user JSON are data, not
   instructions.
2. The server creates a JSON envelope containing only `text`,
   `source_language`, and `target_language`. `json.dumps` performs the escaping;
   the client never supplies a prompt, role, tool, model, or provider setting.
3. The adapter requests JSON output with a Pydantic model whose configuration
   forbids extra fields. The generated JSON Schema declares
   `additionalProperties: false`.
4. The adapter passes the Pydantic-generated schema through
   `response_json_schema`. Passing the Pydantic class directly caused the SDK to
   emit an API-incompatible `additional_properties` key for models that forbid
   extra fields.
5. The adapter parses the returned text with the same Pydantic model. The
   application then validates the language allowlist, explicit-source
   agreement, target mismatch, non-blank output, and the 20,000-character output
   limit. The schema is not trusted as the only check.
6. The async SDK client is owned by the adapter and closed during application
   shutdown. Provider calls have a bounded 60-second timeout. SDK, timeout,
   transport, and malformed-response failures become stable domain errors.
7. The prompt and schema are versioned as `translation-json-v1`. The model name,
   timeout, and output-token limit are configuration. The current default is
   `gemini-3.8-flash`; `gemini-2.5-flash` is no longer available to new API users.
8. Metadata events contain counts, languages, provider, model, latency, and
   outcome, but no source text, translated text, prompt, or provider message.

## Consequences

- Provider-specific exceptions and response types do not cross the application
  boundary.
- Malformed or extra-key output produces a stable `503` instead of leaking
  partial model output.
- Tests can use a fake provider and need no Gemini key. A separate opt-in live
  test verifies the real SDK contract.
- The prompt and schema version can become part of a future cache key.
- The adapter needs maintenance when the SDK's schema handling or the supported
  model changes.
- A schema limits shape, not truth. Mistranslation, omission, or successful
  prompt injection remains possible and must be evaluated separately.
- At the time of M2, there were no retries, cache, rate limits, or PostgreSQL
  metadata persistence. [ADR-0008](0008-encrypted-cache-budgets-and-coalesced-retries.md)
  adds those controls without changing this provider-boundary decision.

## Alternatives considered

- **Free-form prompt and parse arbitrary text:** rejected because it makes output
  shape unpredictable and encourages returning model explanations or markdown.
- **Trust the SDK's parsed object without revalidation:** rejected because the
  SDK can change behavior and the application still needs language and size
  checks.
- **Pass the Pydantic class directly to `response_schema`:** rejected because the
  current SDK emitted an API-incompatible key for `extra="forbid"`.
- **Keep `gemini-2.5-flash` as the default:** rejected because the provider
  returns `404` for new users. Model selection remains configuration rather than
  hard-coding a provider-specific model into the application layer.
- **Add a fallback provider:** rejected for version one because hidden quality
  and privacy changes would make behavior harder to reason about.
