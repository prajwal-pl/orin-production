# Orin

**A local-first, self-adapting personal agent runtime.**

Orin is being built as one persistent agent that connects the services you
already use, remembers your context, learns reusable skills, and executes tasks
across local and cloud environments — through interfaces you already use, like
Telegram, instead of yet another chat window.

> The LLM is not the agent. The LLM is the reasoning engine inside a runtime that
> owns memory, state, tools, execution, learning, and budgets.

> **Status: Phase 5B desktop shell and management views implemented; channel adapters remain conditional.**
> Telegram, CLI, a local API, and a browser UI share a SQLite-backed runtime. GitHub and
> Google read adapters have been checked against live accounts. Google write
> scopes (Gmail send, Calendar event create, Drive folder create) were
> live-verified on 2026-11-29. Optional Notion, Todoist, Slack, and Microsoft
> adapters still need live verification. See [Current status](#current-status).

---

## Why this exists

Most agent projects are either a chat UI or a pile of integrations. Orin aims at
the harder, more useful middle:

- **Local-first ownership** — your memory, skills, credentials, and execution
  history live on infrastructure you control.
- **Free-tier realistic** — budget-aware context and model routing so limited
  quotas still complete real work.
- **Accessible from anywhere** — talk to the agent from Telegram/Discord/Slack
  while execution happens locally or in an always-on Hub.
- **Genuine continuity** — one identity and memory across every channel, not
  separate assistants per app.
- **Real learning** — successful workflows become versioned, reusable skills.
- **Transparency** — inspect what ran, which model was used, what it cost, and
  why it failed.

The design borrows the strongest ideas from two projects:

| Inspiration | What we borrow |
|---|---|
| [OpenClaw](https://github.com/openclaw/openclaw) | Tool runtime, browser/filesystem access, MCP, sessions, permissions |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | Persistent memory, experience-based learning, reusable skills |

---

## Current status

Phase 1 includes SQLite sessions, messages, tasks, events, execution records,
and LangGraph checkpoints. Telegram, a local CLI, and an authenticated localhost
API submit to the same runtime. A request containing both “GitHub” and
“notifications” fetches unread notifications, groups them by repository, and
prioritizes mentions, assignments, and review requests with source links. This
summary uses deterministic rules. Requests outside those patterns go through a
capability planner. It may select one connected read workflow, ask one
clarification question, or refuse; it cannot invent capabilities or expand
permissions. `/help` or “what can you do?” returns connected sources and the
implemented read requests without a model call. The Phase 0 mock graph remains
for its direct demo tests, not normal execution.

The planner is model-assisted and uses the task's inference budget. Its catalog
contains only workflows whose source is connected and authorized for the owner,
and its prompt treats the request and session excerpts as untrusted data. A
refused or ambiguous request completes with a user-facing explanation. Set
`ORIN_PLANNER=off` to use only deterministic routing and a refusal fallback;
provider failures pause the task for resume. General tool-using planning remains
future work.

With explicit grants, the planner can also run two read-only local tools:
reading one exactly named file under an approved root, and fetching one public
HTTPS URL with the isolated browser. The user must name the exact path or URL;
the planner never guesses, and the runtime re-checks that the value appears
verbatim in the current request. Missing arguments produce a clarification. Raw
output is stored in a private artifact and only a bounded, clearly untrusted
excerpt is returned.

Trusted MCP servers can also contribute planner proposals, but only for tools
that need no arguments. The planner never invents MCP arguments; it creates a
pending call that does nothing until the owner confirms it from Telegram, the
control center, or the API. Tools that require arguments stay behind the explicit
MCP API/control-center flow. Terminal, file writes, and argument-taking MCP
tools remain outside the planner.

Phase 2 adds bounded context selection, local artifacts for tool output, a
per-task inference budget, model health and usage records, and fallback routing.
The GitHub workflow uses a local deterministic summary for fewer than five
notifications. Larger inboxes request model highlights from a bounded excerpt
and append the deterministic source list. When inference is unavailable or the
budget is exhausted, the workflow returns the local summary. Planner and
read-summary calls use the same task budgets. Session messages are retrieved
selectively for relevant context.

Phase 3 adds owner-scoped memory in SQLite with FTS5 and a rebuildable local
character-gram vector cache. Episodic task summaries expire after 30 days;
working records expire after 7 days. Semantic, procedural, and preference
records remain until the owner deletes them. Memory can be inspected, corrected,
exported, and deleted through the authenticated API. Search combines keyword and
vector similarity; the vectors provide fuzzy lexical recall, not neural semantic
embeddings. Relevant memories join the bounded context for larger read workflows.

The GitHub workflow now records the exact version of its notification priority
skill. A successful run containing a security alert can propose a learned,
read-only priority procedure. It is checked against synthetic fixtures and stays
inactive until the owner activates it. Activating an earlier version rolls back
the behavior. Skills are declarative data stored in SQLite and exported as
private versioned `SKILL.md` files; Orin never executes their text. The owner can
also propose a custom priority order and record corrections to completed tasks.
The same registry also versions a cross-source briefing order. A correction to a
completed briefing such as “calendar first” can propose a validated ordering
change for explicit owner activation and rollback. These are narrow,
declarative learning loops, not general autonomous skill synthesis.
Saved source orders can name a subset; future sources appear after those entries.

Read-only Gmail headers, Drive file metadata, Calendar events, and GitHub
notifications now use a shared evidence contract and task path. “Daily briefing”
combines configured sources, marks missing sources, and continues when one
provider fails. Items rotate across sources so one busy inbox does not crowd
out the others. Direct requests such as “show my unread Gmail inbox”, “recent
Drive files”, and “upcoming Calendar events” use the corresponding adapter.
Plain email wording such as “check my last 5 emails” also routes to Gmail.
Recent inbox requests return up to 10 message headers. A request for unread
mail from a named sender checks the 50 newest unread inbox headers and says
when older unread mail remains unchecked. Gmail's `gmail.metadata` scope does
not permit the provider's sender search query, so Orin does not claim a complete
sender search unless all unread messages fit in that window.
Google adapters use real read endpoints and were verified with a live Google
account on 2026-11-25. See
[integration research and roadmap](INTEGRATIONS.md) for scope choices, useful
cross-service workflows, and next connector work.

Phase 4 adds durable incremental metadata sync for Gmail, Drive, and Calendar;
owner-scoped search with citations, account labels, fetch time, and an explicit
content gate; and read-only meeting preparation and follow-up queues. The
Notion, Todoist, Slack, and Microsoft Graph read adapters have credential-free
provider tests but have not been checked against live accounts. Account labels
for Calendar and these optional sources are caller configured and shown as
`unverified` unless configured. Search indexes metadata from connected reads;
local `.md` and `.txt` content is indexed only from an approved root and returned
only with the `search.content` grant.

The local API now supports owner-scoped capability grants, exact single-use
approvals, audited local tools, and a trusted stdio MCP registry. Filesystem
writes create new files only. Terminal commands run in a bounded, networkless,
read-only Docker container with an approved workspace mount; Docker must be
available locally. Browser reads use a temporary Chrome profile and accept
public HTTPS URLs with bounded output and time. The browser profile is isolated
from the user's normal profile, but this is not a network sandbox and redirects
or DNS changes can still matter. A trusted MCP executable runs with the local
user's host privileges, so register only executables you trust; returned text
is marked untrusted data.

Scheduled one-time and daily jobs run through the same runtime with IANA time
zones, missed-run rules, leases, cancellation, and stable idempotency keys.
Delegated child tasks keep the shared task path and are limited by declared read
capabilities and model-call/token budgets. Narrow Gmail send, Calendar event
create, and Drive folder create actions require an owner grant, a matching
single-use approval, and an idempotency key. Unknown provider outcomes stop
automatic retries; Calendar and Drive can be reconciled with read requests.
Gmail send with an unknown outcome requires manual inspection of Sent mail.
These write paths have provider-shaped tests and were live-verified on
2026-11-29 for the Gmail, Calendar, and Drive scopes.

Phase 5A adds a local browser control center built from a static Next.js export.
The existing FastAPI process serves both the UI and API at `127.0.0.1`; the
browser uses a one-time terminal pairing code, an HttpOnly session cookie, and
CSRF protection. It shows tasks, results, model usage and health, configured
sources, exact approval requests, and schedules. The configuration label means
local credential and owner grant are present, not that a provider was just
contacted. Phase 5B adds a Tauri package and deeper memory/skill management.
The control center now uses a task-first workbench, compact activity and
review views, and a documented visual system. See [web design notes](web/DESIGN.md)
for layout decisions, tokens, accessibility rules, and research references.
The pairing screen and workbench include a light/dark toggle. A first visit
follows the operating system; a choice is saved in this browser. The Orin
favicon is served by the same local FastAPI process as the UI.

The GitHub notifications endpoint currently requires a classic personal access
token with the `notifications` scope. GitHub does not support fine-grained tokens
for this endpoint. Orin makes GET requests only and limits this capability to
users named in `ORIN_GITHUB_ALLOWED_USERS`. The token itself has broader GitHub
permissions than this runtime uses. Keep it in the environment or ignored `.env`
file. [GitHub notifications API](https://docs.github.com/en/rest/activity/notifications)

### Setup

Install Python 3.14 and uv, then run `uv sync`. Set values in the ignored `.env`
file or your environment:

```dotenv
TELEGRAM_BOT_TOKEN=123456:ABC...
TELEGRAM_ALLOWED_USER_IDS=123456789
OPENROUTER_API_KEY=sk-or-...
GITHUB_TOKEN=your-classic-token-with-notifications-scope
ORIN_GITHUB_ALLOWED_USERS=123456789,local
ORIN_API_TOKEN=choose-a-long-random-token
ORIN_API_USER=local
# ORIN_MODEL=openrouter:nvidia/nemotron-3.5-lightning:free
# ORIN_FALLBACK_MODEL=ollama:qwen2.5:0.5b
# ORIN_PLANNER=auto
# ORIN_DATABASE_PATH=/path/to/orin.db
# ORIN_CONTEXT_TOKENS=4096
# ORIN_OUTPUT_RESERVE=512
# ORIN_TASK_MODEL_CALLS=3
# ORIN_TASK_MODEL_TOKENS=6000
ORIN_GMAIL_ALLOWED_USERS=local
ORIN_DRIVE_ALLOWED_USERS=local
ORIN_CALENDAR_ALLOWED_USERS=local
# Optional read adapters (each also needs ORIN_<SOURCE>_ALLOWED_USERS=local):
# ORIN_NOTION_TOKEN=...
# ORIN_TODOIST_TOKEN=...
# ORIN_SLACK_TOKEN=...
# ORIN_SLACK_CHANNEL_IDS=C0123456789
# ORIN_MICROSOFT_TOKEN=...
# ORIN_<SOURCE>_ACCOUNT_ID=your-account-label
# ORIN_GOOGLE_CLIENT_FILE=~/.orion/config/google_oauth_client.json
```

Orin reads configuration from `ORIN_ENV_FILE` when set, then `.env` in the
current directory, then `~/.orion/config/.env`, then the source checkout `.env`.
The process environment always wins. The packaged desktop app is started by the
desktop environment, not from the repository root, so put shared credentials in
`~/.orion/config/.env` (mode `0600`) when you launch it from the application
menu. Otherwise the launcher and workbench run without tokens and tasks pause
with a missing-credential error.

Set `ORIN_GITHUB_ALLOWED_USERS` to the Telegram ID or CLI/API owner that may use
the GitHub account. It defaults to `local` when unset. The API token grants access
only to `ORIN_API_USER`, which defaults to `local`. The CLI owner is `local` by
default and can be changed with `ORIN_CLI_USER`. The default database is
`~/.orion/database/orin.db`; checkpoints are in a companion SQLite file.
Packaged preview builds embed the shared Orin OAuth client at build time, so
testers do not need their own Google Cloud project. The maintainer must add each
tester to the External Testing test-user list, and the client JSON is never
committed to the repository. As with any installed OAuth client, the embedded
secret is extractable; the test-user list and Google's consent screen are the
access boundary, so keep that list narrow. Builds inject it from `ORIN_GOOGLE_CLIENT_FILE` or
`~/.orion/config/google_oauth_client.json`; a runtime value of
`ORIN_GOOGLE_CLIENT_FILE` still overrides the bundled client.

For source or self-hosted installs, create a desktop OAuth client in a Google
Cloud project with the Gmail, Drive, and Calendar APIs enabled. Configure an
External testing consent screen, add your account as a test user, and add only
the scopes listed in [INTEGRATIONS.md](INTEGRATIONS.md). Save the downloaded
client JSON outside the repository at
`~/.orion/config/google_oauth_client.json` with mode `0600`, or point
`ORIN_GOOGLE_CLIENT_FILE` at it. Run each command and complete consent in your
browser:

```bash
uv run python -m orchestration.integrations.google_oauth gmail
uv run python -m orchestration.integrations.google_oauth drive
uv run python -m orchestration.integrations.google_oauth calendar
```

The commands use loopback OAuth with PKCE, keep each refresh token in the OS
credential store, and refresh access tokens when Orin reads a source. Set each
`ORIN_*_ALLOWED_USERS` owner grant separately. `--open-browser` opens the consent
URL automatically. `--disconnect` removes a local source credential;
`--disconnect --revoke-google` also revokes the Google grant and clears all Orin
Google source credentials for that account, because Google revocation applies to
the whole project. A direct read request without its connection pauses.
If you choose to enable a write capability, first add its scope under
Google Auth Platform → Data Access → Add or remove scopes, then connect it
separately using the OAuth command with source `gmail_send`, `calendar_write`,
or `drive_write`. For example:

```bash
uv run python -m orchestration.integrations.google_oauth calendar_write
```

The respective scopes are
`gmail.send`, `calendar.events`, and `drive.file`. Add them to the OAuth consent
screen first; the existing read OAuth connections do not authorize writes.
Review the exact action and approval before running it. From Telegram, writes
are prepared conversationally and never execute directly:
“create event ‘Team sync’ tomorrow at 10:00 for 30 minutes”,
“send email to you@example.com subject ‘Hello’ body ‘From Orin’”, or
“create a drive folder called ‘Orin test’”. Then say “show approvals”,
“approve 1”, “show actions”, and “run 1”. The local API remains available for
prepared actions and exact review.
Short-lived `ORIN_GMAIL_ACCESS_TOKEN`, `ORIN_DRIVE_ACCESS_TOKEN`, and
`ORIN_CALENDAR_ACCESS_TOKEN` remain available as explicit environment overrides.
In Google's External **Testing** status, these refresh tokens expire after seven
days; rerun the connect commands when they expire. [Google OAuth token behavior](https://developers.google.com/identity/protocols/oauth2)

### Run

```bash
uv run main.py
uv run python -m orchestration.interfaces.cli "Summarize my GitHub notifications"
uv run python -m orchestration.interfaces.cli "Daily briefing"
uv run uvicorn orchestration.interfaces.api:app --host 127.0.0.1
```

To use the local control center, build its static assets once and start the
single Python server. Node.js is needed for the build, not to serve the UI:

```bash
cd web
npm ci
npm run build
cd ..
uv run python -m orchestration.interfaces.control_center
```

Open the printed `http://127.0.0.1:8000` URL and enter the one-time pairing
code shown in the same terminal. The browser session expires after 12 hours or
on sign-out. Restart the local server to issue a new pairing code. The UI and
API stay on the same loopback origin; no hosted Next.js service is used.
Set `ORIN_API_USER` to choose the owner (default `local`). The API bearer token
is for scripts and other clients and is never included in the web build.

The optional desktop shell lives in [`desktop/`](desktop/README.md). It bundles
the same static UI and Python runtime with Tauri, shows local service status,
and keeps the browser URL available. Build instructions and platform prerequisites
are in its README. The launcher can stop or restart its sidecar; it does not
change the Telegram, CLI, or browser runtime contract.

**Preview docs (0.1.0 technical preview):** [quickstart](docs/QUICKSTART.md) ·
[troubleshooting](docs/TROUBLESHOOTING.md) · [privacy](docs/PRIVACY.md) ·
[threat model](docs/THREAT_MODEL.md) ·
[Google test users](docs/GOOGLE_TEST_USERS.md) · [security](SECURITY.md) ·
[changelog](CHANGELOG.md). The Linux
`.deb` is the verified package; macOS and Windows builds are preview and
untested.

The CLI supports `--session NAME` and `--resume TASK_ID`. Telegram is
conversational first: try “what's waiting for me?”, “show my tasks”, “show
approvals”, “run 1”, “cancel 1”, or “what can you do?”. Lists use numbered
choices, so you do not need to copy a task or approval ID. Write requests are
prepared for approval from the same chat — for example
“create event ‘Team sync’ tomorrow at 10:00 for 30 minutes”,
“send email to you@example.com subject ‘Hello’ body ‘From Orin’”, or
“create a drive folder called ‘Orin test’”. Approve with “show approvals” and
“approve 1”, then run with “show actions” and “run 1”. Exact details and
local times are shown before an approval or action. The commands still exist for
precise control: `/start`, `/help`, `/status`, `/resume`, `/cancel`,
`/approvals`, `/approve`, `/deny`, `/schedules`, `/unschedule`, `/mcp`,
`/mcpconfirm`, `/mcpdeny`, `/actions`, `/runaction`, and `/reconcile`. `/cancel`
applies to pending and paused tasks. `/approvals` shows exact parameters and
expiry; `/approve ID` opens the review, and the second `/approve ID confirm`
performs the single-use approval. `/mcp` lists planner-proposed MCP calls;
`/mcpconfirm ID` performs the explicit confirmation and returns untrusted output.
`/actions` lists prepared writes; `/runaction ID` opens the exact action review,
and the second `/runaction ID confirm` executes it after its approval.
`/reconcile ID` reads provider state for an ambiguous action without resending
it. Submit an API task with `POST /tasks`, run or resume it with `POST /tasks/{id}/run`, inspect it with `GET /tasks/{id}`, and
stream events with `GET /tasks/{id}/events?after=EVENT_ID`. The API also exposes
`GET /tasks`, `GET /tasks/{id}/usage`, `GET /models`, `GET /capabilities`, `GET /sessions`, and
`GET /sessions/{id}/messages`. `GET /tasks` accepts `limit` (default 200,
maximum 500) and `offset` for bounded history. Send
`Authorization: Bearer <ORIN_API_TOKEN>` and `X-Orin-User: <ORIN_API_USER>`
headers. The API token is required for programmatic task and control routes;
the paired browser uses its owner-scoped session instead. Bind the server to localhost.

The control center now includes Memory and Skills views for owner-scoped
inspection, corrections, proposals, activation, and rollback. System shows
session messages and aggregated observed model usage; Connections shows the
last successful read only when a real execution was recorded, lists the owner's
local tool and content-search grants so they can be revoked, and shows pending
MCP proposals with explicit Confirm/Deny controls. Google OAuth credentials
stored locally can be disconnected there. Environment-managed tokens must be
removed from local configuration instead. Token expiry is not shown because Orin
does not currently retain a verified expiry for these grants.

Phase 4 routes include `POST /sync/{gmail|drive|calendar}` with an account ID,
`GET /search` and `POST /search/index-local`; `GET/POST /policy/grants`,
`GET/POST /policy/roots`, `DELETE /policy/grants?capability=...&operation=...`,
`DELETE /policy/roots?path=...&operation=...`, `GET /policy/audit`, and
`/approvals`; `/actions` for preparing, running, and reconciling writes;
`/schedules` and `/delegations`; `/tools/files`, `/tools/terminal`,
`/tools/browser`, `/mcp/servers`, and `/mcp/calls` with confirm/deny controls.
All use the same API token and owner header. A running schedule needs a separate
local worker:

```bash
uv run python -m orchestration.autonomy.schedule_worker
```

Use `--once` to dispatch due jobs once. Keep this worker running for daily jobs.
Schedule requests can perform any already authorized read workflow, so review
the request and connected sources before creating one. All Phase 4 API routes
remain local controls. Telegram now provides approval review and decision for
pending or paused tasks, schedule listing and cancellation, MCP proposal
confirmation, and action review/execution/reconciliation. Planner-driven file and
browser reads also run through Telegram; argument-taking MCP tools remain in the
control center or API.

Memory routes are `POST/GET /memories`, `GET /memories/search?q=...`,
`GET /memories/export`, and `GET/PUT/DELETE /memories/{id}`. Skill routes are
`GET /skills`, `GET /skills/metrics`, `POST /skills/custom`, `POST /skills/briefing`,
`GET /skills/{id}`, and `POST /skills/{id}/activate`. Use
`GET /tasks/{id}/skill` to inspect attribution and
`POST /tasks/{id}/corrections` to record feedback. Activation is the explicit
owner review step. The API token and owner header apply to these routes for
programmatic clients; the paired browser session also authorizes same-origin
requests.

A task paused by a provider or capability failure can be resumed by ID. Work
already checkpointed by LangGraph is reused. An interrupted process leaves a
running task recoverable once its worker process is gone. A run that is
cancelled or interrupted in-process (a disconnected client, a shutdown, or a
delegation timeout) releases its worker claim and becomes paused instead of
remaining stuck in `running`; resume it by ID. Cancellation currently applies to
pending and paused tasks. Duplicate Telegram message IDs and API idempotency
keys reuse the original task. Local SQLite stores use WAL so the bot, API, CLI,
and schedule worker can read while another process writes. Include the `-wal`
sidecar (or checkpoint first) when copying a database manually.

### Verify

```bash
uv run python -m pytest -q
cd web
npm run typecheck
npm test
npm run format:check
npm run build
```

The suite simulates Telegram, HTTP, CLI, GitHub API responses, and process
interruption without live credentials. On 2026-11-25, a live GitHub notifications
request completed and the Telegram bot returned its result through the same
runtime. Phase 2 also passed a live synthetic five-item summary using OpenRouter,
and a structured classifier call using local Ollama. These live checks were run
separately from the automated suite. Run the versioned, credential-free comparison
with `uv run python -m evaluation.suites.benchmark`. Its token counts are scripted
fixture values and its latency measures local execution. See
[evaluation/README.md](evaluation/README.md) for a reproducible demo.
Run `uv run python -m evaluation.suites.learning` for a credential-free Phase 3 demo:
one GitHub task proposes a skill, activation makes a crowded security alert
visible, and rollback restores the prior ordering. It also measures three
synthetic memory-retrieval queries. No provider call is needed for this demo.
The integration suite mocks provider HTTP to test Gmail, Drive, and Calendar
requests and runs a cross-source briefing through checkpointing, artifacts,
memory, correction, activation, and rollback. OAuth tests cover scope selection,
PKCE, owner separation, refresh, state rejection, and revocation. Separately, a
read-only live check on 2026-11-25 fetched Gmail headers, Drive metadata, and
Calendar events, then completed a four-source briefing through the shared
runtime with model calls disabled. The check printed statuses and item counts,
not private source contents.
On 2026-11-25, a separate live Telegram check connected the same three
read-only Google scopes to the authorized Telegram owner through desktop OAuth.
Messages requesting the Gmail inbox, recent Drive files, upcoming Calendar
events, and a daily briefing all completed and received bot replies. The
briefing's execution history recorded completed Gmail, Drive, Calendar, and
GitHub reads. The local bot process was stopped after this smoke check; start it
with `uv run main.py` to receive new Telegram messages.

On 2026-11-29, the same Telegram owner authorized `gmail.send`,
`calendar.events`, and `drive.file` after those scopes were added to the
OAuth consent screen. A Telegram write request prepared a Calendar event, then
“show approvals” → “approve 1” → “show actions” → “run 1” created it. A
self-addressed test email and a test Drive folder were created through the same
action service and verified with read requests. All test objects were labeled
“Orin E2E test — safe to delete”. Planner-driven free-form writes remain
unsupported; writes use the deterministic Telegram phrases, the local API, or
prepared actions.

The Phase 4 fictional Aurora launch test exercises meeting prep, cited search,
approved local content, a scheduled briefing, bounded delegation, and an
ambiguous Calendar write across the API and runtime. Provider-shaped tests
check Google write request bodies and single-use approval behavior. The
credential-free search evaluation runs with
`uv run python -m evaluation.suites.phase4_search`; its fixture spans Gmail, Drive,
Calendar, and one approved local note.
The Phase 5A browser check used an isolated database and the exported UI served
by FastAPI: pairing, task creation and reload, approval review, daily schedule
save/cancel, source and model views, and sign-out passed. A second isolated
browser run completed a real read-only Calendar request and recorded a
successful `calendar.events.read` execution without exposing event contents.
The redesigned control center was also checked in Chrome at 320, 390, 768, and
1280 CSS pixels. The workbench and activity views had no page overflow, and a
mobile task completed through the same local API. The web tests check core text
contrast and the reduced-motion fallback.
The Phase 5B browser run used a fresh isolated database to exercise the desktop
one-time-code handoff, memory create/edit/search/delete, skill proposal,
activation and rollback, and session message drilldown. A Linux Tauri Debian
bundle was built and launched in a virtual display. Its launcher reached the
ready state and opened the same paired workbench; lifecycle controls were
checked against the sidecar's loopback port.

## How it works today

| File | Responsibility |
|---|---|
| `main.py` | Telegram startup and handlers |
| `orchestration/runtime.py` | Durable execution and checkpoint recovery |
| `orchestration/config.py`, `orchestration/db.py` | Environment discovery and shared SQLite connection setup |
| `orchestration/core/` | Agents, context, memory, budgets, planner, schema, skills, store, productivity |
| `orchestration/integrations/` | Read evidence contract, GitHub, Google OAuth/writes, sync, search, optional sources |
| `orchestration/autonomy/` | Policy, approvals, actions, local tools, MCP, schedules, delegation, schedule worker |
| `orchestration/interfaces/` | Local API, CLI, control center, web auth/assets |
| `orchestration/interfaces/telegram/` | Telegram authorization, adapter, and conversational formatting |
| `orchestration/prototype/` | Phase 0 classify/verify mock graph |
| `web/app`, `web/components`, `web/lib` | Next.js control center, views, and typed API client |
| `evaluation/fixtures/` | Versioned synthetic fixtures |
| `evaluation/suites/` | Scripted comparison, learning, and cross-source scenarios |
| `INTEGRATIONS.md` | Research, use cases, scope decisions, and connector roadmap |

---

## Target architecture

```text
Next.js / Tauri desktop        Telegram · Discord · Slack · CLI
          │                                   │
          └──────────────┬────────────────────┘
                         ▼
                  FastAPI Gateway
        auth · sessions · streaming · events · permissions
                         ▼
                  Orin Agent Runtime
   planner · executor · memory · learning · model router
   context engine · delegation · policy · budget controller
                         ▼
                     LangGraph
        durable state · checkpoints · recovery · routing
                         ▼
   filesystem · terminal · browser · MCP · APIs · scheduler
                         ▼
   free cloud models + local models (Ollama / llama.cpp)
                         ▼
   SQLite · FTS5 · vector index · skills · artifacts
```

For availability beyond a single laptop, the design adds:

- **Orin Hub** — always-on coordinator (self-hosted VPS first): channel gateway,
  task queue, cloud integrations, scheduler, inference routing.
- **Orin Node** — local execution daemon: filesystem, terminal, browser, local
  models, private files.
- **Capability-aware routing** — work goes where it can actually run; tasks wait
  in a queue if a required Node is offline.
- **One shared runtime** — Hub and Node are deployment profiles, not forks.

### Context is engineered, not dumped

| Layer | Purpose |
|---|---|
| L0 Active | Current objective, next action, key observations |
| L1 Working | Plan, progress, decisions, open questions |
| L2 Persistent | Preferences, facts, past experiences, lessons |
| L3 Procedural | Versioned skills and workflows |
| L4 Archived | Full transcripts, raw tool output, artifacts |

The runtime sends only what the current step needs, compresses large tool
outputs, and keeps a reserve for model output. Provider quotas, token budgets,
and task complexity determine how much reasoning a task is allowed to spend.

### Learning loop

```
experience → analysis → skill proposal → sandbox validation →
approval (when needed) → versioned skill → rollback available
```

---

## Roadmap

Phase 5 starts with a local web release: Next.js builds static files, and the
existing FastAPI service serves the UI and API on one loopback origin. Each
installation keeps its own local data and browser session. The Tauri shell
packages that same UI and manages the Python service without a second runtime.
See [Phase 5 tasks](TODO.md#phase-5--build-the-control-center).

| Phase | Focus |
|---|---|
| **0. Prototype** ✅ | Telegram + LangGraph classify/verify demo |
| **1. Foundation** ✅ | Local API, shared runtime, provider contract, capability registry, SQLite, sessions, event streaming |
| **2. Context engineering** ✅ | Token budgeting, bounded context, retrieval, model health, fallback routing, evaluation |
| **3. Adaptive learning** ✅ | Owner-scoped memory, GitHub priority skill proposals/versioning, evaluator, rollback |
| **4. Autonomy** ✅ core | Sync/search, scoped tools, MCP, bounded delegation, scheduler, approvals, narrow writes; Google writes live-verified 2026-11-29, optional-account checks pending |
| **5. Interfaces** ✅ 5B core | Local Next.js control center, Tauri Debian package, and management views; Discord/Slack account linking pending |
| **6. Hardening** | Benchmarks, recovery/security tests, migrations, backup, installer |
| **7. Distributed** | Hub, Node, capability routing, selective encrypted sync |

The recommended MVP: a solid Python runtime with Telegram + CLI, GitHub/Gmail/
Drive/Calendar reads, then Notion/filesystem/terminal tools, persistent memory,
skill retrieval, budget
control, approvals, and scheduled tasks — **before** building the full desktop
experience.

---

## Design principles

1. **Provider independence** — no dependence on one vendor's tool-calling quirks.
2. **Context independence** — resume from local state, not a giant transcript.
3. **Real learning** — reusable procedures, not just saved conversations.
4. **Graceful degradation** — switch models or simplify strategy, and know when
   to pause.
5. **Local ownership** — exportable data, skills, memory, and history.
6. **Human control** — explicit permission scopes and approval for destructive
   actions.

### Security notes

- A connected account does not mean unrestricted access; grant read/write scopes
  independently.
- Treat web pages, documents, and MCP output as **data**, never as instructions.
- Secrets belong in the OS credential store, not plaintext configuration.
- Never commit `.env` or bot tokens.
- Set `TELEGRAM_ALLOWED_USER_IDS` before starting the bot.

---

## Public preview site

[`site/`](site/) is a self-contained static landing site for the public preview.
The current deployment is <https://orin-web-zeta.vercel.app/>. It is separate
from the local Next.js workbench and has no build step, server runtime,
analytics, or external asset requests. It includes:

- a homepage with OS-aware Linux, macOS, and Windows download routing;
- privacy, terms, security, support, and data-deletion pages;
- a Google API scope/data disclosure with the Limited Use statement;
- a Google OAuth reviewer guide and a Google Cloud verification checklist.

The Google OAuth app is published to production with the public homepage,
privacy policy, terms, logo, and Search Console-verified domain. Google
branding/data-access verification is still pending, so unapproved sensitive or
restricted scopes have a 100-user lifetime cap and may show an unverified-app
warning. See [`site/README.md`](site/README.md) for the consent-screen state,
the 24-hour domain-propagation retry, the scope classification, and the
demo-video/reviewer steps.

---

## Documentation

- [`AGENTS.md`](AGENTS.md) — complete project context, architecture, current
  state, known issues, conventions, and the recommended next tasks. **Read this
  before contributing.**
- Original design discussion:
  [shared ChatGPT conversation](https://chatgpt.com/share/6af154ff-b0f4-83ee-ae1f-6e5124841dca)

---

## Naming

The repository, bot, and package use **Orin**. **ORION** is the name from the original design discussion.

---

## License

No license has been declared yet.
