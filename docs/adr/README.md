# Architecture Decision Records

Architecture Decision Records capture decisions that materially affect the
system. They preserve the context and trade-offs so that future changes are made
deliberately rather than by accident.

Status values are `Proposed`, `Accepted`, `Superseded`, or `Rejected`.

## Current records

- [ADR-0001: Use Clean Architecture inside a modular monolith](0001-clean-architecture.md)
- [ADR-0002: Keep translation behind a provider port](0002-translation-provider-port.md)
- [ADR-0003: Persist translation metadata but not text](0003-metadata-only-persistence.md)
- [ADR-0004: Implement first-party username authentication](0004-first-party-authentication.md)
- [ADR-0005: Use Ollaya as the local translation decision backend](0005-use-ollaya-as-local-decision-backend.md)
- [ADR-0006: Deliver refresh credentials through a cookie and a body token](0006-refresh-token-transport.md)
- [ADR-0007: Use a fixed JSON envelope and strict schema for Gemini](0007-fixed-json-envelope-and-strict-gemini-schema.md)
- [ADR-0008: Use an encrypted cache, token-bucket budgets, and coalesced retries](0008-encrypted-cache-budgets-and-coalesced-retries.md)
- [ADR-0009: Keep browser credentials in memory and serve the SPA same-origin](0009-browser-credentials-and-same-origin-spa.md)
- [ADR-0010: Store CLI refresh credentials in the OS keyring and keep stdout pipe-safe](0010-cli-keyring-credentials-and-stdout-contract.md)
- [ADR-0011: Run production migrations outside the free web service](0011-run-migrations-outside-the-free-web-service.md)

New ADRs use the next four-digit number and include context, decision,
consequences, and alternatives considered.
