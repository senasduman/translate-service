# ADR-0009: Keep browser credentials in memory and serve the SPA same-origin

- Status: Accepted
- Date: 2026-10-22

## Context

Milestone 4 adds a browser client to an API that already issues short-lived
access tokens and rotating refresh tokens. The client must survive page reloads,
refresh tokens transparently, and avoid becoming a new credential-leak surface.
The deployment target is one free web service, so a separate static host or
cross-origin API would add cookie, CORS, and CSP complexity without a product
benefit.

The client also needs Cloudflare Turnstile for registration. Turnstile requires a
public site key in the browser and a secret key on the server, and local tests
must not depend on the Cloudflare network.

## Decision

### Credentials

- The access token is held in a module-scoped API client only. It is never
  written to `localStorage`, `sessionStorage`, IndexedDB, or a JavaScript-readable
  cookie.
- The refresh token is accepted only through the existing `HttpOnly`, `Secure`,
  `SameSite=Strict` cookie scoped to `/api/v1/auth`. The browser ignores the
  refresh token in the JSON response body.
- A page load calls `POST /api/v1/auth/refresh` to restore the session. A shared
  in-flight refresh promise prevents concurrent callers from rotating the same
  refresh token twice.
- The client schedules a refresh one minute before access-token expiry. A `401`
  from a protected request triggers one shared refresh and one retry. If the
  refresh is rejected, the in-memory token is cleared and the interface returns to
  sign-in.

### Same-origin delivery

- The React application lives in `clients/web` and calls the relative
  `/api/v1` contract.
- Vite proxies API, health, and documentation paths to the local FastAPI process
  during development.
- A production build is served by FastAPI from `WEB_DIST_PATH` on the same
  origin. FastAPI serves hashed assets with an immutable cache policy,
  `index.html` with `no-cache`, and a guarded history fallback. Unknown `/api`,
  `/health`, `/docs`, and `/openapi.json` paths never return the SPA.
- The root Dockerfile builds the client in a Node stage and copies only the
  compiled assets into the non-root Python runtime image.
- A security-header middleware adds CSP, `nosniff`, `DENY` framing, a strict
  referrer policy, a permissions policy, and HSTS on HTTPS. The CSP permits the
  bundle and Cloudflare Turnstile but not inline scripts or framing. Swagger UI
  is exempt so its documentation assets continue to load.

### Turnstile configuration

- `VITE_TURNSTILE_MODE=live` loads the Cloudflare widget and requires a public
  `VITE_TURNSTILE_SITE_KEY` at build time.
- `VITE_TURNSTILE_MODE=mock` emits a deterministic test token and is restricted
  to local development and Playwright builds. It cannot bypass a production
  server with Turnstile enabled.
- The production and test site keys come from separate Cloudflare
  configurations. The secret key is server-only and never appears in a `VITE_*`
  variable.

### Verification

Playwright builds with the mock challenge, starts Vite preview, and route-mocks
the API. The browser suite covers registration, login, transparent refresh,
logout, translation indicators, storage hygiene, the Injection Lab, and mobile
overflow. CI also builds the production image with the mock challenge. Live
Turnstile and live API calls remain outside the default suite.

## Consequences

- Reloading the page depends on a valid refresh cookie. If refresh fails, the
  user signs in again; no access credential survives in browser storage.
- An XSS vulnerability can still read an in-memory token while the page is open.
  The CSP, React escaping, and absence of untrusted HTML reduce that surface but
  do not eliminate it.
- Same-origin delivery avoids CORS and third-party-cookie behavior. A future
  separately hosted client would require a new CORS, cookie-domain, and CSP
  decision.
- A production build with an empty or incorrect site key is visibly
  misconfigured rather than silently falling back to a mock challenge.
- Route-mocked Playwright tests verify client behavior but do not replace live
  API, Turnstile, or deployment smoke tests.

## Alternatives considered

- **Store the access token in `localStorage`:** rejected because any script on the
  origin could read it persistently.
- **Store both tokens in `HttpOnly` cookies and call the API with cookies:** would
  require a new CSRF-token design for every mutation; the existing bearer plus
  scoped refresh-cookie split already works.
- **Serve the SPA from a separate static host:** rejected for this deployment
  because it adds CORS and cookie-domain complexity to a free single-service
  target.
- **Use the real Turnstile widget in Playwright:** rejected because it makes the
  suite depend on Cloudflare availability and test-key configuration.
