# ADR-0006: Deliver refresh credentials through a cookie and a body token

- Status: Accepted
- Date: 2026-10-21

## Context

The same authentication API must serve a same-origin React application and a
non-browser CLI or external client. A browser should never expose its refresh
token to persistent JavaScript storage. A CLI cannot rely on a browser cookie
jar and stores its refresh credential in the operating-system keyring.

The API also needs one contract that can be tested without separate web and CLI
servers. Returning a long-lived credential in JSON increases exposure if the
browser client accidentally persists it or an injection bug reads the response.

## Decision

Registration, login, and refresh responses always do both of the following:

1. set an `HttpOnly`, `Secure`, `SameSite=Strict` refresh cookie scoped to
   `/api/v1/auth`;
2. return the same opaque refresh token in the JSON response body for
   non-browser clients.

When both a cookie and a body token are present on refresh or logout, the cookie
wins. The React client must ignore the body refresh token, keep only the access
token in memory, and rely on the browser cookie jar for refresh. The CLI and
external clients treat the body token as a secret and must not log or persist it
in plaintext.

Access tokens are sent only through the `Authorization: Bearer` header. Version
one uses one active Ed25519 key pair and does not include a `kid` header;
rotating the pair invalidates existing access tokens.

## Consequences

- One API contract serves both client types without a client-controlled
  "return my refresh token" switch.
- The browser never needs JavaScript access to the refresh token.
- A cross-site scripting bug can still read the body token from a login or
  refresh response. Content Security Policy and input/output handling remain
  required; the body token is not treated as safe from XSS.
- A separate header or endpoint for CLI token delivery would add contract
  complexity without a security boundary, because a client can set any header
  it wants.
- Key rotation is an all-or-nothing session invalidation event in version one.

## Alternatives considered

- **Cookie-only delivery:** simplest for the browser, but forces the CLI to
  emulate a cookie jar and makes non-browser clients less explicit.
- **Body-only delivery:** avoids cookie state but exposes the refresh token to
  JavaScript in the browser, contradicting the web security goal.
- **A client-type header choosing cookie or body:** rejected because the header
  is untrusted client input and does not create a real trust boundary.
- **A `kid`-based key ring:** deferred until key rotation or multi-key
  verification is a product requirement.
