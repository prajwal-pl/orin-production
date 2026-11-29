# Orin privacy notes

Applies to the **0.1.0 technical preview**. Orin is a self-hosted, single-owner,
local-first runtime. The project does not operate a hosted Orin service, a
shared bot, an account system, or a sync backend in this preview.

## What stays on this machine

- **Runtime data** in `~/.orion`: the main SQLite database (tasks, sessions,
  messages, events, memory, skills, grants, approvals, schedules, MCP records)
  and the companion databases for checkpoints, policy, actions, schedules, sync,
  and MCP.
- **Skills and artifacts** under `~/.orion/skills` and
  `~/.orion/database/artifacts`, including raw tool output and bounded excerpts.
- **Non-secret settings** in `~/.orion/config/settings.toml` (mode `0600`).
  Environment files such as `~/.orion/config/.env` are local files you control.
- **Logs** in `~/.orion/logs/orin.log`, rotated locally.
- **Backups** you create with `python -m orchestration.backup`; archives are
  written wherever you point them.
- **The workbench and API**, served only on `127.0.0.1`. Browser sessions are
  held in memory, use an HttpOnly cookie, and expire after 12 hours or sign-out.
- **Desktop launcher state**, including its generated API/setup tokens, which
  stay in the local process.

Orin writes no data to a project-operated server. There is no default telemetry,
analytics, crash reporting, or usage upload.

## What leaves this machine

Orin only contacts a provider when the capability you use requires it.

### Telegram (optional)

If you connect a bot, task requests, replies, approvals, and bot commands pass
through Telegram's servers and the Telegram Bot API. Telegram sees the bot token,
message contents, sender IDs, and normal network metadata. Orin stores the
messages it processes locally; Telegram retains its own copy under its policies.
The bot accepts only the configured owner.

### Google (optional)

When you connect Gmail, Drive, or Calendar, Orin exchanges an OAuth code for
tokens and calls Google APIs with the granted scopes:

- Reads: Gmail message metadata/headers, Drive file metadata, Calendar events.
- Writes, only if you separately enable and approve them: send a Gmail message,
  create a Calendar event, create a Drive folder.

Google sees the OAuth client, requested scopes, access token, API requests, and
your network address. Refresh tokens are kept in the OS keyring. Google may show
an unverified-app warning while the app is in External Testing; test users are
managed in the Google Cloud project. Preview builds may embed a shared OAuth
client, whose installed-app secret is extractable by design; the Google
test-user allowlist is the access boundary, not the client secret.

### Model provider (required for model-assisted work)

Orin routes inference to the model you configure:

- **OpenRouter or another hosted OpenAI-compatible provider:** the selected
  prompt leaves the machine. That prompt is built by the bounded context engine
  and can include the current request, a few relevant session messages, relevant
  memory records, read-source metadata needed for a summary, and bounded excerpts
  of tool output. Raw artifacts and the full transcript are not sent. Provider
  logging, retention, and training terms are the provider's policies.
- **Local Ollama:** inference stays on the machine (or the Ollama host you
  configure). No prompt leaves your network unless you point Ollama at a remote
  host.

Read workflows use deterministic local summaries when inference is unavailable
or the task budget is exhausted, so not every task calls a model.

### Other outbound connections

- **GitHub notifications:** a GET request to GitHub with your classic token.
- **Public URL fetches:** the browser tool fetches only a public HTTPS URL that
  appears verbatim in an owner request. The target site sees your network address
  and request. The browser profile is temporary and isolated from your normal
  Chrome profile, but this is not a network sandbox.
- **Telegram `getUpdates`/`getMe`** during setup and polling.
- **Docker**, if you use the terminal tool: the command runs in a bounded,
  networkless, read-only container with an approved workspace mount.
- **Trusted MCP servers:** a stdio MCP executable runs with your host-user
  privileges and can make any connection you could. Register only executables you
  trust, and treat their output as untrusted data.
- **Update checks:** none in the preview. Orin does not auto-update or phone home.

## Secrets

- Telegram bot tokens and OpenRouter API keys are stored in the OS keyring under
  the `orin.runtime` service. Google refresh tokens use `orin.google.oauth`.
- Environment variables always take precedence over stored values. This is
  deliberate for CI, headless machines, and advanced users.
- Orin does not write stored secrets to `settings.toml`, logs, diagnostics, or
  backups, and does not add them to model context on its own. Logs and
  diagnostics redact token-like strings and authorization headers. Avoid pasting
  secrets into a task request: request text is part of what a hosted model
  provider may receive.
- The API bearer token (`ORIN_API_TOKEN`) and the browser pairing code are
  local-only credentials. The desktop launcher generates a random API token for
  its notification poller unless you set one. The setup API requires a separate
  one-time `ORIN_SETUP_TOKEN` supplied by the launcher or your shell.

If a secret leaks, rotate it: create a new Telegram bot token in BotFather, rotate
the OpenRouter key, and rebuild or reconnect Google. Revoking the Google grant
invalidates all Orin Google scopes for that account.

## Logs, diagnostics, and support

Logs stay in `~/.orion/logs`, rotate at 5 MB (three backups), and are redacted.
`python -m orchestration.diagnostics` prints a manual, redacted JSON report with
version, platform, paths, database schema versions, configuration presence
booleans, and the last 40 redacted log lines. It does not include tokens, message
bodies, or HTTP headers, and it writes nothing unless you redirect it.

When sharing a report, review it first: local paths, account labels, and your OS
username may still be present. Orin never uploads a report automatically.

## Your controls

- **Memory:** inspect, correct, export (`GET /memories/export`), and delete
  owner-scoped records through the local API or workbench.
- **Connections:** disconnect Google credentials in the workbench or with
  `python -m orchestration.integrations.google_oauth <source> --disconnect`.
  Add `--revoke-google` to revoke the grant at Google. Local capability grants
  can be revoked through the policy API or the workbench.
- **Capabilities:** write scopes, terminal, file, browser, and MCP access are off
  by default and require explicit grants and approvals.
- **Backups:** export a copy of databases, skills, artifacts, and non-secret
  settings. Archives exclude secrets and logs, so keep them somewhere you trust.
- **Deletion:** deleting `~/.orion` removes local runtime data. Also remove the
  keyring entries and revoke Telegram/Google grants; see
  [Troubleshooting](TROUBLESHOOTING.md#uninstall-and-delete-local-data).

## Limits of this note

This is a plain-language description of the preview's data flows, not a legal
privacy policy or a security certification. Hosted accounts, multi-tenancy,
remote web access, mobile apps, and Hub/Node sync are not part of Stage 1. If
those arrive, this document must be updated with the new data flows before they
ship.
