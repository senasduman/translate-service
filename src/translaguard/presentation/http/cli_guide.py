"""Serve a designed, step-by-step guide for the local command-line client."""

from __future__ import annotations

from html import escape

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from translaguard.presentation.http.manual_assets import (
    ASSET_DIRECTORY,
    FONT_MEDIA_TYPES,
)

_ASSET_MEDIA_TYPES = {
    "cli.css": "text/css; charset=utf-8",
    "cli.js": "text/javascript; charset=utf-8",
    **FONT_MEDIA_TYPES,
}

_CLI_HTML = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="color-scheme" content="dark" />
    <meta
      name="description"
      content="Install and use the TranslaGuard CLI: sign in, translate, inspect languages and usage, and sign out."
    />
    <title>__APP_NAME__ · CLI guide</title>
    <link rel="icon" href="/favicon.svg" type="image/svg+xml" />
    <link rel="stylesheet" href="/docs/assets/docs.css" />
    <link rel="stylesheet" href="/cli/assets/cli.css" />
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

      <nav class="site-nav" aria-label="CLI guide sections">
        <a href="#step-01">Install</a>
        <a href="#steps">Steps</a>
        <a href="#exit-codes">Exit codes</a>
        <a href="/docs">API reference</a>
      </nav>

      <span class="header-meta header-meta--end">
        CLI <strong>v__APP_VERSION__</strong>
      </span>
    </header>

    <main id="main-content" class="cli-page" tabindex="-1">
      <section class="docs-masthead cli-masthead" aria-labelledby="cli-title">
        <div class="manual-meta-row">
          <span>FIG_007 · LOCAL CLI · 2026</span>
          <span class="right">python 3.12+ · uv · keyring</span>
        </div>

        <h1 id="cli-title" class="manual-title">
          The API, from your terminal. <span>Seven steps, one guard.</span>
        </h1>

        <p class="lede">
          A thin HTTP client for the public <code>/api/v1</code> contract. It
          never imports server code and never touches PostgreSQL or Redis.
          Install it, sign in, translate, and pipe the result.
        </p>

        <p class="manual-attribution">
          Requirements: Python 3.12+, uv, an API origin, and a terminal in the
          repository root. The CLI keeps the refresh credential in the
          operating-system keyring; the access token stays in process memory.
        </p>

        <div class="masthead-cta">
          <a class="masthead-btn masthead-btn--primary" href="#step-01">
            Start at step 01
          </a>
          <a class="masthead-btn" href="#commands">Command map</a>
          <a class="masthead-btn" href="#exit-codes">Exit codes</a>
          <a class="masthead-btn" href="/docs">API reference</a>
        </div>

        <div
          class="masthead-install cli-quickstart"
          data-copy="uv sync --extra cli&#10;uv run translaguard --help&#10;uv run translaguard login --username ada&#10;uv run translaguard translate &quot;Good morning.&quot; --to tr"
        >
          <div class="masthead-install-bar">
            <span>Quick start</span>
            <span>PowerShell · bash</span>
          </div>
          <pre><span class="cmd-prompt">PS&gt;</span> uv sync --extra cli
<span class="cmd-prompt">PS&gt;</span> uv run translaguard --help
<span class="cmd-prompt">PS&gt;</span> uv run translaguard login --username ada
<span class="cmd-prompt">PS&gt;</span> uv run translaguard translate "Good morning." --to tr</pre>
          <div class="masthead-install-agents">
            <span class="agent-chip">
              <span class="tick" aria-hidden="true">▸</span>
              uv sync
            </span>
            <span class="agent-chip">
              <span class="tick" aria-hidden="true">▸</span>
              OS keyring
            </span>
            <span class="agent-chip">
              <span class="tick" aria-hidden="true">▸</span>
              Bearer token
            </span>
            <span class="agent-chip">
              <span class="tick" aria-hidden="true">▸</span>
              stdout only
            </span>
          </div>
        </div>

        <span class="ascii-rule" aria-hidden="true"></span>
      </section>

      <section id="commands" class="cli-section" aria-labelledby="commands-title">
        <div class="docs-reference__heading">
          <div>
            <p class="eyebrow">FIG_008 · COMMAND MAP</p>
            <h2 id="commands-title">Five commands, one contract.</h2>
          </div>
          <span class="status-dot">
            <span aria-hidden="true"></span>
            v__APP_VERSION__
          </span>
        </div>

        <nav class="cli-map" aria-label="CLI commands">
          <a class="cli-map__item" href="#step-03">
            <code class="cli-map__cmd">login</code>
            <span class="cli-map__desc">
              Store the refresh credential in the OS keyring.
            </span>
            <span class="cli-map__meta">
              <span class="cli-map__auth">keyring write</span>
              <span class="cli-map__step">step 03</span>
            </span>
          </a>

          <a class="cli-map__item" href="#step-05">
            <code class="cli-map__cmd">translate</code>
            <span class="cli-map__desc">
              Print one translation to stdout; metadata to stderr.
            </span>
            <span class="cli-map__meta">
              <span class="cli-map__auth">session required</span>
              <span class="cli-map__step">step 05</span>
            </span>
          </a>

          <a class="cli-map__item" href="#step-06">
            <code class="cli-map__cmd">languages</code>
            <span class="cli-map__desc">
              List every supported target language.
            </span>
            <span class="cli-map__meta">
              <span class="cli-map__auth cli-map__auth--public">public</span>
              <span class="cli-map__step">step 06</span>
            </span>
          </a>

          <a class="cli-map__item" href="#step-06">
            <code class="cli-map__cmd">usage</code>
            <span class="cli-map__desc">
              Show today&apos;s metadata-only counters.
            </span>
            <span class="cli-map__meta">
              <span class="cli-map__auth">session required</span>
              <span class="cli-map__step">step 06</span>
            </span>
          </a>

          <a class="cli-map__item" href="#step-07">
            <code class="cli-map__cmd">logout</code>
            <span class="cli-map__desc">
              Revoke the session and delete the keyring entry.
            </span>
            <span class="cli-map__meta">
              <span class="cli-map__auth cli-map__auth--neutral">
                revokes session
              </span>
              <span class="cli-map__step">step 07</span>
            </span>
          </a>
        </nav>
      </section>

      <section id="steps" class="cli-section" aria-labelledby="steps-title">
        <div class="docs-reference__heading">
          <div>
            <p class="eyebrow">FIG_009 · WALKTHROUGH</p>
            <h2 id="steps-title">Seven steps, start to finish.</h2>
          </div>
          <span class="status-dot">
            <span aria-hidden="true"></span>
            local first
          </span>
        </div>

        <div class="cli-steps">
          <article class="cli-step" id="step-01" aria-labelledby="step-01-title">
            <div class="cli-step__rail" aria-hidden="true">
              <span class="cli-step__num">01</span>
              <span class="cli-step__label">step</span>
            </div>
            <div class="cli-step__body">
              <p class="eyebrow">INSTALL · ~1 MIN</p>
              <h2 id="step-01-title">Install the client</h2>
              <p class="cli-step__text">
                Sync the optional CLI dependencies into the project
                environment. The console script and the module entry point run
                the same HTTP client.
              </p>
              <div
                class="cli-term"
                data-copy="uv sync --extra cli&#10;uv run translaguard --help"
              >
                <div class="cli-term__bar">
                  <span class="cli-term__name">terminal · install</span>
                  <span class="cli-term__lang">powershell</span>
                </div>
                <pre><span class="cmd-prompt">PS&gt;</span> uv sync --extra cli
<span class="cmd-prompt">PS&gt;</span> uv run translaguard --help
<span class="term-comment"># login · logout · translate · languages · usage</span></pre>
              </div>
              <p class="cli-note">
                Steps 03–07 assume <code>.venv</code> is active, so
                <code>translaguard</code> resolves to the entry point.
                Otherwise prefix every command with <code>uv run</code>.
                <code>python -m translaguard.cli</code> runs the same code.
              </p>
            </div>
          </article>

          <article class="cli-step" id="step-02" aria-labelledby="step-02-title">
            <div class="cli-step__rail" aria-hidden="true">
              <span class="cli-step__num">02</span>
              <span class="cli-step__label">step</span>
            </div>
            <div class="cli-step__body">
              <p class="eyebrow">ACCOUNT · ONE TIME</p>
              <h2 id="step-02-title">Create the account in the browser</h2>
              <p class="cli-step__text">
                Registration requires the Cloudflare Turnstile challenge, and
                the CLI deliberately does not automate it. Create the account
                once in the web client, then return here. The CLI never stores
                your password.
              </p>
              <div class="cli-browser">
                <div class="cli-term__bar">
                  <span class="cli-term__name">browser · registration</span>
                  <span class="cli-term__lang">turnstile</span>
                </div>
                <div class="cli-browser__body">
                  <p>
                    Open the workspace, create an account, and keep the
                    username. The password prompt comes later, in the terminal.
                  </p>
                  <a class="masthead-btn masthead-btn--primary" href="/">
                    Open the web client
                  </a>
                </div>
              </div>
              <p class="cli-note">
                No <code>register</code> command exists, and no password is
                written to disk. Only the refresh credential reaches the
                keyring.
              </p>
            </div>
          </article>

          <article class="cli-step" id="step-03" aria-labelledby="step-03-title">
            <div class="cli-step__rail" aria-hidden="true">
              <span class="cli-step__num">03</span>
              <span class="cli-step__label">step</span>
            </div>
            <div class="cli-step__body">
              <p class="eyebrow">SESSION · 1 MIN</p>
              <h2 id="step-03-title">Sign in once</h2>
              <p class="cli-step__text">
                The password is read from a hidden prompt. The fifteen-minute
                access token stays in process memory; the refresh credential
                goes to the operating-system keyring under
                <code>translaguard-cli</code>, keyed by the normalized API
                origin.
              </p>
              <div
                class="cli-term"
                data-copy="translaguard login --username ada"
              >
                <div class="cli-term__bar">
                  <span class="cli-term__name">terminal · sign in</span>
                  <span class="cli-term__lang">powershell</span>
                </div>
                <pre><span class="cmd-prompt">PS&gt;</span> translaguard login --username ada
<span class="term-meta">Password: ********</span>
<span class="term-success">Logged in as ada at http://127.0.0.1:8000.</span></pre>
              </div>
              <div
                class="cli-term"
                data-copy="Get-Content .\\password.txt | translaguard login --username ada --password-stdin"
              >
                <div class="cli-term__bar">
                  <span class="cli-term__name">terminal · scripts</span>
                  <span class="cli-term__lang">powershell</span>
                </div>
                <pre><span class="cmd-prompt">PS&gt;</span> Get-Content .\\password.txt | translaguard login --username ada --password-stdin</pre>
              </div>
              <p class="cli-note">
                Prefer <code>--password-stdin</code> in scripts: the secret
                stays out of shell history and process arguments. Delete the
                password file when the command finishes.
              </p>
            </div>
          </article>

          <article class="cli-step" id="step-04" aria-labelledby="step-04-title">
            <div class="cli-step__rail" aria-hidden="true">
              <span class="cli-step__num">04</span>
              <span class="cli-step__label">step</span>
            </div>
            <div class="cli-step__body">
              <p class="eyebrow">ORIGIN · ANY DEPLOYMENT</p>
              <h2 id="step-04-title">Point at the right server</h2>
              <p class="cli-step__text">
                The default origin is <code>http://127.0.0.1:8000</code>. Set
                <code>--base-url</code> or
                <code>TRANSLAGUARD_BASE_URL</code> for another deployment.
                Credentials are stored per origin, so local and hosted sessions
                do not overwrite each other.
              </p>
              <div
                class="cli-term"
                data-copy="$env:TRANSLAGUARD_BASE_URL = &quot;https://translaguard.example.com&quot;&#10;translaguard translate &quot;Hello, world.&quot; --to tr&#10;translaguard translate &quot;Hello, world.&quot; --to tr --base-url https://translaguard.example.com"
              >
                <div class="cli-term__bar">
                  <span class="cli-term__name">terminal · origin</span>
                  <span class="cli-term__lang">powershell</span>
                </div>
                <pre><span class="cmd-prompt">PS&gt;</span> $env:TRANSLAGUARD_BASE_URL = "https://translaguard.example.com"
<span class="cmd-prompt">PS&gt;</span> translaguard translate "Hello, world." --to tr
<span class="term-comment"># or pass the origin per command</span>
<span class="cmd-prompt">PS&gt;</span> translaguard translate "Hello, world." --to tr --base-url https://translaguard.example.com</pre>
              </div>
              <p class="cli-note">
                A trailing <code>/api/v1</code> is accepted and removed before
                the origin is stored. Examples use PowerShell syntax; on bash
                or zsh, export variables with
                <code>export NAME=value</code>.
              </p>
            </div>
          </article>

          <article class="cli-step" id="step-05" aria-labelledby="step-05-title">
            <div class="cli-step__rail" aria-hidden="true">
              <span class="cli-step__num">05</span>
              <span class="cli-step__label">step</span>
            </div>
            <div class="cli-step__body">
              <p class="eyebrow">TRANSLATE · THE CORE LOOP</p>
              <h2 id="step-05-title">Translate and pipe</h2>
              <p class="cli-step__text">
                stdout contains only the translated text, so the command
                composes with pipes. stderr carries one metadata line: language
                pair, provider/model, cache status, latency, and the remaining
                rate limit.
              </p>
              <div
                class="cli-term"
                data-copy="translaguard translate &quot;Hello, world.&quot; --to tr"
              >
                <div class="cli-term__bar">
                  <span class="cli-term__name">terminal · translate</span>
                  <span class="cli-term__lang">powershell</span>
                </div>
                <pre><span class="cmd-prompt">PS&gt;</span> translaguard translate "Hello, world." --to tr
<span class="term-out">Merhaba, dünya.</span>
<span class="term-meta"><span class="term-tag">stderr</span> en-&gt;tr gemini/gemini-3.8-flash cached=no latency=842ms remaining=19/20</span></pre>
              </div>
              <div class="cli-term-grid">
                <div
                  class="cli-term"
                  data-copy="Get-Content .\\article.txt | translaguard translate --to de"
                >
                  <div class="cli-term__bar">
                    <span class="cli-term__name">terminal · stdin</span>
                    <span class="cli-term__lang">powershell</span>
                  </div>
                  <pre><span class="cmd-prompt">PS&gt;</span> Get-Content .\\article.txt | translaguard translate --to de</pre>
                </div>
                <div
                  class="cli-term"
                  data-copy="translaguard translate --file .\\article.txt --to de&#10;translaguard translate &quot;Hello, world.&quot; --to tr --quiet &gt; translation.txt&#10;translaguard translate &quot;Hello, world.&quot; --to tr --json"
                >
                  <div class="cli-term__bar">
                    <span class="cli-term__name">terminal · files</span>
                    <span class="cli-term__lang">powershell</span>
                  </div>
                  <pre><span class="cmd-prompt">PS&gt;</span> translaguard translate --file .\\article.txt --to de
<span class="cmd-prompt">PS&gt;</span> translaguard translate "Hello, world." --to tr --quiet &gt; translation.txt
<span class="cmd-prompt">PS&gt;</span> translaguard translate "Hello, world." --to tr --json</pre>
                </div>
              </div>
              <p class="cli-note">
                Source defaults to <code>auto</code>; pass
                <code>--from en</code> to pin it. The CLI rejects blank input,
                conflicting text sources, invalid UTF-8, and text over 5,000
                characters before any request leaves the machine.
              </p>
              <p class="cli-note cli-note--warm">
                Translation text is sent to the configured model provider. Do
                not submit secrets, credentials, or personal data.
              </p>
            </div>
          </article>

          <article class="cli-step" id="step-06" aria-labelledby="step-06-title">
            <div class="cli-step__rail" aria-hidden="true">
              <span class="cli-step__num">06</span>
              <span class="cli-step__label">step</span>
            </div>
            <div class="cli-step__body">
              <p class="eyebrow">INSPECT · PUBLIC + SESSION</p>
              <h2 id="step-06-title">Read languages and usage</h2>
              <p class="cli-step__text">
                <code>languages</code> is public and prints one code-name row
                per target, with a count on stderr. <code>usage</code>
                refreshes the session and prints today&apos;s metadata-only
                counters.
              </p>
              <div class="cli-term-grid">
                <div class="cli-term" data-copy="translaguard languages">
                  <div class="cli-term__bar">
                    <span class="cli-term__name">terminal · languages</span>
                    <span class="cli-term__lang">public</span>
                  </div>
                  <pre><span class="cmd-prompt">PS&gt;</span> translaguard languages
<span class="term-out">ar  Arabic</span>
<span class="term-out">bg  Bulgarian</span>
<span class="term-out">cs  Czech</span>
<span class="term-comment">…</span>
<span class="term-meta"><span class="term-tag">stderr</span> 33 languages (languages-v1), auto-detect on</span></pre>
                </div>
                <div class="cli-term" data-copy="translaguard usage">
                  <div class="cli-term__bar">
                    <span class="cli-term__name">terminal · usage</span>
                    <span class="cli-term__lang">session</span>
                  </div>
                  <pre><span class="cmd-prompt">PS&gt;</span> translaguard usage
<span class="term-out">date              2026-10-28</span>
<span class="term-out">requests          4</span>
<span class="term-out">cache hits        1</span>
<span class="term-out">provider attempts 3</span>
<span class="term-out">input characters  1284</span>
<span class="term-out">output characters 1502</span>
<span class="term-out">input tokens      321</span>
<span class="term-out">output tokens     388</span></pre>
                </div>
              </div>
              <p class="cli-note">
                Both commands accept <code>--json</code> for scripts.
                <code>languages</code> works signed out; <code>usage</code>
                needs a valid session.
              </p>
            </div>
          </article>

          <article class="cli-step" id="step-07" aria-labelledby="step-07-title">
            <div class="cli-step__rail" aria-hidden="true">
              <span class="cli-step__num">07</span>
              <span class="cli-step__label">step</span>
            </div>
            <div class="cli-step__body">
              <p class="eyebrow">CLEANUP · 1 COMMAND</p>
              <h2 id="step-07-title">Sign out cleanly</h2>
              <p class="cli-step__text">
                <code>logout</code> revokes the server session, denylists the
                access-token JTI, and deletes the keyring entry. If the network
                is unavailable, local credentials are kept so the command can
                be retried. If the server already considers the session
                invalid, the local entry is still removed.
              </p>
              <div class="cli-term" data-copy="translaguard logout">
                <div class="cli-term__bar">
                  <span class="cli-term__name">terminal · sign out</span>
                  <span class="cli-term__lang">powershell</span>
                </div>
                <pre><span class="cmd-prompt">PS&gt;</span> translaguard logout
<span class="term-success">Logged out from http://127.0.0.1:8000.</span></pre>
              </div>
              <p class="cli-note">
                No stored session? The command reports
                <code>No stored session for &lt;origin&gt;; nothing to do.</code>
                on stderr and exits 0.
              </p>
            </div>
          </article>
        </div>
      </section>

      <section
        id="exit-codes"
        class="cli-section"
        aria-labelledby="exit-codes-title"
      >
        <div class="docs-reference__heading">
          <div>
            <p class="eyebrow">FIG_010 · FAILURE MODES</p>
            <h2 id="exit-codes-title">Exit codes.</h2>
          </div>
          <span class="status-dot">
            <span aria-hidden="true"></span>
            stable for scripts
          </span>
        </div>

        <table class="cli-table">
          <caption class="visually-hidden">
            TranslaGuard CLI process exit codes
          </caption>
          <thead>
            <tr>
              <th scope="col">Code</th>
              <th scope="col">Result</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>0</td>
              <td><strong>Success.</strong> The command completed.</td>
            </tr>
            <tr>
              <td>2</td>
              <td>
                <strong>Usage or input.</strong> Invalid flags, blank text,
                conflicting sources, invalid UTF-8, or text over 5,000
                characters.
              </td>
            </tr>
            <tr>
              <td>3</td>
              <td>
                <strong>Not signed in.</strong> No keyring entry, a dead
                session, or an unavailable keyring.
              </td>
            </tr>
            <tr>
              <td>4</td>
              <td>
                <strong>Credential rejected.</strong> The server rejected the
                access or refresh token.
              </td>
            </tr>
            <tr>
              <td>5</td>
              <td>
                <strong>Network.</strong> Connection failure or timeout.
              </td>
            </tr>
            <tr>
              <td>6</td>
              <td>
                <strong>Request rejected.</strong> Rate limit or another
                rejected request.
              </td>
            </tr>
            <tr>
              <td>7</td>
              <td>
                <strong>Server failure.</strong> Server or dependency failure.
              </td>
            </tr>
            <tr>
              <td>130</td>
              <td>
                <strong>Interrupted.</strong> Ctrl+C during a command.
              </td>
            </tr>
          </tbody>
        </table>

        <p class="cli-note">
          Errors go to stderr. When the API returns RFC 9457 problem details,
          the CLI prints the stable <code>code</code> and
          <code>request_id</code>, so a failure can be matched to server logs.
        </p>
      </section>

      <section id="limits" class="cli-section" aria-labelledby="limits-title">
        <div class="docs-reference__heading">
          <div>
            <p class="eyebrow">FIG_011 · LIMITS</p>
            <h2 id="limits-title">Know before you pipe.</h2>
          </div>
          <span class="status-dot">
            <span aria-hidden="true"></span>
            no offline mode
          </span>
        </div>

        <div class="cli-limits">
          <div class="notice notice--warm notice--wide">
            <strong>Your text leaves the machine</strong>
            <p>
              Translation text is sent to the configured model provider. Do not
              submit secrets, credentials, or personal data.
            </p>
          </div>
          <div class="notice">
            <strong>Registration stays in the browser</strong>
            <p>
              Turnstile is not automated. Create the account in the web client,
              then sign in here. There is no <code>register</code> command.
            </p>
          </div>
          <div class="notice">
            <strong>One command per account at a time</strong>
            <p>
              Two simultaneous refreshes can rotate the same token. The server
              treats the second use as replay, revokes the token family, and
              requires a new login.
            </p>
          </div>
          <div class="notice">
            <strong>Headless Linux needs a keyring</strong>
            <p>
              A working Secret Service backend is required. There is no
              plaintext credential fallback.
            </p>
          </div>
          <div class="notice">
            <strong>5,000 characters per invocation</strong>
            <p>
              The limit is enforced before the request. There is no batch mode,
              offline mode, or multi-text input.
            </p>
          </div>
        </div>
      </section>
    </main>

    <footer class="site-footer">
      <span>TranslaGuard · FastAPI, React, Gemini</span>
      <span>
        <a href="/">Translation app</a> ·
        <a href="/docs">API reference</a> ·
        <a href="/openapi.json">OpenAPI JSON</a>
      </span>
    </footer>

    <script src="/cli/assets/cli.js" defer></script>
  </body>
</html>
"""


def render_cli_guide(*, app_name: str, app_version: str) -> str:
    """Render the CLI guide with escaped public metadata."""

    return _CLI_HTML.replace("__APP_NAME__", escape(app_name)).replace(
        "__APP_VERSION__", escape(app_version)
    )


def install_cli_guide(app: FastAPI, *, app_name: str, app_version: str) -> None:
    """Register the CLI guide and its local stylesheet and script."""

    @app.get("/cli", include_in_schema=False)
    async def cli_guide() -> HTMLResponse:
        return HTMLResponse(
            render_cli_guide(app_name=app_name, app_version=app_version),
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/cli/assets/{asset_name}", include_in_schema=False)
    async def cli_guide_asset(asset_name: str) -> FileResponse:
        media_type = _ASSET_MEDIA_TYPES.get(asset_name)
        if media_type is None:
            raise HTTPException(status_code=404)
        cache_control = (
            "no-cache"
            if asset_name.endswith((".css", ".js"))
            else "public, max-age=31536000, immutable"
        )
        return FileResponse(
            ASSET_DIRECTORY / asset_name,
            media_type=media_type,
            headers={"Cache-Control": cache_control},
        )
