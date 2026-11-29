# Orin development checklist

Orin has completed Phases 0 through 3, implemented the Phase 4 controlled-autonomy core, and delivered the Phase 5B desktop core and management views. Telegram, CLI, and a local API share a SQLite-backed runtime. GitHub notifications, Gmail headers, Drive metadata, and Calendar events have live-tested read-only adapters. Phase 4 adds incremental metadata sync, cited search, policy and approvals, bounded tools, schedules, delegation, and narrow Google writes with credential-free end-to-end tests. Optional provider adapters have not been verified with live accounts; Google read and narrow write scopes were live-verified, with writes checked on 2026-11-29. GitHub and Gmail requests outside the implemented read workflows are not executed; a capability planner can select a connected read workflow, ask one clarification question, or refuse. Checked items describe implemented behavior; unchecked items identify work that still needs evidence or implementation.

The phase numbering follows the [README roadmap](README.md#roadmap) and [project architecture](AGENTS.md#7-target-architecture-north-star). Keep one Python runtime across channels and deployment profiles. The first portfolio milestone is a read-only GitHub workflow with durable execution and measurable model routing, delivered across Phases 1 and 2.

The active release milestone is **Stage 1 — Technical preview**, planned under [Release stages](#release-stages). Phase checklists describe capability; the release stages describe how that capability reaches users. Stage 1 deliberately keeps the single-owner, self-hosted model and defers hosted accounts, billing, and multi-tenancy.

## Phase 0 — Stabilize the prototype

- [x] Wire a Telegram text handler to a LangGraph workflow.
- [x] Define structured classifier and verifier outputs and route Gmail and GitHub requests to mock executors.
- [x] Use `verification_result` consistently and define an explicit verification outcome that the graph can route on.
- [x] Let the runtime count retries. Wire a bounded retry path for retryable failures, with a terminal outcome when the cap is reached.
- [x] Give the `other` route an explicit response for unsupported requests.
- [x] Use async model calls and handle provider errors, malformed structured output, and empty replies with deterministic user-facing messages.
- [x] Validate required configuration at startup, authorize Telegram user IDs before invoking a model, and redact sensitive inputs from logs.
- [x] Centralize model configuration, support an environment override, and allow an optional fallback for transient provider failures.
- [x] Add credential-free tests for routing, verification, retry limits, authorization, and reply fallback.
- [x] Update README and AGENTS file paths to match `orchestration/`. Resolve package naming deliberately and document the supported Python and uv setup.

**Done when** the prototype passes its credential-free tests and every supported input path returns a meaningful reply, including simulated provider failures.

## Phase 1 — Build the runtime foundation

- [x] Define reusable task, step, session, capability, and event contracts. Route Telegram and a minimal local CLI through the same runtime.
- [x] Add versioned SQLite migrations for sessions, messages, tasks, steps, checkpoints, and execution records.
- [x] Persist LangGraph checkpoints with stable task and session IDs. Define task transitions, cancellation, recovery, and duplicate-update handling.
- [x] Define a capability registry with typed inputs and outputs, permission scopes, timeouts, and consistent error handling. Record tool outcomes in the execution history.
- [x] Build the first real workflow. Fetch unread GitHub notifications with GET requests and a classic token with the `notifications` scope, group by repository, and highlight items needing attention with source links. GitHub does not support fine-grained tokens for this endpoint.
- [x] Store integration credentials through environment variables or the OS credential store. Keep secrets out of execution history and model context.
- [x] Introduce a provider adapter contract that normalizes structured responses, capability information, usage, and errors. Migrate the prototype provider configuration into it and support a second backend.
- [x] Add a localhost FastAPI gateway with authenticated session and task operations, status retrieval, and a streaming event endpoint that supports reconnecting.
- [x] Test persistence and recovery by interrupting a run after its GitHub fetch has been checkpointed. Verify that resuming reuses the saved result and preserves task ownership.

**Done when** an authorized user can run the GitHub workflow through Telegram, inspect its saved status, and resume it after a process restart.

## Phase 2 — Engineer context and model budgets

- [x] Define active, working, persistent, procedural, and archived context sources. Select material by task relevance and preserve the active objective and critical execution state.
- [x] Count tokens with provider tokenizers where available, estimate conservatively elsewhere, and reserve capacity for model output.
- [x] Persist raw tool outputs locally and pass bounded summaries or selected excerpts into model context. Expose only capabilities relevant to the current step.
- [x] Record per-model capabilities, health, observed usage, quotas where available, and cooldowns. Handle unknown quota explicitly.
- [x] Route work by task complexity and capability requirements. Apply per-task call and token limits, bounded retries, and checkpoint-aware fallback on transient failure.
- [x] Define what the user sees when the runtime switches models, reduces work, or pauses because it has exhausted the budget.
- [x] Exercise cloud and local inference through the same adapter contract. Add providers incrementally against the supported capability matrix.
- [x] Build a versioned evaluation set for the GitHub workflow using sanitized fixtures. Include empty inboxes, duplicate notifications, malformed outputs, and rate limits.
- [x] Compare single-model and budget-aware runs on identical inputs. Report task success, token use, latency, and fallback recovery. Record models, settings, and limitations.
- [x] Document the portfolio milestone with a reproducible benchmark and a short demo showing real execution, restart recovery, and model fallback.

**Done when** a repeatable evaluation shows how routing affects quality and resource use, and injected provider failures produce a bounded fallback or a resumable pause.

## Phase 3 — Add memory and learning

- [x] Define records and retention rules for episodic, semantic, procedural, preference, and working memory. Store provenance and isolate records by authorized user.
- [x] Keep SQLite authoritative. Add FTS5 search and a rebuildable local character-gram vector cache for combined retrieval. Evaluate relevance on representative synthetic queries. Neural semantic embeddings remain future work.
- [x] Support inspection, correction, export, and deletion of memory, including removal from indexes.
- [x] Create a skill registry for built-in, custom, and learned GitHub priority skills. Version `SKILL.md` procedures and capture metadata, required permissions, and evaluation results.
- [x] Generate priority skill proposals from successful GitHub runs. Validate proposals with fixtures, require explicit owner activation, and retain rollback to a previous version.
- [x] Track which skill version each read workflow used. Prevent a learned skill from expanding permissions or modifying executable code or policy.
- [x] Compare recurring GitHub and briefing tasks before and after adopting a skill. Track task success, model calls, and user corrections.
- [x] Use one read-only evidence contract for GitHub, Gmail headers, Drive metadata, and Calendar events. Combine configured sources in a briefing, preserve partial-failure status, and record artifacts and episodes through the shared runtime.
- [x] Let a correction to a completed briefing propose a validated source-order skill; require explicit activation and support rollback.

**Done when** a retrieved memory or versioned skill improves a recurring workflow in evaluation, and the user can inspect and reverse the change.

## Phase 4 — Add controlled autonomy

- [x] Implement Google desktop OAuth with PKCE, independent least-privilege grants for Gmail, Drive, and Calendar, refresh-token storage in the OS credential store, revocation, and live account checks.
- [x] Add paginated and incremental read sync: Gmail history IDs, Drive change tokens, Calendar sync tokens, and full-resync recovery on expired cursors. Keep each source's data and provenance owner-scoped. Provider-shaped tests cover cursor behavior; live incremental changes remain unverified.
- [x] Build owner-scoped cross-source search with citations, account labels, freshness, and metadata/content separation. Evaluate retrieval across at least two providers and local files. Google Gmail/Drive identities are provider-checked during sync; Calendar and optional source labels remain unverified.
- [x] Enforce policy at the new Phase 4 capability boundary. Scope filesystem access to approved roots and account credentials to specific read or write operations. Existing Phase 0 mock actions are outside this new boundary and remain prototype-only.
- [x] Persist approvals tied to the user, action parameters, and expiration. Enforce them for destructive actions and test denial, expiry, and replay.
- [x] Introduce scoped filesystem tools, Docker-isolated terminal execution, and temporary-profile browser sessions. Bound runtime, resource use, and output. Browser sessions are profile-isolated, not network-sandboxed.
- [x] Add stdio MCP server registration and trust controls. Treat web pages, files, integration responses, and MCP outputs as untrusted data. Trusted MCP executables still have host-user privileges.
- [x] Extend metadata-only read workflows for meeting preparation and follow-up queues; add fixture-tested Notion, Todoist, Slack, and Microsoft Graph read adapters according to `INTEGRATIONS.md`.
- [ ] Verify Notion, Todoist, Slack, and Microsoft Graph scopes and behavior with live owner accounts before describing them as live-supported integrations.
- [x] Add narrow Gmail send, Calendar event create, and Drive folder create actions after exact approval and idempotency. Ambiguous outcomes stop retries; Calendar/Drive can be reconciled by reads, Gmail requires manual review. Provider-shaped tests pass and all three write scopes were live-connected.
- [x] Verify Google write scopes and one explicitly approved live action for each write capability. Done 2026-11-29: Gmail send, Calendar event create, and Drive folder create each completed and were verified with read requests.
- [x] Let Telegram prepare Gmail send, Calendar create, and Drive folder actions from deterministic phrases, preserving owner grants, exact approval, and the separate run step. Tested live with the authorized Telegram owner.
- [x] Add durable scheduled jobs with time-zone handling, cancellation, missed-run behavior, and duplicate-run prevention.
- [x] Add selective delegation within the shared runtime. Bound delegated read capabilities and inference budgets, and track child task progress and cancellation.
- [x] Test approval bypass attempts, workspace escape attempts, untrusted tool content, and retries after an ambiguous external write.
- [x] Add a shared capability-help response (Telegram `/help` and “what can you do?”) that lists only connected read sources, and replace the stale Phase 0 fallback text with an explicit unsupported response.
- [x] Add a capability-aware planner that maps free-form requests to implemented read workflows, asks one clarification question when needed, and refuses unsupported actions explicitly. It selects only from connected workflows and runs under the task inference budget.
- [x] Add Telegram controls for task cancellation, exact approval review and two-step decision, denial, schedule listing, and schedule cancellation.
- [x] Add planner-driven read-only filesystem and browser tools with explicit path/URL arguments, approved-root/grant checks, private artifacts, and bounded untrusted output.
- [x] Add planner proposals for trusted, granted MCP tools with no required arguments, mandatory explicit confirmation via Telegram/control center/API, and Telegram action review/execution/reconciliation commands.
- [ ] Add schema-aware arguments for MCP tools that require arguments, preserving the same explicit confirmation boundary.

**Core done when** scheduled and delegated workflows obey permissions and budgets, and execution history records each action and approval. This is covered by credential-free tests and a fictional Aurora launch API scenario. Live optional-account verification remains open above.

## Phase 5 — Build the control center

### 5A — Local web release

- [x] Create a TypeScript Next.js static-export app in `web/`, with UI components, typed API access, and static assets separated cleanly. Keep FastAPI as the only runtime server.
- [x] Serve the built UI and existing API from one loopback origin. Start both with one local command; fail clearly when the UI has not been built.
- [x] Add one-time browser pairing, an HttpOnly local session, session expiry/logout, same-origin and CSRF checks for cookie-authenticated writes. Preserve bearer-token API clients and owner isolation; never embed an API token in browser assets.
- [x] Show task counts, recent activity, failures, task detail, usage, model health, and source configuration. Label local configuration separately from provider-verified connectivity.
- [x] Allow task submission, run/resume, and cancellation through the shared runtime. Show event updates with reconnect and a disconnected state.
- [x] Add review screens for exact action approvals and scheduled jobs, including their status and cancellation controls. Keep dangerous operations behind existing approvals.
- [x] Make the UI responsive and keyboard usable. Test pairing, authorization, refresh, tasks, approvals, and schedules end to end in a real browser against a local server.
- [x] Refine the local UI as a task-first workbench with a documented color, type, spacing, state, and motion system. Verify core text contrast and reduced-motion behavior, and check desktop and narrow browser layouts against real task data.
- [x] Add system-aware light/dark mode, a persistent browser preference, and an Orin favicon. Check both themes and the favicon through the local service.

**5A done when** an authorized owner can start one local service, pair a browser at `127.0.0.1`, inspect live state, submit and recover a task, and review approvals without a Node server or cloud-hosted UI.

### 5B — Packaged desktop release

- [x] Package the same static UI with Tauri and bundle/manage the Python runtime as a sidecar. Show startup, shutdown, restart, and failure status; retain the browser URL as an alternative interface. Linux Debian bundle and sidecar loopback startup were smoke tested.
- [x] Add deeper session, memory, skill version, model, usage, and connection management views. Show token expiry and last successful provider check only when verified data exists. Token expiry remains hidden because no verified expiry is stored.
- [x] Make the Telegram channel conversational first: natural-language status/approval/schedule/MCP/action intents, numbered selections instead of copied IDs, friendlier task and error summaries, and local-time details. Keep exact slash commands as an optional power path.
- [x] Add generic OS notifications for task completion, pauses, pending approvals, and runtime failure without creating a second agent runtime. The lifecycle launcher is the explicit control; an optional tray remains a follow-up.
- [ ] Verify native notification display on installed Linux, macOS, and Windows builds; decide whether a tray adds enough value to include.
- [ ] Keep channel adapters thin. Add Discord and Slack through the shared runtime with account linking and channel-specific authorization when those connections are verified.

**Phase 5 done when** the packaged app starts the local runtime and the same authorized controls work in both desktop and browser views.

## Phase 6 — Harden and package releases

Stage 1 pulls forward the CI, backup/restore, installer, and license items below; see [Release stages](#release-stages).

- [ ] Add CI for linting, type checks, unit and integration tests, and packaged smoke tests using locked dependencies and credential-free fixtures.
- [ ] Test interrupted migrations, concurrent submissions, duplicate messages, provider outages, and recovery after a crash.
- [ ] Maintain reproducible benchmarks for task success, latency, token consumption, and recovery. Document the test environment and flag regressions.
- [ ] Test secrets redaction, authorization boundaries, tool isolation, prompt injection handling, and audit event integrity.
- [ ] Implement user-controlled exports and backups for SQLite, skills, and artifacts. Test restoration to a clean profile and document schema compatibility.
- [ ] Provide optional local database encryption with a documented key and recovery strategy.
- [ ] Declare the release license, build the installer, and verify fresh installation, upgrades, and rollback on supported platforms.

**Done when** the release installs on a clean machine, survives the documented failure scenarios, and can restore a tested backup.

## Phase 7 — Deliver distributed Hub and Node execution

Stage 2 depends on this phase plus hosted accounts, a shared bot, and Google verification in [Release stages](#release-stages).

- [ ] Define Hub and Node deployment profiles for the shared runtime. Deploy the first self-hosted Hub for channel ingress, scheduling, coordination, and task persistence.
- [ ] Implement Node enrollment, identity, credential rotation, and revocation. Have Nodes initiate authenticated outbound HTTPS or WebSocket connections.
- [ ] Advertise per-device capabilities, scopes, and availability. Route operations only to eligible Nodes.
- [ ] Queue work when a required Node is offline. Use leases and acknowledgments to recover interrupted work and guard against duplicate side effects on reconnect.
- [ ] Define where checkpoints, memory, and artifacts live. Make synchronization selective, user-controlled, and encrypted in transit. Test conflict handling and revocation.
- [ ] Expose Node and queued-task status through the gateway and control center. Test multiple Nodes, reconnects, Hub restarts, and an unavailable required capability.

**Done when** a task submitted remotely waits while its required Node is offline, resumes when an authorized eligible Node reconnects, and produces an inspectable execution history.

---

## Release stages

The phases above track capability. These stages track how Orin reaches users. **Stage 1 is the active release plan**; Stages 2 and 3 remain outlines until Stage 1 exits.

### Stage 1 readiness audit — 2026-11-29

What already supports a preview:

- One runtime is shared by Telegram, CLI, API, web, and the desktop sidecar; tasks, checkpoints, approvals, actions, memory, skills, and schedules use the same stores.
- Google reads and narrow writes are live-verified; approvals, idempotency, ambiguity handling, and audit records exist.
- The Tauri launcher starts a frozen sidecar, opens the paired workbench, restarts it, and stops it on parent loss.
- Configuration discovery works outside the repository, Google tokens use the OS keyring, and pairing is loopback-only with CSRF protection.
- 190 credential-free tests pass, evaluation suites are reproducible, and isolated-database package smoke tests have been run.

What blocked a credible first-user release at the start of Stage 1. The checklists below now close most of these gaps; remaining unchecked items are the current blockers.

| Area | Current state | Stage 1 gap |
|---|---|---|
| Onboarding | Developer setup: edit `.env`, build the UI, run shell commands | First-run wizard; no shell required |
| Telegram | Bot token from env; static `TELEGRAM_ALLOWED_USER_IDS`; separate `main.py` poller | Launcher-managed bot, token validation, owner capture, start/stop/status |
| Google | Desktop OAuth in External Testing; CLI-only connect; 7-day refresh tokens; shared preview client bundled at build time | In-app connect/reconnect and expiry warning; test-user provisioning and rotation runbook |
| Models | `ORIN_MODEL` / `ORIN_FALLBACK_MODEL` from env; no validation UI | Validated BYO OpenRouter key or Ollama detection; keyring storage |
| Desktop | Tauri launcher; frozen sidecar; Linux `.deb` only; no signing, updater, or wizard; starts only the control center | One supervised service (web + optional bot); macOS/Windows packages; versioning; install smoke tests |
| Web | Static export served on loopback; pairing code printed to a terminal; in-memory browser sessions | Launcher surfaces URL/code; restart semantics documented; no remote web in Stage 1 |
| Secrets | Google refresh tokens in keyring; Telegram/model tokens in `.env` or process env | Keyring for app secrets; non-secret settings file; env overrides preserved |
| Logging | No file logging configuration; sidecar output is not user-visible | Rotated, redacted logs and a diagnostics bundle |
| Backup | Memory export only; no database/skills/artifacts backup or restore | Versioned backup/restore tested on a clean profile |
| Release engineering | No CI, license, changelog, checksums, or release checklist | CI matrix, license, versioned artifacts, checksums |
| Tenancy | Single owner, static allowlist, in-memory pairing | Intentionally unchanged; document it clearly |
| Availability | Runs only while the local process is alive | Document the always-on requirement; no hosted fallback in Stage 1 |

**Invariants to preserve during Stage 1**

- One Python runtime for every channel and profile; do not fork the agent for desktop, web, or Telegram.
- Stay single-owner and loopback-only; do not expose the API beyond `127.0.0.1` without a deliberate Stage 2 design.
- Keep approvals, idempotency, grants, and Google write scopes explicit; never make a write one-click.
- Keep environment variables as the highest-precedence override so tests, CI, and advanced self-hosting remain deterministic.
- Preserve existing databases, checkpoints, skills, artifacts, and grants across upgrades.
- Do not add default telemetry, remote execution, or a hosted dependency that breaks local-first operation.
- Treat Telegram, web pages, files, integration responses, and MCP output as untrusted data.

### Stage 1 — Technical preview (self-hosted desktop)

**Audience:** 20–50 technical testers, one owner per installation.

**Promise:** install Orin, connect Telegram, Google, and a model through a guided UI, run a read task, and complete an approved write without editing source or using a terminal after installation.

**Platforms:** Linux package first; macOS and Windows packages by the end of the stage. Unsigned or ad-hoc-signed builds are acceptable with documented OS warnings.

**Explicitly not in Stage 1:** hosted accounts, a shared `@OrinBot`, multi-tenancy, billing or model credits, Google production verification, Discord/Slack, auto-update, remote web access, mobile apps, and Hub/Node execution. Telegram remains reachable only while the local service is running; tell testers to use an always-on machine if they expect continuous availability.

#### A. Setup, settings, and secrets

- [x] Define `~/.orion/config/settings.toml` for non-secret settings (owner, model IDs, Ollama URL, Telegram bot username, Google client path, UI preferences).
- [x] Store application secrets in the OS keyring (Telegram bot token, OpenRouter key, optional Google client secret), with environment variables remaining the highest-precedence override for CI and advanced users.
- [x] Keep `.env` compatibility, with environment variables remaining the highest-precedence override.
- [ ] Migrate existing `.env` values into keyring/settings on first run and back up config/databases before migration.
- [ ] Migrate legacy Telegram-ID-scoped tasks, actions, grants, and tokens to the configured local owner, or provide an export path.
- [x] Add one shared setup validation backend used by the Tauri wizard and the loopback setup API, with skip/complete behavior for every integration.
- [ ] Add a headless `python -m orchestration.setup` CLI that reuses the same validation backend.
- [x] Validate owner ID, database writability, keyring availability, model configuration, Telegram token (`getMe`), and the Google client JSON. Show actionable errors instead of stack traces.
- [x] Allow every integration to be skipped; the app must remain usable for local tasks and the workbench without Telegram, Google, or a cloud model.
- [x] Detect first run vs. upgrade; preserve an existing database, skills, artifacts, and grants.

#### B. Telegram lifecycle

- [x] Add a guided BotFather step: explain where to create the bot, accept the token, validate it, and display the bot username.
- [x] Capture the owner automatically: ask the tester to send `/start` to the bot, poll `getUpdates` for a bounded window, store the sender ID, and offer manual entry as a fallback. Stop polling before the bot starts.
- [x] Run the Telegram poller inside the supervised local service with start, stop, restart, and status in the launcher; bot failure must not take down the web UI.
- [x] Handle invalid or revoked tokens, polling conflicts (`getUpdates` 409), network loss, and graceful shutdown.
- [x] Add token rotation/reconnect and keep the bot visibly stopped when Telegram is unconfigured.
- [x] Enforce one owner per install with clear “not authorized” replies; document that other Telegram users cannot use this bot instance.
- [ ] Add a launcher action to open the bot chat and surface recent bot errors from the logs.

#### C. Google preview access

- [x] Use one shared Orin OAuth preview client with a managed test-user allowlist; keep `ORIN_GOOGLE_CLIENT_FILE` as the source/self-hosted override and document the 100-test-user limit.
- [x] Bundle the shared client into packaged sidecars from an untracked path at build time, and add a frozen-build fallback test; never commit the client JSON.
- [x] Maintain the Google test-user provisioning/deprovisioning checklist, and rotate the client secret if it leaks.
- [x] Provide in-app connect for Gmail, Drive, and Calendar reads, plus optional `gmail.send`, `calendar.events`, and `drive.file` writes with explicit per-capability consent.
- [x] Store refresh tokens in the keyring and show the connected account.
- [ ] Record connection time and show a seven-day reconnect warning for External Testing.
- [x] Add one-click reconnect per source.
- [ ] Add a Telegram notice when a credential is stale or revoked.
- [x] Keep write grants off by default; require an explicit grant and the existing exact-approval flow. Show scope and grant status in Connections.
- [x] Validate the client JSON and granted scopes; handle `invalid_client`, `access_denied`, expired refresh tokens, and missing APIs with actionable messages.
- [x] Document that Google may show an unverified-app warning during testing.

#### D. Model provider setup

- [x] Validate an OpenRouter key with a lightweight non-billed request; store it in the keyring and configure an optional fallback model.
- [x] Detect local Ollama (`/api/tags`), verify the selected model exists, and allow a custom base URL.
- [x] Set conservative preview defaults for context, output reserve, task calls, and task tokens; surface quota and rate-limit errors with retry guidance.
- [ ] Offer “test with a tiny task” in the wizard without exposing private data.
- [x] No Orin-provided credits, model proxy, or billing in Stage 1; testers use their own quota or local inference.

#### E. Packaging and release engineering

- [x] Supervise one local service from the launcher: web/API, database, schedulers, and optional Telegram polling. Add a health/status endpoint and clean shutdown.
- [x] Build the Linux `.deb` from CI and smoke-test it.
- [ ] Verify AppImage, macOS `.dmg`, and Windows `.msi`/NSIS bundles; document Gatekeeper and SmartScreen steps.
- [ ] Drive all artifact versions from one source; add a changelog and SHA256 checksums per release.
- [x] Smoke-test first run, wizard, read task, approved write, and restart on Linux.
- [ ] Test upgrade, uninstall, and clean-VM installs on each supported OS.
- [x] Add a data-preserving manual update path; defer auto-update to Stage 2.
- [x] Show the app and runtime version in the launcher and workbench (version `0.1.0`).
- [x] Add a preview label and a single support/download page or GitHub Releases page. The deployable `site/` landing page now covers downloads, support, privacy, terms, security, Google API data, data deletion, and reviewer guidance.

#### F. Logging, diagnostics, backup, and support

- [x] Configure structured file logging in `~/.orion/logs` with rotation and secret redaction; capture sidecar stdout/stderr.
- [x] Add a diagnostics bundle via CLI with version, OS, schema, config presence, and redacted log lines.
- [ ] Add a one-click diagnostics button to the launcher.
- [x] Add a health check that distinguishes configured, running, and provider-verified states for database, web, Telegram, Google, and model configuration.
- [x] Implement backup and restore for task/checkpoint/policy/action/schedule/sync/MCP databases, skills, artifacts, and non-secret settings; test restore to a clean profile.
- [x] Document uninstall and complete local data deletion.
- [x] Surface launcher and sidecar failures with a copyable diagnostic instead of silent exits.

#### G. Safety, privacy, and data controls

- [x] Write a Stage 1 threat model: loopback-only API, no remote access, OS keyring, single owner, Google testing mode, and trusted local MCP executables.
- [x] Keep write capabilities, terminal execution, and MCP disabled by default; require explicit grants and approvals.
- [x] Extend secret-redaction and prompt-injection tests to packaged logs and diagnostics.
- [ ] Provide per-owner data export and deletion beyond the existing memory export.
- [x] Add a plain-language privacy note describing what leaves the machine (Telegram, Google, model providers) and what stays local.

#### H. Documentation and legal

- [ ] Choose and add a license before distributing binaries (for example Apache-2.0 for adoption or AGPL-3.0 for a copyleft preview); update `pyproject.toml` and the README.
- [x] Write a tester quickstart covering install, wizard, Telegram bot creation, Google test-user provisioning, model setup, first task, reconnect, update, backup, and uninstall.
- [x] Document known limitations: single owner, seven-day Google tokens, local-only availability, unsigned builds, no Discord/Slack, no hosted sync, no auto-update.
- [x] Write troubleshooting for keyring availability, port conflicts, Telegram polling conflicts, OAuth errors, and frozen-sidecar logs.
- [x] Publish a security-reporting contact and a short support/triage policy (`SECURITY.md`).
- [x] Build a deployable public landing site (`site/`) with OS-aware downloads, privacy policy, terms, security, support, Google API scope disclosure, data-deletion instructions, and a reviewer guide.
- [x] Deploy the landing site to Vercel (`https://orin-web-zeta.vercel.app/`), configure the Google Auth Platform branding, verify the URL-prefix property in Search Console, and publish the OAuth app to Production (2026-11-29).
- [ ] Complete Google OAuth branding/data-access verification. The first branding attempt reported that the home-page URL was not yet registered; Search Console ownership is now verified, so retry after Google's 24-hour propagation window. Restricted Gmail/Drive scopes may require a security assessment. The app is published but currently shows a 100-user lifetime cap for unapproved sensitive/restricted scopes.
- [ ] Record a sanitized public/unlisted demo video for Google verification; do not publish the private account recordings under `/home/prajwal/orin-demo/`.

#### I. Validation

- [ ] Recruit 20–50 testers and maintain the Google test-user list.
- [ ] Run five moderated onboarding sessions and record install success, time to first task, OAuth completion, and the top friction points.
- [ ] Fix the five highest-impact friction points before expanding the cohort.
- [ ] Use opt-in feedback and diagnostics rather than default telemetry.
- [ ] Set exit thresholds: at least 80% install success, median time to first successful task under 15 minutes, at least 95% crash-free launches, and no unresolved critical security or data-loss issues.
- [ ] Run a weekly patch cadence and keep a public changelog during the preview.

#### Stage 1 sequencing

0. OAuth strategy is decided: one shared preview client with a test-user allowlist and an `ORIN_GOOGLE_CLIENT_FILE` override. Still decide the project license and whether preview builds are unsigned or ad-hoc-signed.
1. Settings/keyring, migration, and shared setup validation.
2. Supervised service and launcher wizard.
3. Telegram onboarding and lifecycle.
4. Google preview client, in-app connect, and reconnect.
5. Packaging, CI, versioning, and installed smoke tests.
6. Logging, diagnostics, backup, and documentation.
7. Tester cohort and usability passes.

**Stage 1 done when** a new tester on a clean supported OS can install Orin, connect Telegram, Google (read and optional write), and a model, run a read task, complete an approved write, restart the app, and update it without editing source or using a terminal; upgrades preserve data; logs, diagnostics, backup, uninstall, and data deletion are documented and tested; and the preview meets its install, time-to-first-task, crash-free, and security thresholds with 20–50 testers.

### Stage 2 — Managed beta (outline)

- [ ] Add hosted accounts, sessions, and per-user isolation.
- [ ] Run one shared Orin Telegram bot with `/start <code>` account linking, quotas, and abuse controls.
- [ ] Add a hosted web dashboard over TLS; keep the desktop and local web profiles available.
- [ ] Add an encrypted token vault for provider credentials and revocation.
- [ ] Publish and verify the Google OAuth app, including any restricted-scope assessment.
- [ ] Add Hub/Node enrollment, outbound WebSocket, queued work, and capability routing.
- [ ] Add model credits or a managed inference proxy with usage limits and billing.

### Stage 3 — Public release (outline)

- [ ] Self-serve signup, billing, plan limits, and support.
- [ ] Signed and notarized installers with auto-update on macOS, Windows, and Linux.
- [ ] Discord and Slack channel adapters with workspace authorization.
- [ ] Full observability, status page, incident response, backups, and disaster recovery.
- [ ] Compliance, privacy policy, terms, data-processing agreements, and security review.
- [ ] Optional self-hosted Hub for privacy-sensitive users.
