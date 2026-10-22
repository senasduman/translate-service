# TranslaGuard web client

React 19, TypeScript, and Vite client for the TranslaGuard demo. The browser
calls the same-origin `/api/v1` contract; it does not import Python code.

## Development

Start the API from the repository root, then:

```powershell
pnpm install
pnpm dev
```

Vite serves <http://127.0.0.1:5173> and proxies `/api`, `/health`, `/docs`, and
`/openapi.json` to <http://127.0.0.1:8000>. For a different API target:

```powershell
$env:VITE_API_PROXY_TARGET = "http://127.0.0.1:8001"
pnpm dev
```

Copy `.env.example` to `.env.local` to change public build-time settings.
`VITE_TURNSTILE_MODE=mock` is for local development and Playwright only. A
production build must use `VITE_TURNSTILE_MODE=live` and a public
`VITE_TURNSTILE_SITE_KEY`; the Turnstile secret key is server-only and must never
appear in a `VITE_*` variable.

## Checks

```powershell
pnpm lint
pnpm build
pnpm exec playwright install chromium
pnpm test:e2e
```

Playwright builds with the mock challenge, starts `vite preview`, and route-mocks
`/api/v1`, so the tests need no live API, database, Redis, Gemini key, or
Cloudflare account.

## Production assets

`pnpm build` writes `dist/`. For a local same-origin demo, set
`VITE_TURNSTILE_MODE=mock` before building; production builds must use the live
mode and a real site key. The root Dockerfile builds this directory in a Node
stage and copies it into the Python image at `/app/web`. FastAPI serves it when
`WEB_DIST_PATH` points at the build, using a guarded SPA history fallback,
immutable caching for hashed assets, and `no-cache` for `index.html`.

The production bundle is not cross-origin: access tokens are held only in
memory, and the refresh token travels in a scoped `HttpOnly` cookie. See
[ADR-0009](../../docs/adr/0009-browser-credentials-and-same-origin-spa.md).
