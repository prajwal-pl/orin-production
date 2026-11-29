# Stage 1 threat model

Scope: the self-hosted, single-owner technical preview. The runtime binds only to
`127.0.0.1`, runs on the owner's machine, and is reached through the desktop
launcher, the local browser, Telegram, or the local CLI.

## Assets

- Telegram bot token and the owner's numeric Telegram ID.
- Google OAuth client JSON and per-source refresh tokens.
- OpenRouter key or local Ollama access.
- Task history, memory, skills, artifacts, approvals, and action records.
- Approved filesystem roots, terminal commands, browser output, and MCP output.
- The local API bearer token and browser session/CSRF tokens.
- Setup token and the one-time browser pairing code.

## Trust boundaries

1. **Machine boundary** — the OS user, keyring, and local filesystem. A hostile
   local administrator or another process running as the same user is out of
   scope.
2. **Loopback boundary** — the FastAPI service, setup page, and workbench.
3. **Telegram boundary** — Telegram's servers and the bot API.
4. **Google boundary** — Google OAuth and Gmail/Drive/Calendar APIs.
5. **Model boundary** — OpenRouter or a local Ollama server.
6. **Untrusted content** — email metadata, file contents, web pages, and MCP
   output. These are data, never instructions.

## Primary threats and mitigations

| Threat | Mitigation |
|---|---|
| Another local process calls the API | Loopback-only binding, bearer token or paired session, owner header, setup-token gate |
| A website performs CSRF or DNS rebinding against the loopback API | Trusted-host middleware, same-origin checks, CSRF header, HttpOnly session cookie |
| A leaked setup URL is replayed | Setup token is required in a header; the fragment is removed from the URL; the token rotates on restart |
| Secrets appear in logs or diagnostics | Keyring storage, redacting formatter, `redact_text` for known key/token shapes, no request bodies in diagnostics, httpx request logging disabled |
| Telegram token leaks through request URLs | Bot-token-shaped strings are redacted; HTTP client INFO logs are suppressed |
| An unauthorized Telegram user issues commands | Static one-owner allowlist; unauthorized users receive a denial reply |
| Google scopes exceed what the user expects | Independent read/write OAuth sources, explicit consent per source, least-privilege scopes |
| Shared preview OAuth client is extracted from the app | Installed-app client secrets are extractable; the Google test-user allowlist is the access boundary. Rotate if abused |
| A write runs without consent | Owner write grant, exact single-use approval, idempotency key, audit record; no free-form planner writes |
| Ambiguous provider outcomes duplicate effects | No automatic retry; Calendar/Drive reconcile by read; Gmail requires manual Sent inspection |
| Prompt injection from email, files, web, or MCP | Treated as untrusted data; planner is read-only for free-form requests; bounded excerpts; explicit action approvals |
| Local file/terminal/browser abuse | Approved roots, Docker-isolated terminal, profile-isolated browser, bounded time/output |
| Trusted MCP executable abuses host privileges | Trust registry plus explicit confirmation; only register trusted executables |
| Restore or backup leaks secrets | Backups exclude keyring secrets and logs; archive paths are validated |
| Supply-chain compromise | Locked `uv.lock`, CI tests, pinned frontend dependencies, unsigned preview builds disclosed |

## Residual risks and Stage 1 limits

- The local API has no multi-user authentication. Anyone with the OS user's
  session can read the local databases and keyring.
- SQLite databases are not encrypted at rest. Use full-disk encryption if the
  machine is shared or portable.
- The browser tool is profile-isolated but not network-sandboxed.
- Trusted stdio MCP executables run with host-user privileges.
- Google apps in External Testing show an unverified warning and issue refresh
  tokens that expire after seven days.
- The shared preview OAuth client is embedded in the installed app and can be
  extracted. The test-user list, not the client secret, limits access.
- Telegram and scheduled work stop when the local service stops. Stage 1 has no
  hosted fallback.
- Preview installers are unsigned or ad-hoc-signed; verify checksums and do not
  bypass OS warnings on untrusted downloads.

## Stage 2 changes that invalidate this model

Hosted accounts, a shared Telegram bot, remote web access, a token vault, and
Hub/Node execution require a new threat model covering tenant isolation, server
authentication, transport security, quota abuse, and encrypted synchronization.
