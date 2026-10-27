# Security Policy

TranslaGuard handles credentials, refresh sessions, and translation text. Please
report suspected vulnerabilities privately and do not include real secrets,
personal data, or translation content in a public issue.

## Supported versions

TranslaGuard has not published a tagged release yet. Security fixes target the
`main` branch and the most recent `0.1.x` version once a release exists.

| Version | Supported |
| --- | --- |
| `main` | yes |
| `0.1.x` | yes, after the first tagged release |
| older versions | no |

## Reporting a vulnerability

Use GitHub's private vulnerability reporting for this repository:

1. Open the repository's **Security** tab.
2. Choose **Advisories** and **Report a vulnerability**.
3. Include the affected component, version or commit, reproduction steps, and the
   impact you observed.

If private reporting is unavailable, contact the maintainer through the contact
options on the [maintainer's GitHub profile](https://github.com/senasduman). Do
not open a public issue with exploit details.

Please do not include:

- real API keys, JWTs, refresh tokens, or database/Redis credentials;
- real user data or translation text;
- data that belongs to someone else.

Use synthetic accounts and harmless text in a local or disposable environment.

## What to expect

This is a single-maintainer educational project without a paid support contract
or SLA. Reports are reviewed on a best-effort basis. The maintainer will try to
acknowledge a report, confirm the impact, prepare a fix, and coordinate
disclosure. Please allow reasonable time before publishing details.

## Scope

In scope:

- authentication and session handling (password hashing, JWT validation, refresh
  rotation, replay detection, logout, cookie transport);
- authorization bypasses or cross-user data access;
- injection or prompt-boundary bypasses that produce an unsafe public response;
- exposure of translation text, credentials, or secrets in logs, errors, the
  cache, or PostgreSQL;
- cache or rate-limit bypasses that defeat the documented controls;
- SSRF, path traversal, open redirect, or security-header regressions;
- dependency or container vulnerabilities with a demonstrated impact;
- deployment or configuration guidance that would create a real exposure.

Out of scope or lower priority:

- reports that require a compromised device, browser extension, or stolen
  keyring;
- denial-of-service claims that rely on exhausting a free-tier quota;
- missing best-practice headers with no demonstrated impact;
- prompt-injection strings that are already handled as untrusted data, unless
  they bypass validation and change a public response;
- social engineering of the maintainer or provider accounts.

LLM prompt injection is mitigated with layered controls, not eliminated. See
[docs/security.md](docs/security.md) for the threat model and residual risks.

## Safe research

- Test only against your own local or self-hosted instance.
- Do not access, modify, or exfiltrate another user's data.
- Do not run destructive load tests or intentionally exhaust provider quotas.
- Do not use real Gemini, Turnstile, Neon, or Upstash credentials in a public
  proof of concept.
- Stop and report if you encounter real user data.

## Recognition

There is no bug-bounty program. With your permission, the maintainer can credit
you in the advisory or release notes. Please state whether you want to be named.
