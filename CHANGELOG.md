# Changelog

All notable changes to Orin are recorded here. The project uses version
`0.1.0` for the Stage 1 self-hosted technical preview.

## [0.1.0] — 2026-11-29

Technical preview. One owner per installation, loopback-only service, no hosted
account, no remote access, and no auto-update.

### Added

- **Durable agent runtime.** Tasks, sessions, messages, events, and capability
  executions live in SQLite. LangGraph checkpoints sit in a companion database.
  Tasks move from pending to running and then completed or paused; pending or
  paused tasks can be cancelled. A paused task can be resumed by ID after a
  provider or process failure, reusing checkpointed work. Telegram, CLI, HTTP API, the browser workbench, and the
  desktop shell call the same `Runtime`.
- **Budget-aware context and model routing.** Bounded context selection, private
  artifacts for tool output, per-task model-call and token budgets, recorded
  model usage and health, fallback routing, and deterministic degradation when
  inference is unavailable. OpenRouter and local Ollama backends are supported.
- **Owner-scoped memory and learning.** SQLite memory with FTS5 and a
  rebuildable character-gram vector cache, expiring working and episodic
  records, memory inspection/correction/export/deletion, and declarative
  versioned skills with usage attribution, validation, activation, and rollback.
  These are narrow procedures, not self-modifying code.
- **Read integrations.** GitHub notifications with deterministic grouping and
  prioritization; Gmail inbox headers, Drive file metadata, and Calendar events
  through desktop OAuth with per-source owner grants; daily briefings across
  connected sources; incremental metadata sync, cited search, meeting
  preparation, and follow-up queues. Optional Notion, Todoist, Slack, and
  Microsoft Graph adapters have provider-shaped tests but are not live-verified.
- **Narrow Google writes.** Gmail send, Calendar event create, and Drive folder
  create behind separate write scopes, an owner grant, an exact single-use
  approval, an idempotency key, and reconciliation for ambiguous provider
  outcomes. Write scopes were live-verified for the local and Telegram owners on
  2026-11-29. Writes remain off by default.
- **Autonomy controls.** Capability grants and approved filesystem roots,
  audited local file/browser tools, terminal execution in a bounded Docker
  container, trusted stdio MCP with explicit proposal confirmation, durable
  one-time and daily schedules, and budget-bounded child tasks.
- **First-run setup.** A loopback `/setup` wizard validates an OpenRouter key or
  an Ollama endpoint, validates a BotFather token and captures the Telegram
  owner with `/start`, connects Gmail/Drive/Calendar (and optional write
  scopes), and stores non-secret settings in
  `~/.orion/config/settings.toml` (mode `0600`) and secrets in the OS keyring
  under `orin.runtime`. Environment variables always take precedence.
- **Local service.** `python -m orchestration.interfaces.service` serves the API,
  setup page, exported web UI, health endpoint, and optional Telegram polling
  from one loopback process. The legacy
  `python -m orchestration.interfaces.control_center` entry remains available.
- **Telegram.** Conversational status, task review, approvals, prepared writes,
  schedules, MCP confirmations, and read requests, with numbered choices and
  friendly summaries. The precise slash commands remain available. The bot runs
  only while the local service process is alive and accepts one configured
  owner.
- **Public preview site.** A separate, build-free static `site/` directory with
  an OS-aware Linux/macOS/Windows download homepage, privacy policy, terms,
  security and support pages, Google API scope and Limited Use disclosure,
  data-deletion instructions, and a Google OAuth reviewer guide. It is deployed
  at `https://orin-web-zeta.vercel.app/`, and the OpenAI-compatible GitHub
  Release `v0.1.0` carries Linux, macOS arm64, and Windows x64 builds with
  SHA256 checksums. Deployment and the Google Cloud verification checklist are
  documented in `site/README.md`.
- **OAuth production publication.** The Google OAuth app `Orin` is configured
  with the public homepage, privacy, terms, logo, and authorized domain and has
  been moved from Testing to Production. Search Console ownership is verified.
  Google branding/data-access verification remains pending; until approval,
  unapproved sensitive or restricted scopes carry a 100-user lifetime cap and
  may show an unverified-app warning.
- **Web workbench.** A static Next.js export served by the same FastAPI process:
  terminal one-time pairing, HttpOnly session cookies, CSRF checks, task-first
  layout, task and usage views, memory and skill management, connections,
  approvals, and schedules. Light/dark preference follows the OS by default.
- **Desktop shell.** A Tauri 2 launcher that starts a PyInstaller-frozen copy of
  the same Python service, exposes stop/restart and the local URL, opens the
  workbench with a one-time code, and emits generic task/approval
  notifications. A Linux `.deb` was built and launched in a virtual display.
- **Operations.** Rotating redacted logs in `~/.orion/logs/orin.log`, a
  redacted diagnostics report (`python -m orchestration.diagnostics`), and
  SQLite-safe backup/restore that includes databases, skills, artifacts, and
  non-secret settings while excluding secrets and logs
  (`python -m orchestration.backup export|restore`).
- **Documentation and CI.** Quickstart, troubleshooting, privacy notes, this
  changelog, and a CI workflow covering Python tests, the web build, the Linux
  Debian package, and preview macOS/Windows bundles.

### Changed

- Telegram handlers moved to `orchestration/interfaces/telegram/app.py` with a
  lifecycle supervisor beside uvicorn; `main.py` remains the CLI entry.
- Google OAuth gained non-blocking `start_connect`/`connect_status` flows for the
  setup wizard while keeping the existing CLI connect and disconnect behavior.
- The packaged desktop app resolves configuration without a repository working
  directory through `ORIN_ENV_FILE`, the current directory `.env`,
  `~/.orion/config/.env`, and the source checkout, in that order.
- Legacy browser time-zone aliases such as `Asia/Calcutta` are normalized to
  canonical IANA names, and the frozen sidecar bundles the `tzdata` database so
  schedules resolve correctly in packaged builds.
- Telegram replies are rendered as safe HTML: bold headings, compact links for
  Calendar and Gmail items instead of long bare URLs, escaped external text, and
  bounded message splitting.

### Known limitations

- Single owner, loopback-only. No hosted accounts, multi-tenancy, billing, or
  remote web access.
- Available only while the local process runs. There is no always-on Hub or Node
  execution yet; use an always-on machine for continuous Telegram access.
- Linux `.deb` is the only platform with a verified build and launch. macOS and
  Windows packages are preview/untested, unsigned, and built on a
  continue-on-error CI path.
- Google External Testing refresh tokens expire after seven days; reconnect
  each source when they do. Google may show an unverified-app warning. Preview
  builds may bundle a shared OAuth client, which is extractable; the Google
  test-user allowlist is the access boundary.
- No auto-update; updates are manual and must preserve `~/.orion` data.
- Optional Notion, Todoist, Slack, and Microsoft Graph adapters are
  fixture-tested only. Discord and Slack channel linking is not enabled.
- Planner-driven free-form tool use is limited to connected read workflows, one
  approved file read, one public-HTTPS browser fetch, and trusted no-argument
  MCP proposals. Terminal, file writes, and argument-taking MCP tools remain
  outside the planner.
- The local vector cache is character-gram based, not neural embeddings.
  Provider quota discovery and distributed execution are not implemented.
- Unsigned/ad-hoc builds can trigger OS security warnings.
