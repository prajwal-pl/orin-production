"""Desktop Google OAuth for Orin's owner-scoped read and write capabilities."""

import argparse
import asyncio
import base64
import hashlib
import json
import os
import secrets
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
import keyring

from orchestration.config import load_environment
from orchestration.core.context import redact_text


AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
KEYRING_SERVICE = "orin.google.oauth"
GOOGLE_SCOPES = {
    "gmail": "https://www.googleapis.com/auth/gmail.metadata",
    "drive": "https://www.googleapis.com/auth/drive.metadata.readonly",
    "calendar": "https://www.googleapis.com/auth/calendar.events.readonly",
    "gmail_send": "https://www.googleapis.com/auth/gmail.send",
    "calendar_write": "https://www.googleapis.com/auth/calendar.events",
    "drive_write": "https://www.googleapis.com/auth/drive.file",
}
# A pending setup-UI authorization expires after this many seconds.
FLOW_TIMEOUT_SECONDS = 180.0
# Finished or expired flows stay inspectable for a while so the setup UI can
# read the final status, then they are dropped from the registry.
FLOW_RETENTION_SECONDS = 600.0


def _frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundled_client_file() -> Path:
    """The shared preview client embedded in a packaged sidecar."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    return base / "google_oauth_client.json"


def client_file() -> Path:
    """Resolve an explicit client, the user override, or the bundled preview client.

    An explicit path is authoritative even when missing so tests and operators
    can deliberately disable Google integration. Source installs keep the
    historic user-config path; frozen installs fall back to the bundled client.
    """
    explicit = os.getenv("ORIN_GOOGLE_CLIENT_FILE", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    user = Path("~/.orion/config/google_oauth_client.json").expanduser()
    if user.is_file() or not _frozen():
        return user
    return bundled_client_file()


def load_client() -> dict[str, str]:
    path = client_file()
    if not path.is_file():
        raise ValueError(f"Google OAuth client JSON is missing at {path}")
    data = json.loads(path.read_text())
    installed = data.get("installed")
    if not isinstance(installed, dict) or not installed.get("client_id") or not installed.get("client_secret"):
        raise ValueError("Expected a Google desktop OAuth client JSON file")
    return {"client_id": installed["client_id"], "client_secret": installed["client_secret"]}


def credential_name(owner: str, source: str) -> str:
    if source not in GOOGLE_SCOPES or not owner:
        raise ValueError("Unknown Google source or owner")
    return f"{owner}:{source}"


def has_refresh_token(owner: str, source: str) -> bool:
    if not client_file().is_file():
        return False
    try:
        return bool(keyring.get_password(KEYRING_SERVICE, credential_name(owner, source)))
    except keyring.errors.KeyringError:
        return False


def store_refresh_token(owner: str, source: str, token: str) -> None:
    if not token:
        raise ValueError("Google did not issue a refresh token")
    keyring.set_password(KEYRING_SERVICE, credential_name(owner, source), token)


def authorization_url(client_id: str, source: str, redirect_uri: str, state: str,
                      verifier: str) -> str:
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return AUTH_URL + "?" + urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": GOOGLE_SCOPES[source],
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })


async def exchange_code(client: dict[str, str], code: str, redirect_uri: str,
                        verifier: str, source: str) -> str:
    async with httpx.AsyncClient(timeout=15, follow_redirects=False) as http:
        response = await http.post(TOKEN_URL, data={
            "client_id": client["client_id"], "client_secret": client["client_secret"],
            "code": code, "code_verifier": verifier, "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        })
    response.raise_for_status()
    payload = response.json()
    if GOOGLE_SCOPES[source] not in payload.get("scope", "").split():
        raise ValueError("Google did not grant the requested scope")
    token = payload.get("refresh_token")
    if not token:
        raise ValueError("Google did not issue a refresh token")
    return token


async def refreshed_access_token(owner: str, source: str) -> str:
    refresh_token = keyring.get_password(KEYRING_SERVICE, credential_name(owner, source))
    if not refresh_token:
        raise ValueError(f"{source} is not connected")
    client = load_client()
    async with httpx.AsyncClient(timeout=15, follow_redirects=False) as http:
        response = await http.post(TOKEN_URL, data={
            "client_id": client["client_id"], "client_secret": client["client_secret"],
            "refresh_token": refresh_token, "grant_type": "refresh_token",
        })
    response.raise_for_status()
    token = response.json().get("access_token")
    if not token:
        raise ValueError("Google refresh response had no access token")
    return token


async def disconnect(owner: str, source: str, revoke_google: bool = False) -> None:
    name = credential_name(owner, source)
    token = keyring.get_password(KEYRING_SERVICE, name)
    if not token:
        return
    if revoke_google:
        # Google revocation invalidates all scopes granted to this project for
        # this account, so clear every locally stored source after success.
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as http:
            response = await http.post(REVOKE_URL, data={"token": token})
        response.raise_for_status()
        sources = GOOGLE_SCOPES
    else:
        sources = (source,)
    for item in sources:
        item_name = credential_name(owner, item)
        if keyring.get_password(KEYRING_SERVICE, item_name):
            keyring.delete_password(KEYRING_SERVICE, item_name)


def _receive_code(expected_state: str) -> tuple[str, dict[str, str], HTTPServer]:
    result: dict[str, str] = {}

    class Callback(BaseHTTPRequestHandler):
        def do_GET(self):
            callback = urlsplit(self.path)
            if callback.path != "/callback":
                self.send_error(404)
                return
            query = parse_qs(callback.query)
            if query.get("state", [""])[0] != expected_state:
                self.send_error(400, "OAuth state mismatch")
                return
            result["code"] = query.get("code", [""])[0]
            result["error"] = query.get("error", [""])[0]
            self.send_response(200 if result["code"] else 400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"Orin received Google's response. You can close this tab.")

        def log_message(self, _format, *_args):
            pass  # Never log the authorization code or callback query.

    server = HTTPServer(("127.0.0.1", 0), Callback)
    server.timeout = 180
    redirect_uri = f"http://127.0.0.1:{server.server_port}/callback"
    return redirect_uri, result, server


@dataclass
class _PendingFlow:
    """One in-flight authorization started by the setup UI."""

    state: str
    source: str
    owner: str
    verifier: str
    redirect_uri: str
    client: dict[str, str]
    result: dict[str, str]
    server: HTTPServer
    url: str = ""
    created: float = field(default_factory=time.monotonic)
    status: str = "pending"
    error: str | None = None
    error_kind: str | None = None
    finished: float | None = None
    closed: bool = False
    done: threading.Event = field(default_factory=threading.Event)


_FLOWS: dict[str, _PendingFlow] = {}
_FLOWS_LOCK = threading.Lock()


def _purge_flows(now: float) -> None:
    """Drop stale flows. Caller holds ``_FLOWS_LOCK``."""
    for state, flow in list(_FLOWS.items()):
        if flow.finished is None:
            continue
        if now - flow.finished > FLOW_RETENTION_SECONDS:
            del _FLOWS[state]


def _finish(flow: _PendingFlow, status: str, error: str | None = None,
            kind: str | None = None) -> None:
    """Record a terminal status once; later callers are ignored."""
    with _FLOWS_LOCK:
        if flow.status == "pending":
            flow.status = status
            flow.error = error
            flow.error_kind = kind
            flow.finished = time.monotonic()
    flow.done.set()


def _close_server(flow: _PendingFlow) -> None:
    with _FLOWS_LOCK:
        if flow.closed:
            return
        flow.closed = True
    try:
        flow.server.server_close()
    except OSError:
        pass


def _safe_error(exc: BaseException) -> str:
    """A short status message that never carries codes, tokens, or URLs."""
    if isinstance(exc, httpx.HTTPStatusError):
        return f"Google rejected the token exchange (HTTP {exc.response.status_code})"
    if isinstance(exc, httpx.HTTPError):
        return "Could not reach Google to finish authorization"
    if isinstance(exc, ValueError):
        return redact_text(str(exc))
    return f"Authorization did not complete ({type(exc).__name__})"


def _await_callback(flow: _PendingFlow) -> None:
    """Serve the loopback callback until it arrives or the flow expires."""
    while not flow.closed and time.monotonic() - flow.created < FLOW_TIMEOUT_SECONDS:
        remaining = FLOW_TIMEOUT_SECONDS - (time.monotonic() - flow.created)
        flow.server.timeout = max(0.05, min(1.0, remaining))
        try:
            flow.server.handle_request()
        except (OSError, ValueError):
            return
        if flow.result.get("code") or flow.result.get("error"):
            return


def _run_flow(flow: _PendingFlow) -> None:
    try:
        _await_callback(flow)
        if flow.result.get("error"):
            reason = redact_text(flow.result["error"])
            _finish(flow, "failed", f"Google authorization failed: {reason}", "denied")
            return
        if not flow.result.get("code"):
            _finish(flow, "failed", "Timed out waiting for Google authorization", "timeout")
            return
        token = asyncio.run(exchange_code(flow.client, flow.result["code"],
                                          flow.redirect_uri, flow.verifier, flow.source))
        store_refresh_token(flow.owner, flow.source, token)
        _finish(flow, "connected")
    except BaseException as exc:  # noqa: BLE001 - the flow must never crash a thread silently
        _finish(flow, "failed", _safe_error(exc), "error")
    finally:
        _close_server(flow)


def _start_flow(source: str, owner: str) -> _PendingFlow:
    """Validate configuration, open the loopback server, and start its thread."""
    credential_name(owner, source)
    client = load_client()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    redirect_uri, result, server = _receive_code(state)
    flow = _PendingFlow(
        state=state, source=source, owner=owner, verifier=verifier,
        redirect_uri=redirect_uri, client=client, result=result, server=server,
        url=authorization_url(client["client_id"], source, redirect_uri, state, verifier),
    )
    with _FLOWS_LOCK:
        _purge_flows(time.monotonic())
        _FLOWS[state] = flow
    thread = threading.Thread(target=_run_flow, args=(flow,),
                              name=f"orin-google-oauth-{source}", daemon=True)
    thread.start()
    return flow


def start_connect(source: str, owner: str) -> dict:
    """Begin a Google authorization without blocking; return the consent URL.

    The loopback callback server runs in a background thread and the result is
    read with :func:`connect_status`.
    """
    flow = _start_flow(source, owner)
    return {"state": flow.state, "url": flow.url, "source": source, "owner": owner}


def connect_status(state: str) -> dict:
    """Report one pending flow; unknown or purged states read as failed."""
    now = time.monotonic()
    with _FLOWS_LOCK:
        _purge_flows(now)
        flow = _FLOWS.get(state)
        if flow is None:
            return {"state": state, "source": None, "owner": None,
                    "status": "failed", "error": "Unknown or expired authorization"}
        if flow.status == "pending" and now - flow.created >= FLOW_TIMEOUT_SECONDS:
            flow.status = "failed"
            flow.error = "Timed out waiting for Google authorization"
            flow.error_kind = "timeout"
            flow.finished = now
            flow.done.set()
        snapshot = {"state": flow.state, "source": flow.source, "owner": flow.owner,
                    "status": flow.status, "error": flow.error}
    if snapshot["status"] != "pending":
        _close_server(flow)
    return snapshot


async def connect(source: str, owner: str, open_browser: bool = False) -> None:
    """Connect a source interactively: start the flow and wait for the callback."""
    flow = _start_flow(source, owner)
    print(f"Open this URL to authorize {source} for {owner}:\n{flow.url}", flush=True)
    if open_browser:
        webbrowser.open(flow.url)
    await asyncio.to_thread(flow.done.wait)
    status = connect_status(flow.state)
    if status["status"] == "connected":
        print(f"Connected {source} for {owner}; refresh token stored in the OS credential store.")
        return
    if flow.error_kind == "timeout":
        raise TimeoutError("No valid Google OAuth callback received")
    raise RuntimeError(status["error"] or "Google authorization failed")


def main() -> None:
    load_environment()
    parser = argparse.ArgumentParser(description="Connect a Google capability to Orin")
    parser.add_argument("source", choices=GOOGLE_SCOPES)
    parser.add_argument("--owner", default=os.getenv("ORIN_CLI_USER", "local"))
    parser.add_argument("--open-browser", action="store_true")
    parser.add_argument("--disconnect", action="store_true", help="Remove this source's local credential")
    parser.add_argument("--revoke-google", action="store_true",
                        help="Revoke this Google grant; Google invalidates all Orin scopes for the account")
    args = parser.parse_args()
    if args.revoke_google and not args.disconnect:
        parser.error("--revoke-google requires --disconnect")
    if args.disconnect:
        asyncio.run(disconnect(args.owner, args.source, args.revoke_google))
        print(f"Disconnected {args.source} for {args.owner}.")
    else:
        asyncio.run(connect(args.source, args.owner, args.open_browser))


if __name__ == "__main__":
    main()
