# AGENTS.md

> **Read this file at the start of every session before changing code.**
> It is the shared context for humans and AI coding agents working on Orin.
> Last updated: 2026-11-25

---

## 1. Project identity

| Field | Value |
|---|---|
| Project name | **Orin** (called **ORION** in the original design discussion) |
| Repository | `orin` |
| Package name in `pyproject.toml` | `orin` |
| Current stage | Early prototype / demo |
| Language | Python 3.14 (`.python-version`) |
| Package manager | `uv` |
| License | Not declared yet |

**Orin is not a chatbot with a desktop wrapper.** It is intended to become a
**local-first, self-adapting personal agent runtime**: one persistent agent that
connects the user's services, remembers context, learns reusable skills, routes
work across models and devices, and is reachable through the interfaces the user
already uses (Telegram first, then Discord/Slack/CLI/desktop).

The original design conversation is the product north star. Its condensed
decisions are captured in §7 and §8 of this file. Do not re-litigate them
without the user's explicit direction.

---

## 2. Core thesis (do not lose this)

> **The LLM is not the agent. The LLM is the reasoning engine inside a runtime
> that owns memory, state, tools, execution, learning, and budgets.**

Everything in the architecture follows from that sentence:

- The runtime must work with small models and tight free-tier quotas.
- Context must be engineered, not dumped into the prompt.
- Long tasks must survive interruptions and provider failures.
- Learning must produce reusable *procedures*, not just chat history.
- The user must own their data, skills, credentials, and execution history.

### The five success criteria

1. **Provider independence** — never depend on one vendor's tool-calling quirks.
2. **Context independence** — resume from local state, not a giant transcript.
3. **Real learning** — become measurably better at recurring work.
4. **Graceful degradation** — switch models/simplify strategy when quotas fail.
5. **Local ownership** — exportable, inspectable, user-controlled data.

---

## 3. Current state

Phase 4 builds on the shared task runtime used by Telegram, CLI, and a localhost
FastAPI gateway. Tasks, sessions, messages, events, and capability executions are
stored in SQLite. LangGraph checkpoints live in a companion SQLite file. A
request mentioning GitHub notifications uses a real GET workflow that groups
unread notifications and prioritizes attention items. Gmail inbox headers,
Drive file metadata, and Calendar events use separate read-only Google adapters;
daily briefings combine available sources and report missing or failed ones.
Items rotate across sources to avoid one busy inbox hiding the rest.
Plain email read wording reaches Gmail. Recent inbox requests return up to ten
headers; sender checks scan the 50 newest unread inbox headers and disclose
when older unread mail was not checked because `gmail.metadata` forbids Gmail's
search query parameter. The combined request was live-read on 2026-11-25.
Google adapters have mocked HTTP tests and were live-authorized and read on
2026-11-25.
Other GitHub and Gmail actions still use the Phase 0 mock graph only for its
direct demo tests. Unrecognized free-form requests go through a capability
planner that can select one connected read workflow, one read-only local tool
(explicit file path or public HTTPS URL), propose a trusted no-argument MCP tool,
ask one clarification question, or refuse. It cannot invent capabilities or
expand permissions. Local tool output is stored privately and returned only as a
bounded untrusted excerpt. MCP proposals never execute directly; they require an
explicit owner confirmation from Telegram, the control center, or the API.
`/help` or “what can you do?” lists only connected sources and implemented read
workflows and tools. General argument-taking MCP planning and terminal or write
execution remain future work. Credential-free tests cover channel entry points,
API authorization, notification fetching, and checkpoint recovery.

Bounded context selects relevant session messages and tool excerpts while
preserving the active objective. The GitHub workflow stores normalized tool
output in a private artifact. Inboxes with at least five notifications use a
budgeted model call for suggested highlights and retain a deterministic source
list. Smaller inboxes use the local summary. Model attempts, health, token usage,
and task budget state are recorded in SQLite. OpenRouter and local Ollama calls
have been exercised live with synthetic data. A versioned, credential-free
benchmark compares scripted single-model and budget-aware routing.

Owner-scoped memory records now use SQLite, FTS5, and a rebuildable character-gram
vector cache. The cache gives fuzzy lexical recall; neural semantic embeddings
are not implemented. Completed GitHub tasks save 30-day episodes. Working
memories expire after 7 days; other categories persist until deletion. Larger
read workflows retrieve relevant memories into the bounded model context.
The GitHub workflow records its active declarative skill version. A completed
run with a security alert can propose an improved priority order, validated
against synthetic fixtures. An owner must explicitly activate it; activating
the previous version rolls back. The local API exposes owner-scoped memory
inspection, correction, export, and deletion, plus skill inspection, activation,
and usage metrics. The registry also holds a daily-briefing source-order skill;
an explicit correction such as “calendar first” can propose a new version.

Phase 4 adds incremental Google metadata sync, cited search, deterministic
meeting preparation and follow-up queues, owner-scoped policy and single-use
approvals, scoped local tools, stdio MCP trust, durable schedules, and bounded
child tasks. Narrow Gmail send, Calendar event create, and Drive folder create
actions stop on ambiguous provider responses and have provider-shaped tests.
The optional Notion, Todoist, Slack, and Microsoft Graph read adapters have not
been live verified. Google write scopes (`gmail.send`, `calendar.events`,
`drive.file`) were live-verified on 2026-11-29 for both the local owner and the
configured Telegram owner. Telegram can prepare these writes from deterministic
phrases; exact approval and execution remain separate steps. Planner-driven
free-form tool use beyond the implemented read workflows, skill synthesis,
neural embeddings, and Hub/Node execution remain future work. The GitHub
notifications endpoint rejects fine-grained tokens, so its read workflow uses
a classic token with the `notifications` scope and makes GET requests only.

Phase 5A adds a static Next.js control center served from the same loopback
FastAPI process as the API. A terminal-issued one-time code pairs one browser
session for the configured owner; HttpOnly cookies, same-origin checks, and
CSRF guard browser writes. The UI shows tasks, results, usage, model health,
locally configured sources, approvals, and schedules. The browser flow was
tested against a local server with an isolated database. The subsequent 5B
work adds the desktop wrapper and deeper memory/skill controls.
The UI design is recorded in `web/DESIGN.md`: task-first layout, restrained
warm-neutral tokens, accessible status labels, and reduced-motion fallbacks.
The pairing screen and workbench share a saved light/dark preference that
defaults to the OS setting. The SVG favicon is part of the Next.js static
export and is served from the loopback FastAPI process.
Phase 5B adds a Tauri launcher under `desktop/`. It starts a PyInstaller-frozen
copy of the same Python service and exported UI, exposes stop/restart and the
loopback browser URL, and opens a local webview after one-time pairing. A
desktop-environment launch has no repository working directory, so all entry
points resolve credentials through `orchestration/config.py`:
`ORIN_ENV_FILE`, the current directory `.env`, `~/.orion/config/.env`, then the
source checkout `.env`, without overriding process environment values. Failed
tasks record a redacted `error_detail` beside the exception type so the
workbench can explain a pause instead of showing only `RuntimeError`. The
browser control center now manages memory and skill versions and inspects
session messages, observed usage, and successful source reads. Google OAuth
disconnect is local-only. Desktop task/approval notifications are generic and
contain no request contents. Telegram is conversational first: status, task
review, approvals, schedules, MCP confirmations, and actions use friendly
summaries and numbered choices; exact parameters and local times remain visible.
The precise slash commands remain available. Telegram also exposes MCP proposal
confirmation and action review/execution/reconciliation. Planner file/browser
reads run through the same runtime. Argument-taking MCP tools remain in the
control center/API. Discord and Slack channel adapters remain gated on verified
account linking and channel authorization.

Stage 1 adds the self-hosted preview shell around that runtime. Non-secret
settings live in `~/.orion/config/settings.toml`; application secrets
(Telegram token, OpenRouter key) live in the OS keyring under `orin.runtime`.
Environment variables remain the highest-precedence override. A loopback
`/setup` wizard (HTTP API plus `setup.html`) validates models, captures the
Telegram owner, connects Google with per-capability consent, optionally grants
prepared write actions, and marks setup complete. The wizard is gated by
`ORIN_SETUP_TOKEN`; the desktop launcher generates it, while source installs set
it explicitly. `orchestration/interfaces/service.py` supervises uvicorn, the web
assets, and optional Telegram polling in one process; the desktop sidecar uses
it. Logging is rotated and redacted under `~/.orion/logs`; `orchestration.backup`
and `orchestration.diagnostics` provide local export/restore and a support
bundle. Telegram's numeric user ID is the channel credential, not the data
owner: after setup, tasks, approvals, Google tokens, and policy grants use the
configured local owner. Pre-wizard Telegram-ID-scoped data is not automatically
migrated. Preview Google builds may embed one shared test-mode OAuth client; the
Google test-user allowlist is the access boundary. CI builds Linux packages and
preview macOS/Windows bundles; the latter are not verified. The project license
and external tester validation remain open.

## 4. Repository map

| File | Responsibility |
|---|---|
| `main.py` | Telegram startup and handlers |
| `orchestration/runtime.py` | Shared execution, checkpoints, recovery |
| `orchestration/config.py` | Launch-directory-independent local environment loading |
| `orchestration/settings.py` | Non-secret settings, keyring secrets, env precedence |
| `orchestration/logging_setup.py`, `orchestration/diagnostics.py`, `orchestration/backup.py` | Redacted logs, support bundle, and WAL-safe local backup/restore |
| `orchestration/db.py` | Shared SQLite connection setup and WAL journal mode |
| `orchestration/core/` | Agents, planner, context, memory, budgets, skills, store, schemas, productivity |
| `orchestration/integrations/` | Evidence contract (`sources.py`), GitHub, Google, sync, search, optional reads |
| `orchestration/autonomy/` | Policy, actions, local tools, MCP, schedules, delegation, schedule worker |
| `orchestration/interfaces/` | API, setup wizard, supervised service, CLI, control center, web auth/assets |
| `orchestration/interfaces/telegram/` | Telegram app builder, supervisor, adapter (`bot.py`), and formatting (`ui.py`) |
| `orchestration/prototype/` | Phase 0 mock graph topology and nodes |
| `evaluation/fixtures/` | Synthetic fixtures |
| `evaluation/suites/` | Benchmark, learning, and cross-source scenarios |
| `web/app`, `web/components`, `web/lib`, `web/styles` | Static Next.js pages, views, typed API client, and visual tokens |
| `web/DESIGN.md` | Interface decisions and research references |
| `site/` | Deployable static public landing site, OS-aware downloads, policies, Google API disclosure, reviewer guide |
| `desktop/` | Tauri launcher, setup window, bundled Python sidecar build, native package |
| `docs/` | Preview quickstart, troubleshooting, privacy, threat model, Google test users |
| `.github/workflows/ci.yml` | Python, web, and preview desktop build matrix |
| `tests/` | Credential-free workflow and adapter tests |
| `TODO.md` | Phase and release-stage checklists and completion criteria |
| `INTEGRATIONS.md` | Integration research and connector roadmap |

## 5. How execution works

The runtime creates a task with an owner, session ID, request, kind, status, and
optional idempotency key. A task moves from pending to running and then completed
or paused. Pending or paused tasks can be cancelled. Another invocation resumes
a paused task from its LangGraph checkpoint. A running task whose worker process
has exited can be recovered. Checkpoints use the task ID as the thread ID.
Task records and checkpoints are in separate SQLite files to avoid writer locks.
Local stores enable WAL so channel processes, the API, and the schedule worker
can read during writes. A running task records the owning process ID; a cancelled
or interrupted coroutine releases that claim as paused, and a stale same-process
claim is recoverable.

Telegram is authorized before task submission. The configured local owner owns
tasks, grants, and Google credentials; the Telegram user ID only authorizes the
channel (legacy installs without a settings file keep Telegram-ID scoping). GitHub notifications, Gmail inbox
headers, Drive metadata, Calendar events, optional source reads, meeting prep,
follow-up queues, and daily briefings use the shared
read graph. Each source has an owner grant and token setting. Daily briefings
record partial failures and proceed with available sources. Requests outside the
deterministic read routes go through the capability planner, which selects only
from connected read workflows, asks for clarification, or refuses. The Phase 0
classifier/mock executor and bounded verifier graph remain available for its
direct demo tests, not normal execution. Duplicate Telegram
message IDs reuse a task. CLI, API, and browser control center call the same
`Runtime` methods. Programmatic API clients use a bearer token and configured
owner ID; the paired browser uses a local session and CSRF token.
Phase 4 API routes retain the same owner boundary. Google sync/search state,
policy/approval state, actions, and schedules use companion SQLite files;
delegations share the task database. The local schedule worker dispatches
through `Runtime.submit` and `Runtime.run`. Google write actions require a
separate scoped OAuth credential, a grant, an exact approval, and a stable
idempotency key. Unknown outcomes are not sent again automatically.

### 5.1 Prototype graph state

`GraphState` in `orchestration/prototype/nodes.py` contains `user_id`, `message`, `intent`,
`service`, `arguments`, `execution_result`, `execution_status`,
`verification_result`, `verification_status`, `feedback`, `retry_count`, and
`final_response`. The notification graph has `task_id`, `request`,
`notifications`, and `final_response`. The runtime owns session, task, and event
records in `orchestration/core/store.py`. The read graph retains the legacy
`notifications` key for checkpoint compatibility and adds `observations` and
`source_status` for other read workflows, plus artifact path and bounded context
excerpt, and `gmail_response` for planned Gmail header reads. Model budgets and
health are stored with task and model records. A
separate `skill_executions` record pins the exact skill version used by each
read task; memory and skill records are owner-scoped.

### 5.2 Model configuration

`ORIN_MODEL` selects the primary model and defaults to
`openrouter:nvidia/nemotron-3.5-lightning:free`. `ORIN_FALLBACK_MODEL` optionally
selects a backup. The backend contract normalizes structured response, model
name, observed token usage, and known capabilities. `openrouter:` and `ollama:`
model identifiers use the installed LangChain integrations. Ollama uses native
JSON schema output. `ORIN_CONTEXT_TOKENS`, `ORIN_OUTPUT_RESERVE`,
`ORIN_TASK_MODEL_CALLS`, and `ORIN_TASK_MODEL_TOKENS` set conservative limits.
`ORIN_PLANNER=auto` enables the capability planner for requests the deterministic
router does not recognize; `off` uses a deterministic refusal instead. The
planner call uses the same router, budget, and usage observer as other model
calls. Missing provider quota is recorded as unknown. Rate limits apply a cooldown.

## 6. Running the foundation

Python 3.14 and uv are specified in `.python-version` and `pyproject.toml`.
Run `uv sync`. Set `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_IDS`, and
`OPENROUTER_API_KEY` for Telegram with the default model. Set `GITHUB_TOKEN`
and `ORIN_GITHUB_ALLOWED_USERS` for the GitHub notifications capability. The
GitHub token must be a classic personal access token with `notifications` scope.
Set `ORIN_API_TOKEN` for the local API. See README for complete commands and
configuration. Use `uv run python -m pytest -q` for credential-free tests and
build the UI with `cd web && npm ci && npm run build`. The deployable public
landing page is static under `site/`; preview it with
`python3 -m http.server 8080 --directory site` and deploy the directory contents
as the document root. See `site/README.md` for the Google verification checklist.
Start the combined local
server with `uv run python -m orchestration.interfaces.control_center` from the project root.
The terminal prints a one-time pairing code; restarting issues a new code.
Use
`uv run python -m evaluation.suites.benchmark` for the scripted comparison. A small
local Ollama model can be set as `ORIN_FALLBACK_MODEL`. Run
`uv run python -m evaluation.suites.learning` for the credential-free skill adoption
and rollback demonstration. Google read adapters use independent desktop OAuth
grants with refresh tokens in the OS credential store and matching
`ORIN_*_ALLOWED_USERS` grants. Short-lived environment access tokens remain
overrides. Run `uv run python -m evaluation.suites.phase4_search` for the synthetic
cross-source search fixture and `uv run python -m orchestration.autonomy.schedule_worker`
to dispatch due jobs. See `README.md` and `INTEGRATIONS.md` for setup and scopes.

---

## 7. Target architecture (north star)

### 7.1 Layers

```
Presentation     Next.js + React + Tailwind + shadcn/ui; Tauri 2 desktop shell
      │          (localhost-only API; Tauri manages the Python service lifecycle)
      ▼
FastAPI Gateway  auth · sessions · streaming · events · permissions
      ▼
Agent Runtime    Planner · Executor · Memory · Learning · Model Router
      │          Context Engine · Delegation · Policy Engine
      ▼
LangGraph        durable state · conditional routing · checkpoints · recovery
      ▼
Capabilities     filesystem · terminal · browser (Playwright) · MCP · APIs · scheduler
Inference        free cloud APIs + local models (Ollama / llama.cpp / OpenAI-compatible)
Persistence      SQLite · FTS5 · vector index · skills · artifacts · checkpoints
```

**One shared Python runtime.** Do not build a second agent implementation for
the Hub. Different deployment profiles, same execution protocol.

### 7.2 Hub / Node hybrid (the always-online answer)

The local-only version dies when the laptop sleeps. The chosen direction is
local-first **and** cloud-accessible:

- **ORION Hub** — always-on coordinator on a VPS/self-hosted server:
  channel gateway, task queue, coordinator, cloud integrations, scheduler,
  inference router, task persistence, notifications.
- **ORION Node** — local execution daemon on the user's machine:
  filesystem, terminal, browsers, local models, private documents, local apps,
  device-specific tools, local memory/artifacts.
- Communication: **outbound authenticated WebSocket/HTTPS** from Node to Hub
  (no inbound port forwarding required).
- Tasks that need an offline Node are **queued**, not failed.
- **Capability-aware routing**: every Node reports capabilities; the Hub places
  each operation where it can execute.

Recommended choices from the design conversation:

| Decision | Choice |
|---|---|
| Hub hosting | Self-hosted VPS first; managed Hub later/optional |
| Data | Hybrid: local primary + selective encrypted sync |
| Nodes | Multiple devices, all optional |
| Connection | Outbound authenticated WebSocket / HTTPS |
| Warning | Do not fork the runtime into two implementations |

### 7.3 Context engineering engine

Memory layers:

| Layer | Contents | Budget/role |
|---|---|---|
| **L0 Active** | Current objective, next action, relevant observations | 2k–5k tokens |
| **L1 Working** | Plan, progress, decisions, open questions | Retrieved selectively |
| **L2 Persistent** | Preferences, facts, prior experiences, lessons | SQLite + FTS5 + vectors |
| **L3 Procedural** | Skills, workflows, tool instructions | Versioned `SKILL.md` |
| **L4 Archived** | Full transcripts, old tool output, artifacts | Retrieved only when relevant |

Rules:

- Never send all layers to the model.
- Count tokens with the provider tokenizer when possible; estimate conservatively
  otherwise.
- Compress large tool outputs into structured summaries; keep raw output on disk.
- Expose tools/skills progressively, not all at once.
- **Never truncate the active objective or critical execution state.**

### 7.4 Provider strategy

Support Gemini, Groq, OpenRouter, NVIDIA NIM, Ollama, llama.cpp, and any
OpenAI-compatible endpoint. Maintain per-model capability and health records
(context window, tool support, JSON mode, remaining quota, cooldown). Route by
task complexity; fall back without losing the LangGraph checkpoint.

Free tiers are finite. The product promise is **doing more within limits**, not
unlimited autonomy.

### 7.5 Memory, learning, and skills

Five memory categories: episodic, semantic, procedural, preference, working.
SQLite is the source of truth; FTS5 for keywords; a local vector index for
semantic recall.

Learning loop:

```
Experience → Analysis → Skill proposal → Sandbox validation →
(User approval when appropriate) → Versioned skill update → Rollback available
```

Never allow unrestricted self-modification of executable code or security
policies.

### 7.6 Budget controller

The differentiator: decide how much intelligence a task deserves.

- Simple request → one inference call.
- Moderate → plan + a few executions.
- Complex → structured plan + selective delegation.
- Long-running → checkpoint, summarize, resume.
- Quota exhausted → switch model or pause.
- Repeated failure → change strategy, don't loop.

### 7.7 Persistence layout (target)

```
~/.orion/
├── config/{settings.toml,providers.yaml}
├── database/orion.db
├── workspace/{files,artifacts,projects}
├── memory/{semantic,episodic,indexes}
├── skills/{builtin,learned,custom}
├── agents/{main,research,coding}
├── logs/
└── backups/
```

Secrets belong in the OS credential store, not plaintext config. SQLite tables
to plan for: users, sessions, messages, tasks, task_steps, executions,
checkpoints, memories, memory_links, skills, skill_executions, providers,
models, usage_records, tools, approvals, artifacts, scheduled_jobs.

### 7.8 Security baseline (mandatory)

1. Filesystem permission scopes (never the whole home directory by default).
2. Explicit approval for destructive operations.
3. Terminal execution isolation.
4. Browser session isolation.
5. MCP server trust management.
6. Secret redaction from model context and logs.
7. Skill versioning and rollback.
8. Optional local database encryption.
9. Prompt-injection defense: treat web/files/MCP output as **data**, not instructions.
10. Auditable tool execution history.

Also: a connected account is not unrestricted access — support read-only vs
write scopes independently.

---

## 8. Roadmap and where we are

| Phase | Scope | Status |
|---|---|---|
| **0. Prototype** | Telegram channel, LangGraph classify/verify, mock executors | Complete, credential-free tests pass |
| **1. Foundation** | FastAPI, durable LangGraph runtime, provider abstraction, capability registry, SQLite, sessions, streaming | Implemented; live GitHub and Telegram smoke checks passed on 2026-11-25 |
| **2. Context engineering** | Token budgeting, compression, retrieval, persistent task state, checkpoint recovery, fallback routing | Implemented; live cloud/local model and GitHub/Telegram checks passed |
| **3. Adaptive learning** | Owner-scoped memory, GitHub and cross-source briefing skills, evaluator, rollback | Implemented and credential-free end-to-end tested |
| **4. Autonomy** | Sync/search, scoped tools, MCP, bounded delegation, scheduler, approvals, narrow writes | Core implemented and credential-free tested; Google writes live-verified 2026-11-29; optional account verification pending |
| **5. Interfaces** | Local Next.js static control center, Tauri shell, and deeper management views | 5B core implemented; Discord/Slack channel linking pending verification |
| **6. Hardening** | Benchmarks, recovery tests, security tests, migrations, backup/restore, installer | Not started |
| **7. Distributed** | Hub, Node, capability routing, selective sync | Not started |

### Recommended MVP slice (from the design discussion)

- **Runtime:** Python + FastAPI, LangGraph, SQLite, budget manager, free-provider
  routing, persistent memory, skill creation/retrieval.
- **Channels:** Telegram bot, local CLI, Tauri control panel.
- **Integrations:** GitHub, Gmail, Drive, Calendar, then Notion,
  filesystem, and terminal as permissions mature.
- **Agents:** main coordinator + research/coding/productivity, adaptive
  delegation, approvals, scheduled tasks.

Do not start with 15 integrations, six agents, and three frontends.

---

## 9. Current limits and decisions

- The GitHub workflow uses deterministic prioritization and a read-only GET
  operation. The required classic token has broader permissions than this code
  uses because GitHub's endpoint rejects fine-grained tokens.
- Gmail inbox headers, Drive metadata, and Calendar event reads passed live
  account checks on 2026-11-25. Narrow Google writes passed live account checks
  on 2026-11-29 for Gmail send, Calendar event create, and Drive folder create.
  Optional source reads still have only credential-free provider tests.
  GitHub/Gmail requests outside the implemented workflows are not executed; the
  capability planner can clarify or refuse, and never claims an action ran.
- Google uses desktop OAuth with PKCE, independent scopes and OS credential
  storage. The External Testing refresh tokens expire after seven days. Packaged
  preview builds may embed one shared Orin OAuth client injected at build time;
  testers must be added to the Google test-user list, and the client JSON is
  never committed. A runtime `ORIN_GOOGLE_CLIENT_FILE` overrides the bundled
  client. The capability API reports local configuration, not current provider
  acceptance.
- Stage 1 is a self-hosted Linux-first preview. The setup API requires
  `ORIN_SETUP_TOKEN`; the macOS and Windows bundles are CI previews, not
  verified; installers are unsigned. The shared Google client is test-mode, and
  testers must be on the test-user list. The wizard unifies new Telegram activity
  under the configured local owner, but legacy Telegram-ID-scoped data is not
  migrated. The project license and 20–50-tester validation remain open.
- The API supports a single configured owner for its bearer token and must be
  bound to localhost. Cancellation applies to pending and paused tasks.
- Telegram approval review is exact and owner-scoped. The slash-command path is
  two-step; the conversational path requires a prior numbered list and names one
  item. Approving does not execute an action; “run 1” or `/runaction ID confirm`
  explicitly runs an approved prepared action.
- Planner-driven local tools are limited to a single filesystem read under an
  approved root and a single public-HTTPS browser fetch. The planner must copy
  an explicit path or URL from the request, and the runtime re-checks that the
  value appears verbatim in the current request. The browser is profile-isolated
  but not network-sandboxed; terminal, writes, and argument-taking MCP tools
  remain outside the planner.
- Planner MCP proposals are limited to trusted, granted tools with no required
  arguments. They create a pending call and never execute until the owner
  confirms it. Trusted MCP executables still run with host-user privileges.
- The learning loop currently applies to one read-only GitHub priority
  procedure. The local vector cache uses character n-grams and a linear scan;
  neural embeddings and approximate nearest-neighbor search remain future work.
- Provider quota discovery and distributed execution remain future work.
  Unknown quota remains explicit in model records.
- Phase 4 browser reads use a temporary profile and public-HTTPS precheck, but
  do not have a network sandbox. Trusted stdio MCP executables have host-user
  privileges. Calendar and optional source account labels are not verified by
  the provider. Existing Phase 0 mock actions do not pass through Phase 4 policy.
- Python 3.14 remains the target. The installed LangChain stack emits Pydantic
  V1 compatibility warnings during tests.
- A Telegram reply rejected by Telegram cannot be delivered. The bot logs a
  generic error without logging the request or credentials.

---

## 10. Conventions

- **Package manager:** `uv` only. Add deps with `uv add`; commit `uv.lock`.
- **Python style:** small pure functions in `orchestration/prototype/nodes.py`, model/prompt setup in
  `orchestration/core/agents.py`, contracts in `orchestration/core/schema.py`, wiring in
  `orchestration/prototype/graph.py`.
- **State changes:** if you add/rename a `GraphState` key, update every writer,
  reader, graph edge, and the table in §5.2 of this file.
- **Model access:** go through a single provider/model configuration point.
  Do not scatter model IDs across files.
- **Async:** channel handlers are async; prefer `await agent.ainvoke(...)` over
  blocking `.invoke(...)` once you touch that path.
- **Logging:** replace `print()` with structured logging when you introduce it.
- **Secrets:** read only from environment/credential store; redact in logs and
  model context.
- **Docs:** behavior/contract changes require an update to `README.md` and/or
  this `AGENTS.md`.
- **Scope:** make the smallest change that satisfies the task. Do not reformat
  unrelated files.

---

## 11. Guardrails for agents

**Do**

- Read this file, `README.md`, `git status`, and `git log` before editing.
- Preserve uncommitted user work; never discard or overwrite it.
- Keep the prototype runnable at every commit.
- Prefer adding tests around state mapping/routing before expanding features.
- Ask before destructive operations, dependency downgrades, or architectural
  rewrites.
- Record follow-ups instead of expanding scope silently.

**Don't**

- Commit `.env`, API keys, bot tokens, or logs containing secrets.
- Hardcode a "permanently free" model or promise unlimited free inference.
- Add a cloud dependency that breaks local-first operation.
- Build the desktop UI before the runtime, context engine, router, and durable
  execution exist.
- Duplicate the runtime for Hub and Node.
- Claim a feature works when only a mock/stub exists.
- Add a separate agent per integration; use capabilities and tools instead.
- Enable unrestricted self-modifying code or security-policy changes.

---

## 12. Session workflow

1. **Orient** — read this file, `README.md`, `git status`, `git log --oneline -5`.
2. **Locate the phase** — §8. Respect the current stage; don't jump ahead.
3. **Plan the smallest change** — list files to touch and the state/API impact.
4. **Implement** — follow §10 conventions.
5. **Verify** — syntax check; run targeted tests; run the bot only with valid
   credentials. Never require live credentials for unit tests.
6. **Document** — update `README.md` / `AGENTS.md` if behavior or contracts
   changed.
7. **Report** — files changed, what was verified, known gaps, next step.

### Next milestone

Finish Stage 1 external validation: choose the project license, verify macOS and
Windows packages, run the 20–50-tester onboarding cohort, and close the
remaining Stage 1 checklist items in `TODO.md`. Then complete conditional
Discord/Slack channel linking only with verified account ownership and channel
authorization. Phase 6 hardening follows. Optional read adapters still need live
verification; do not describe fixture-only integrations as live supported.

---

## 13. Glossary

| Term | Meaning |
|---|---|
| **Orin / ORION** | This project; a local-first personal agent runtime |
| **Hub** | Always-on coordinator service (VPS/self-hosted) |
| **Node** | Local execution daemon on a user device |
| **Capability** | A declared ability of a node/tool (e.g. `filesystem`, `gmail`) |
| **Skill** | Versioned, reusable procedure stored as `SKILL.md` + metadata |
| **Context engine** | Subsystem that selects/compresses/budgets what the LLM sees |
| **Budget controller** | Decides how much inference a task may spend |
| **Free-tier** | Rate/quota-limited hosted inference; a hard constraint, not a promise |
| **OpenClaw** | Inspiration: tools, browser, filesystem, MCP, permissions, sessions |
| **Hermes Agent** | Inspiration: persistent memory, adaptive skills, learning loop |

---

## 14. References

- OpenClaw: <https://github.com/openclaw/openclaw>
- Hermes Agent: <https://github.com/NousResearch/hermes-agent>
- LangGraph: <https://github.com/langchain-ai/langgraph>
- LiteLLM: <https://github.com/BerriAI/litellm>
- Ollama: <https://github.com/ollama/ollama>
- Original design discussion (shared ChatGPT conversation):
  <https://chatgpt.com/share/6af154ff-b0f4-83ee-ae1f-6e5124841dca>

---

## 15. One-line brief

**Build the runtime before the interface: a local-first, budget-aware,
self-improving personal agent that can be reached from anywhere — without
pretending free inference is unlimited.**
