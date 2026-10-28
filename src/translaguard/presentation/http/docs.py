"""Serve a designed OpenAPI reference page for the HTTP API."""

from __future__ import annotations

from html import escape
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

_ASSET_DIRECTORY = Path(__file__).resolve().with_name("docs_assets")
_ASSET_MEDIA_TYPES = {
    "docs.css": "text/css; charset=utf-8",
    "jetbrains-mono-400-normal-latin-ext.woff2": "font/woff2",
    "jetbrains-mono-400-normal-latin.woff2": "font/woff2",
    "source-serif-4-400-normal-latin-ext.woff2": "font/woff2",
    "source-serif-4-400-normal-latin.woff2": "font/woff2",
    "vt323-400-normal-latin-ext.woff2": "font/woff2",
    "vt323-400-normal-latin.woff2": "font/woff2",
}

_DOCS_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="color-scheme" content="dark" />
    <meta
      name="description"
      content="TranslaGuard HTTP API reference: authentication, translation, usage, languages, and health."
    />
    <title>__APP_NAME__ · API reference</title>
    <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
    <link
      rel="stylesheet"
      href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css"
    />
    <link rel="stylesheet" href="/docs/assets/docs.css" />
  </head>
  <body>
    <a class="skip-link" href="#main-content">Skip to content</a>

    <header class="site-header">
      <a class="brand" href="/" aria-label="TranslaGuard home">
        <span class="brand__mark" aria-hidden="true">TG</span>
        <span class="brand__name">TranslaGuard</span>
      </a>

      <span class="header-meta">
        GUARDED <strong>TRANSLATION</strong>
      </span>

      <nav class="site-nav" aria-label="API reference sections">
        <a href="#overview">Overview</a>
        <a href="#endpoints">Endpoints</a>
        <a href="/openapi.json">OpenAPI JSON</a>
      </nav>

      <span class="header-meta header-meta--end">
        SPEC <strong>v__APP_VERSION__</strong>
      </span>
    </header>

    <main id="main-content" class="docs-page" tabindex="-1">
      <section id="overview" class="docs-masthead" aria-labelledby="docs-title">
        <div class="manual-meta-row">
          <span>FIG_005 · HTTP contract · 2026</span>
          <span class="right">openapi 3.1 · same-origin · no-store</span>
        </div>

        <h1 id="docs-title" class="manual-title">
          API reference. <span>Every route, one guard.</span>
        </h1>

        <p class="lede">
          The contract behind the translation workspace: authentication,
          translation, usage, languages, and health. The endpoint index below is
          generated from the running application, so the schema and the service
          cannot drift apart.
        </p>

        <p class="manual-attribution">
          Access tokens stay in memory in the web client. Refresh tokens live in
          an HttpOnly, SameSite cookie. Protected routes require a bearer access
          token, and provider responses must match the requested language and
          the fixed JSON envelope.
        </p>

        <div class="masthead-cta">
          <a class="masthead-btn masthead-btn--primary" href="#endpoints">
            Endpoint index
          </a>
          <a class="masthead-btn" href="/openapi.json">OpenAPI JSON</a>
          <a class="masthead-btn" href="/">Translation app</a>
          <a class="masthead-btn" href="/health/ready">Readiness probe</a>
        </div>

        <div class="masthead-install">
          <div class="masthead-install-bar">
            <span>Contract</span>
            <span>v__APP_VERSION__</span>
          </div>
          <pre><span class="cmd-prompt">POST</span> /api/v1/auth/login
<span class="cmd-prompt">&gt;</span> {"username":"demo","password":"…"}
<span class="cmd-prompt">&lt;</span> <span class="cmd-skill">200 OK</span> {"access_token":"…","token_type":"bearer","expires_in":…}

<span class="cmd-prompt">POST</span> /api/v1/translations
<span class="cmd-prompt">&gt;</span> {"text":"…","target_language":"de"}
<span class="cmd-prompt">&lt;</span> <span class="cmd-skill">200 OK</span> {"translation":"…","cached":true,"latency_ms":842}</pre>
          <div class="masthead-install-agents">
            <span class="agent-chip">
              <span class="tick" aria-hidden="true">▸</span>
              Bearer access token
            </span>
            <span class="agent-chip">
              <span class="tick" aria-hidden="true">▸</span>
              HttpOnly refresh cookie
            </span>
            <span class="agent-chip">
              <span class="tick" aria-hidden="true">▸</span>
              JSON problem details
            </span>
          </div>
        </div>

        <span class="ascii-rule" aria-hidden="true"></span>
      </section>

      <div class="docs-notice-row">
        <aside class="notice notice--quiet" aria-label="Authorization note">
          <strong>Authorize protected routes</strong>
          <p>
            Sign in through <code>POST /api/v1/auth/login</code>, copy the
            returned <code>access_token</code>, then choose
            <strong>Authorize</strong> in the index below. The page stores the
            token in this browser tab only.
          </p>
        </aside>
        <aside class="notice notice--warm" aria-label="Live request notice">
          <strong>Live requests</strong>
          <p>
            Try it out sends real traffic to this API. A translation cache miss
            can consume provider quota, and per-user rate limits apply. Keep
            test text harmless and under 5,000 characters.
          </p>
        </aside>
      </div>

      <section
        id="endpoints"
        class="docs-reference"
        aria-labelledby="endpoints-title"
      >
        <div class="docs-reference__heading">
          <div>
            <p class="eyebrow">FIG_006 · ENDPOINTS</p>
            <h2 id="endpoints-title">HTTP reference</h2>
          </div>
          <span class="status-dot">
            <span aria-hidden="true"></span>
            Live schema
          </span>
        </div>

        <noscript>
          <p class="docs-fallback">
            The interactive reference needs JavaScript. Read the generated
            schema directly at <a href="/openapi.json">/openapi.json</a>.
          </p>
        </noscript>

        <div id="swagger-ui">
          <p class="docs-loading" role="status">Loading the OpenAPI schema…</p>
        </div>
      </section>
    </main>

    <footer class="site-footer">
      <span>TranslaGuard · FastAPI, React, Gemini</span>
      <span>
        <a href="/">Translation app</a> ·
        <a href="/openapi.json">OpenAPI JSON</a>
      </span>
    </footer>

    <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
    <script>
      (function () {
        var target = document.getElementById("swagger-ui");
        if (typeof SwaggerUIBundle === "undefined") {
          target.innerHTML =
            '<p class="docs-fallback">The interactive reference could not load. Read the generated schema at <a href="/openapi.json">/openapi.json</a>.</p>';
          return;
        }
        SwaggerUIBundle({
          url: "/openapi.json",
          dom_id: "#swagger-ui",
          layout: "BaseLayout",
          deepLinking: true,
          displayRequestDuration: true,
          docExpansion: "list",
          defaultModelsExpandDepth: 1,
          defaultModelExpandDepth: 2,
          filter: true,
          persistAuthorization: true,
          tryItOutEnabled: false,
          withCredentials: true,
          syntaxHighlight: { activated: true, theme: "agate" },
          presets: [
            SwaggerUIBundle.presets.apis,
            SwaggerUIBundle.SwaggerUIStandalonePreset,
          ],
        });
      })();
    </script>
  </body>
</html>
"""


def render_api_docs(*, app_name: str, app_version: str) -> str:
    """Render the documentation shell with escaped public metadata."""

    return _DOCS_HTML.replace("__APP_NAME__", escape(app_name)).replace(
        "__APP_VERSION__", escape(app_version)
    )


def install_api_docs(app: FastAPI, *, app_name: str, app_version: str) -> None:
    """Register the themed reference page and its local assets."""

    @app.get("/docs", include_in_schema=False)
    async def api_reference() -> HTMLResponse:
        return HTMLResponse(
            render_api_docs(app_name=app_name, app_version=app_version),
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/docs/assets/{asset_name}", include_in_schema=False)
    async def api_reference_asset(asset_name: str) -> FileResponse:
        media_type = _ASSET_MEDIA_TYPES.get(asset_name)
        if media_type is None:
            raise HTTPException(status_code=404)
        cache_control = (
            "no-cache"
            if asset_name.endswith(".css")
            else "public, max-age=31536000, immutable"
        )
        return FileResponse(
            _ASSET_DIRECTORY / asset_name,
            media_type=media_type,
            headers={"Cache-Control": cache_control},
        )
