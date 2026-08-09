# ADR-0004: Implement first-party username authentication

- Status: Accepted
- Date: 2026-08-09

## Context

The project is intended to teach password storage, JWT validation, refresh-token
rotation, browser cookies, CLI credentials, and abuse prevention. A managed
identity provider would be safer for many real products but would hide much of
that learning surface.

Free email delivery and verified email ownership also introduce domain and
provider requirements. Version one does not require identity recovery or email
communication.

## Decision

Use lowercase username/password accounts. Hash passwords with Argon2id. Issue
15-minute Ed25519 access JWTs and opaque 30-day refresh tokens. Rotate refresh
tokens on every use, store only their hashes, and revoke a token family when a
consumed token is replayed.

Protect public registration with Cloudflare Turnstile and IP limits. Do not add
email verification or password recovery in version one.

## Consequences

- The project exposes important authentication concepts for study and testing.
- A forgotten password means the demo account cannot be recovered.
- Usernames do not prove a real-world identity.
- The implementation carries more security responsibility than managed auth and
  must be presented as educational, not as a general-purpose identity service.
- A future migration to managed identity will require a deliberate account and
  session migration plan.

## Alternatives considered

- Supabase Auth: rejected for v1 because first-party authentication is an
  explicit learning goal.
- API keys only: rejected because it removes the user-session learning goals.
- Email/password without verification: rejected because an unverified address
  creates misleading ownership and recovery expectations.
- Invite-only accounts: stronger quota protection, but worse for an instantly
  accessible portfolio demo.

