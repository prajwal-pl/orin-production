# Orin troubleshooting

Problems below refer to the 0.1.0 technical preview. Orin binds only to
`127.0.0.1`; there is no remote access to debug.

Useful first commands:

```bash
uv run python -m orchestration.diagnostics
tail -n 100 ~/.orion/logs/orin.log
```

`diagnostics` prints a redacted JSON report: version, OS and Python, data paths,
database schema versions, whether settings/Telegram/Google/model configuration is
present (booleans, not values), and the last 40 redacted log lines. It contains no
tokens, message bodies, or HTTP headers. Attach it to a bug report instead of a
full log or database.

## The control center is not built

Symptom: starting the service or `control_center` exits with

```text
error: Control center is not built; run `npm install && npm run build` in web/
```

or the browser shows a 404 at `/` while `/health` works.

The Python server serves a static Next.js export from `web/out`. Build it once:

```bash
cd web
npm ci
npm run build
cd ..
```

Requirements: Node.js 22 and npm. If `npm ci` fails because the lockfile and
`package.json` disagree, do not edit the lockfile by hand; reinstall from a clean
checkout. After rebuilding, restart the service so it picks up new assets. The
desktop package already ships the export; this only affects source installs.

## Setup page says it is missing its local setup token

The `/setup` API is protected by a one-time `ORIN_SETUP_TOKEN`. Opening
`http://127.0.0.1:8000/setup` without the token shows "This setup page is missing
its local setup token"; that is expected.

For a source install, start the service with a token and open the URL that
includes it as a fragment:

```bash
export ORIN_SETUP_TOKEN="$(uv run python -c 'import secrets; print(secrets.token_urlsafe(24))')"
uv run python -m orchestration.interfaces.service
echo "http://127.0.0.1:8000/setup#token=$ORIN_SETUP_TOKEN"
```

The desktop launcher generates its own token and opens this URL from the
**Finish setup** button. Do not share the token; it grants local setup access.

## Port already in use

Symptom: `[Errno 98] Address already in use`, or the browser cannot connect.

The default port is `8000`. Choose another one:

```bash
uv run python -m orchestration.interfaces.service --port 8100
# or
ORIN_WEB_PORT=8100 uv run python -m orchestration.interfaces.service
```

Find what holds the port:

```bash
ss -ltnp 'sport = :8000'
# or
lsof -i :8000
```

A stale Orin process is the usual cause after a crash. Stop it before restarting,
otherwise two processes also fight over Telegram polling. The desktop launcher
picks a free port automatically, so a conflict there usually means a stale
sidecar; quit the app and check for a leftover `orin-runtime` process.

Only one process should own `~/.orion/database/orin.db`. Multiple readers are
fine because SQLite uses WAL, but do not run two services or two Telegram pollers
against the same install.

## Keyring / Secret Service is unavailable

Orin stores `telegram_bot_token` and `openrouter_api_key` in the OS keyring under
the `orin.runtime` service, and Google refresh tokens under `orin.google.oauth`.
On Linux this uses Secret Service (GNOME Keyring, KWallet, or KeePassXC). In a
headless session, over SSH, or in a container there may be no unlocked keyring.

Symptoms:

- The wizard says a key was saved, but the model or bot is unconfigured after a
  restart.
- Google connect succeeds, but the next read asks you to reconnect immediately.
- A warning about the keyring backend in the log.

Fixes:

1. Log in to a desktop session and unlock the keyring.
2. Install/start a Secret Service provider, for example `gnome-keyring` or
   `kwalletmanager`, and unlock the collection.
3. Or bypass the keyring with environment variables. Environment values always
   win over stored secrets:

   ```bash
   export TELEGRAM_BOT_TOKEN="123456:ABC..."
   export OPENROUTER_API_KEY="sk-or-..."
   ```

   Put them in `~/.orion/config/.env` (mode `0600`) for a packaged desktop app,
   which does not start in the repository directory.

Keyring errors are intentionally swallowed so the runtime still starts. That
means a broken keyring degrades persistence instead of crashing; it does not
mean the secret was stored. Secrets are never written to `settings.toml`, logs,
diagnostics, or backups.

## Telegram polling conflict (409) or webhook errors

Symptom: the bot is silent and the log/health status contains
`Conflict: terminated by other getUpdates request`, or Telegram returns
`409 Conflict`.

Only one process may poll a bot token with `getUpdates`. Common causes:

- Both `uv run main.py` and the local service are running with the same token.
- An old service, container, or second copy of Orin is still polling.
- A webhook was configured for the bot, which disables `getUpdates`.

Check and clear a webhook (do not paste the token into a shared terminal log or
issue tracker):

```bash
curl "https://api.telegram.org/bot<TOKEN>/getWebhookInfo"
curl -X POST "https://api.telegram.org/bot<TOKEN>/deleteWebhook"
```

Stop every other Orin process that uses the token, then restart the service. The
Telegram supervisor reports failures in `GET /health` and in the launcher
instead of taking the web UI down.

Other Telegram errors:

- `401 Unauthorized` from `getMe`: the token was revoked or mistyped. Create or
  copy a new token from [@BotFather](https://t.me/BotFather) and enter it in the
  wizard.
- The bot replies "not authorized": the sender's numeric ID is not the configured
  owner. Re-run `/start` capture in the wizard or update the owner ID.
- The bot is configured but not running: it runs inside the local service and is
  (re)started when you complete setup. Check that the service is alive and that a
  token is configured.

## Google shows an unverified-app warning

Symptom: consent shows **"Google hasn't verified this app"**, or consent is
blocked with **"Access blocked: Orin has not completed the Google verification
process"**.

This is expected during External **Testing**. Orin is not published or verified
by Google in the preview. The test-user list is the access boundary:

1. In Google Cloud Console → **APIs & Services → OAuth consent screen** (Google
   Auth Platform), confirm the app is in **Testing**.
2. Add the Google account you are signing in with under **Test users**. The limit
   is 100 users for a testing app.
3. Retry the connection. On the warning screen choose **Advanced → Continue**
   (wording varies) only for an account you added.
4. If access is blocked, the account is not a test user, the app is not in
   Testing, or the OAuth client does not match the one bundled in the build.

Do not switch the app to production or publish it for the preview; that requires
Google verification for the scopes Orin uses.

## Google tokens expired after seven days

Symptom: Gmail, Drive, or Calendar reads pause with an OAuth error such as
`invalid_grant` ("Token has been expired or revoked"), typically after about a
week. The workbench does not display a verified expiry time, so the provider
error is the signal.

Google External Testing refresh tokens expire after **seven days**. This is a
Google policy for testing apps, not an Orin bug. Reconnect each affected source:

- **Wizard:** open `/setup` and press **Reconnect** for `gmail`, `drive`, or
  `calendar`. Write scopes (`gmail_send`, `calendar_write`, `drive_write`) are
  separate connections and may need their own reconnect.
- **CLI:**

  ```bash
  uv run python -m orchestration.integrations.google_oauth gmail
  uv run python -m orchestration.integrations.google_oauth drive
  uv run python -m orchestration.integrations.google_oauth calendar
  ```

  Add `--open-browser` to open the consent URL automatically.

A reconnect updates the OS keyring credential used by the local owner. The
Telegram owner uses the same local install; if both owners were configured, check
the owner label in the workbench **Connections** view. A pending task that failed
on an expired token can be resumed after reconnecting.

## Bundled Google client is missing or invalid

Symptom: during the desktop build you see

```text
No Google OAuth client bundled. Set ORIN_GOOGLE_CLIENT_FILE or place
google_oauth_client.json in ~/.orion/config before building.
```

or the setup page says **"No Google OAuth client is available"** and Connect
buttons are disabled.

The desktop build copies a client JSON into the frozen sidecar at build time; it
is never committed. To fix a source or preview build:

1. Place a **Desktop app** OAuth client JSON at
   `~/.orion/config/google_oauth_client.json` (mode `0600`), or set
   `ORIN_GOOGLE_CLIENT_FILE` to its absolute path **before** `npm run build` or
   `npm run sidecar`.
2. Rebuild the sidecar/package. The warning is expected in CI, where no client
   secret is provided; those builds run without bundled Google access.
3. At runtime, `ORIN_GOOGLE_CLIENT_FILE` still overrides the bundled client, so a
   user can point an installed build at their own client JSON.

Related OAuth errors:

- `redirect_uri_mismatch`: the client is not a **Desktop app** client. Create the
  right client type and rebuild or reconnect.
- `invalid_client`: the client JSON was rotated/deleted in Google Cloud, or the
  embedded secret no longer matches. Rebuild with the current JSON or set the
  runtime override.
- `access_denied`: consent was cancelled, or the account is missing from the
  test-user list.
- Missing API: enable Gmail, Drive, and Calendar in the Google Cloud project used
  by the client.

## Logs and diagnostics

- Log file: `~/.orion/logs/orin.log`, rotating at 5 MB with three backups
  (`orin.log.1` … `orin.log.3`).
- Logs are redacted for tokens, API keys, OAuth codes, refresh tokens, and
  authorization headers. Message bodies and request contents are not logged.
- The desktop sidecar writes to the same log; launcher failures are shown in the
  launcher and here.
- Diagnostics (manual, redacted, printed to stdout):

  ```bash
  uv run python -m orchestration.diagnostics
  # save it for a report
  uv run python -m orchestration.diagnostics > orin-diagnostics.json
  ```

- Nothing is uploaded automatically. Redact local paths and account labels before
  posting a report publicly.

## Backup and restore

Backups include the main SQLite database and its companion databases
(checkpoints, policy, actions, schedules, sync, MCP), exported skills, artifacts,
and non-secret `settings.toml`. They exclude keyring secrets and logs. The
archive is a zip with a versioned manifest.

```bash
# export; an existing directory gets orin-backup-<timestamp>.zip,
# any other path gets .zip appended
mkdir -p ~/orin-backups
uv run python -m orchestration.backup export ~/orin-backups

# restore into the default Orin home (~/.orion), overwriting after a safety copy
uv run python -m orchestration.backup restore ~/orin-backups/orin-backup-<timestamp>.zip --force

# inspect an archive in an empty directory, or restore to another home
uv run python -m orchestration.backup restore ARCHIVE --destination /tmp/orin-restore
```

Without `--force`, restore refuses a destination that already has files. With
`--force`, it first writes a safety archive beside the destination. Restore also
rejects archive paths that would escape the destination. Stop the service before
restoring; do not copy SQLite files by hand while Orin is writing (include the
`-wal` sidecar if you must).

After restoring, re-enter the Telegram token and model key, or set the
environment variables, because secrets are not in the archive. Reconnect Google
sources; Google refresh tokens are also excluded.

## Uninstall and delete local data

Quit the desktop app or stop the service first.

**Linux desktop package:**

```bash
sudo apt remove orin          # replace with the installed package name if different
```

**Source install:** remove the checkout and its environment:

```bash
rm -rf /path/to/orin
```

Then delete the local data and secrets:

1. Delete `~/.orion` (databases, skills, artifacts, settings, and logs). This is
   the complete local application data directory.
2. Delete keyring entries:
   - Linux: use **Passwords and Keys** (seahorse) or `secret-tool` and remove
     entries for the `orin.runtime` and `orin.google.oauth` services.
   - macOS: **Keychain Access**, search `orin`.
   - Windows: **Credential Manager**, remove `orin.runtime` / `orin.google.oauth`
     entries.
3. Revoke Google access. Before deleting `~/.orion`, this is the cleanest path:

   ```bash
   uv run python -m orchestration.integrations.google_oauth \
     gmail --disconnect --revoke-google
   ```

   Or remove Orin from <https://myaccount.google.com/permissions>. Google
   revocation applies to the whole OAuth project, so it clears all Orin Google
   source credentials for that account.
4. Revoke the Telegram bot in [@BotFather](https://t.me/BotFather) with
   `/revoke` or `/deletebot`. Otherwise a copy of the token could still receive
   updates.
5. If you used a personal OpenRouter key, rotate it at
   <https://openrouter.ai/keys>.

Deleting `~/.orion` while keeping the keyring entries leaves credentials behind;
deleting keyring entries while keeping `~/.orion` leaves task history behind. Do
both for a complete removal.
