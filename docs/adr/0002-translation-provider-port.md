# ADR-0002: Keep translation behind a provider port

- Status: Accepted
- Date: 2026-08-09

## Context

Gemini Flash is the only provider family planned for version one. At the time of
this decision the target model was Gemini 2.5 Flash; the current default is
Gemini 3.8 Flash because the provider no longer offers 2.5 Flash to new API
users. The model remains configuration. Its SDK models, exceptions, quota
behavior, and response format should not become the public API or application
contract. DeepL was considered as a fallback, but API Free registration collects
payment information and conflicts with the card-free deployment goal.

## Decision

Define a small asynchronous `TranslationProvider` port owned by the application.
Implement one Gemini adapter. Normalize provider output and errors into
application-owned types. Do not implement a silent fallback in version one.

The selected model name and prompt/schema version remain configuration and are
part of the cache key.

## Consequences

- Gemini can be upgraded or replaced without changing use cases or HTTP schemas.
- Tests use a deterministic fake provider and need no API quota.
- There is a small amount of mapping code around the official SDK.
- Provider-specific features are unavailable until explicitly added to the
  application contract.

## Alternatives considered

- Call `google-genai` directly from routes: rejected because it leaks vendor
  types and makes core tests dependent on the network.
- Gemini plus automatic DeepL fallback: rejected because of the card-free goal,
  inconsistent language coverage, and hidden result-quality changes.
- Public free translation instances: rejected because of uncertain privacy,
  reliability, and service-level behavior.

