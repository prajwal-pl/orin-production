# Orin quickstart

This is the quickstart for the **0.1.0 technical preview** (Stage 1). Orin is a
self-hosted, single-owner, local-first agent runtime. It is not a hosted service,
there is no shared bot, and there is no remote web access.

Preview expectations:

- The Linux `.deb` is the only desktop package that has been built and launched
  on a real machine. macOS and Windows packages are preview builds and are not
  verified yet. Testers can run Orin from source on any platform with Python 3.14.
- Builds are unsigned. Your OS may show an "unrecognized developer" warning.
- Availability is local. Telegram and scheduled work run only while the local
  service is alive; use an always-on machine if you expect continuous access.
- Google runs in External Testing. Refresh tokens expire after seven days and
  you must reconnect each source (see [Troubleshooting](TROUBLESHOOTING.md)).

## 1. Prerequisites

Required:

- **Python 3.14** and [uv](https://docs.astral.sh/uv/) for a source install.
- **Node.js 22** with npm to build the web workbench.
- A model backend:
  - an [OpenRouter](https://openrouter.ai/) API key, or
  - a local [Ollama](https://ollama.com/) server (default
    `http://127.0.0.1:11434`) with a model pulled, for example
    `ollama pull qwen2.5:0.5b`.
- Free disk space for the runtime, UI, and local databases (several hundred MB),
  plus extra space if you build the desktop sidecar.

Optional:

- A Telegram bot for chat access.
- A Google Cloud OAuth client for Gmail, Drive, and Calendar. The shared preview
  client may already be bundled into a preview build.
- For the desktop shell, the [Tauri prerequisites](https://v2.tauri.app/start/prerequisites/)
  for your OS, plus Rust. See [`desktop/README.md`](../desktop/README.md).

Orin stores data under `~/.orion`. Nothing is hosted by the project.

## 2. Install

### From source

```bash
git clone <repository-url> orin
cd orin
uv sync --locked
```

`uv sync --locked` installs the Python 3.14 environment from `uv.lock`, including
PyInstaller so the desktop sidecar can be frozen later.

### From a preview desktop package (Linux)

Download the latest `orin-linux-deb` artifact from the repository's GitHub Actions
run or release page, then install it:

```bash
sudo apt install ./Orin_*.deb
```

The package installs the Tauri launcher, the frozen Python sidecar, and the
static workbench. It does not install Python or Node on your machine.

## 3. Build the web workbench (source installs)

Desktop packages already include the UI. For a source install, build the static
Next.js export once:

```bash
cd web
npm ci
npm run build
cd ..
```

The export is served by the Python process. Restart the local service after
rebuilding the UI.

## 4. Start the local service

The desktop launcher starts the service for you, generates a one-time setup
token, and opens the wizard from its **Finish setup** button. For a
source/self-hosted install, start the supervised service from the repository
root:

```bash
export ORIN_SETUP_TOKEN="$(uv run python -c 'import secrets; print(secrets.token_urlsafe(24))')"
uv run python -m orchestration.interfaces.service
```

The service binds `127.0.0.1` and prints the workbench URL and a one-time pairing
code. It also serves the setup page. Open:

```text
http://127.0.0.1:8000/setup#token=<the ORIN_SETUP_TOKEN you exported>
```

The setup API rejects requests without this token. Copy the token value, not the
`export` line. Restart the service with a different value to rotate it.

Useful variations:

```bash
uv run python -m orchestration.interfaces.service --port 8100
ORIN_WEB_PORT=8100 uv run python -m orchestration.interfaces.service
```

The legacy entry `uv run python -m orchestration.interfaces.control_center` serves
the same API, setup page, and workbench but starts no Telegram supervisor. The
`service` entry is the one to use for the preview.

## 5. Complete the first-run wizard

The wizard is at `/setup`. Every integration can be skipped; Orin still works as
a local workbench for tasks that do not need an external source.

### Model

- **OpenRouter:** paste an API key. The wizard validates it against
  `https://openrouter.ai/api/v1/key` and stores it in the OS keyring. Choose a
  model ID such as `openrouter:nvidia/nemotron-3.5-lightning:free`.
- **Ollama:** enter the base URL (default `http://127.0.0.1:11434`) and a model
  name. The wizard checks `GET /api/tags` and verifies the model exists.
- A fallback model is optional. Model calls use the per-task budget configured in
  the environment; free-tier quotas are finite.

The key is written to the OS keyring, never to `settings.toml`. If the keyring is
unavailable, set `OPENROUTER_API_KEY` in the environment instead.

### Telegram

1. Open [@BotFather](https://t.me/BotFather) in Telegram, send `/newbot`, and
   follow the prompts.
2. Copy the bot token and paste it into the wizard. Orin validates it with
   Telegram's `getMe`.
3. Open a private chat with your new bot and send `/start`, then press
   **Capture from /start** in the wizard. It polls `getUpdates` for up to 60
   seconds and records the sender's numeric Telegram user ID as the single owner.
4. If capture times out, retry with a fresh `/start`. As a fallback, set
   `TELEGRAM_ALLOWED_USER_IDS` to your numeric ID in the environment and restart
   the service. Other Telegram users are rejected: one owner per installation.

The bot token is stored in the OS keyring under `orin.runtime`. The bot runs
inside the local service, so it stops when the service stops. To create the bot
without the wizard, see the environment-variable form in
[`README.md`](../README.md#setup).

### Google

Preview builds may bundle the shared Orin OAuth client. For a source or
self-hosted install, create your own desktop OAuth client first:

1. Create or select a Google Cloud project and enable the Gmail, Drive, and
   Calendar APIs.
2. Configure an **External** consent screen in **Testing** and add your Google
   account as a test user.
3. Add only the read scopes listed in [`INTEGRATIONS.md`](../INTEGRATIONS.md):
   `gmail.metadata`, `drive.metadata.readonly`, and
   `calendar.events.readonly`.
4. Create a **Desktop app** OAuth client and save the downloaded client JSON
   outside the repository at `~/.orion/config/google_oauth_client.json` with
   mode `0600`, or point `ORIN_GOOGLE_CLIENT_FILE` at it.

Then, in the wizard, press **Connect** for Gmail, Drive, and Calendar. A browser
opens Google's consent screen; the callback returns to a loopback port on this
machine. Google may show "Google hasn't verified this app" during testing. Use
**Advanced → Continue** only if you added your account to the test-user list.

### Optional Google writes

Writes are off by default and are not needed for the preview read tasks. To
enable one:

1. Add the write scope to the same OAuth consent screen: `gmail.send`,
   `calendar.events`, or `drive.file`.
2. Reconnect that capability in the wizard (`gmail_send`, `calendar_write`, or
   `drive_write`). Read connections do not authorize writes.
3. Tick **Allow prepared actions** next to the connected write source. This
   grants the matching write capability for the owner; the workbench
   **Connections** view shows grants and can revoke them. You can also use
   `POST /policy/grants`. A write still needs an exact, single-use approval
   before it runs.

Writes use deterministic requests, not free-form planner execution. From
Telegram: "create event 'Team sync' tomorrow at 10:00 for 30 minutes", then
"show approvals", "approve 1", "show actions", "run 1". From the API or
workbench, review the exact action before approving it.

### Finish

Press **Complete setup**. Setup is then marked complete, and the service keeps
Telegram polling running if a token is configured. Open the workbench at
`http://127.0.0.1:<port>/` and enter the one-time pairing code printed when the
service started. The browser session uses an HttpOnly cookie and expires after 12
hours or on sign-out.

Fresh preview installs use the configured local owner for both the workbench and
Telegram; the Telegram user ID is only the channel credential. Task/action
history created by a pre-wizard install under the raw Telegram ID is not migrated
automatically. Export or finish that work before completing setup.

## 6. Run a first task

From Telegram, try "what can you do?", "Daily briefing", "show my unread Gmail
inbox", or "recent Drive files".

From the CLI, using the same runtime and database:

```bash
uv run python -m orchestration.interfaces.cli "Daily briefing"
uv run python -m orchestration.interfaces.cli "Summarize my GitHub notifications"
```

From the workbench, create a task and open its result, or inspect usage, model
health, connections, approvals, and schedules. The CLI also supports
`--session NAME` and `--resume TASK_ID`.

A task that pauses on a missing credential or provider failure can be resumed by
ID from the CLI, API, workbench, or Telegram.

## 7. Run it day to day

- **Desktop:** launch **Orin** from the application menu. The launcher starts the
  sidecar, reports the loopback URL, and opens the workbench from its
  **Open workbench** button. Closing the app stops the sidecar.
- **Source install:** keep
  `uv run python -m orchestration.interfaces.service` running.
- **Schedules:** start the local worker in a second terminal so daily and
  one-time jobs dispatch:

  ```bash
  uv run python -m orchestration.autonomy.schedule_worker
  ```

  Use `--once` to dispatch due jobs a single time.

Telegram and schedules stop when the service and worker stop. For continuous
availability, run them on an always-on machine. Do not expose the service to a
network: it binds loopback and the API token is single-owner.

Your data lives in `~/.orion`:

```text
~/.orion/config/settings.toml      non-secret settings (mode 0600)
~/.orion/database/                 SQLite task, policy, action, sync, MCP data
~/.orion/skills/                   exported skill versions
~/.orion/logs/orin.log             redacted rotating log
```

Secrets are in the OS keyring under `orin.runtime` and `orin.google.oauth`, not
in these files. If you use environment overrides, such as
`~/.orion/config/.env`, that file is yours to protect (mode `0600`); environment
values take precedence over the keyring.

## 8. Update

There is no auto-update in the preview. Quit Orin before updating.

Source install:

```bash
git pull
uv sync --locked
cd web && npm ci && npm run build && cd ..
# restart the service or launcher
```

Desktop package: install the new package over the old one, for example
`sudo apt install ./orin_<new-version>.deb`. Data in `~/.orion` is preserved.
Check [`CHANGELOG.md`](../CHANGELOG.md) before upgrading.

Back up first if the release notes mention storage changes:

```bash
mkdir -p ~/orin-backups
uv run python -m orchestration.backup export ~/orin-backups
```

## 9. Uninstall and data deletion

See [Troubleshooting](TROUBLESHOOTING.md#uninstall-and-delete-local-data) for the
exact commands, including removing the OS keyring entries and revoking the
Telegram and Google grants.

## Next

- [Troubleshooting](TROUBLESHOOTING.md) — build, port, keyring, Telegram, Google,
  logs, backup, and uninstall problems.
- [Privacy](PRIVACY.md) — what stays on this machine and what leaves it.
- [`README.md`](../README.md) — environment variables, API routes, and the full
  runtime contract.
- [`desktop/README.md`](../desktop/README.md) — desktop build and preview status.
