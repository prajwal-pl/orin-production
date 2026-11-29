"""Non-blocking Google OAuth setup flows: loopback callback, timeout, cleanup."""

import asyncio
import threading
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from orchestration.integrations import google_oauth


ALL_SCOPES = " ".join(google_oauth.GOOGLE_SCOPES.values())


@pytest.fixture(autouse=True)
def _isolated_flows():
    """Never leak a pending flow or an open loopback server between tests."""
    yield
    with google_oauth._FLOWS_LOCK:
        flows = list(google_oauth._FLOWS.values())
        google_oauth._FLOWS.clear()
    for flow in flows:
        flow.status = "failed"
        flow.finished = time.monotonic()
        flow.done.set()
        flow.closed = True
        try:
            flow.server.server_close()
        except OSError:
            pass


@pytest.fixture
def client_file(monkeypatch, tmp_path):
    path = tmp_path / "client.json"
    path.write_text('{"installed":{"client_id":"client","client_secret":"secret"}}')
    monkeypatch.setenv("ORIN_GOOGLE_CLIENT_FILE", str(path))
    return path


@pytest.fixture
def credentials(monkeypatch):
    store = {}
    monkeypatch.setattr(google_oauth.keyring, "set_password",
                        lambda service, name, value: store.__setitem__((service, name), value))
    monkeypatch.setattr(google_oauth.keyring, "get_password",
                        lambda service, name: store.get((service, name)))
    monkeypatch.setattr(google_oauth.keyring, "delete_password",
                        lambda service, name: store.pop((service, name), None))
    return store


def install_exchange(monkeypatch, *, status=200, token="refresh-token", scope=ALL_SCOPES):
    """Route token exchange to an in-memory transport and record the requests."""
    requests = []

    def respond(request):
        requests.append(request)
        assert request.url == google_oauth.TOKEN_URL
        if status != 200:
            return httpx.Response(status, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"refresh_token": token, "scope": scope})

    original = httpx.AsyncClient
    monkeypatch.setattr(google_oauth.httpx, "AsyncClient",
                        lambda **kwargs: original(transport=httpx.MockTransport(respond), **kwargs))
    return requests


def redirect_uri_from(url: str) -> str:
    return parse_qs(urlsplit(url).query)["redirect_uri"][0]


def callback(redirect_uri: str, **params) -> httpx.Response:
    return httpx.get(redirect_uri, params=params, timeout=5, trust_env=False)


def wait_for_status(state: str, expected: str = "connected", timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        status = google_oauth.connect_status(state)
        if status["status"] == expected:
            return status
        time.sleep(0.02)
    raise AssertionError(f"flow never reached {expected}: {google_oauth.connect_status(state)}")


def test_start_connect_returns_a_pending_flow_immediately(client_file, credentials, monkeypatch):
    install_exchange(monkeypatch)
    started = google_oauth.start_connect("gmail", "alice")

    assert set(started) == {"state", "url", "source", "owner"}
    assert started["source"] == "gmail" and started["owner"] == "alice"
    query = parse_qs(urlsplit(started["url"]).query)
    assert query["state"] == [started["state"]]
    assert query["scope"] == [google_oauth.GOOGLE_SCOPES["gmail"]]
    assert redirect_uri_from(started["url"]).startswith("http://127.0.0.1:")

    # The call returned before any callback arrived and before any token existed.
    status = google_oauth.connect_status(started["state"])
    assert status == {"state": started["state"], "source": "gmail", "owner": "alice",
                      "status": "pending", "error": None}
    assert credentials == {}


def test_loopback_callback_connects_and_stores_the_refresh_token(client_file, credentials, monkeypatch):
    requests = install_exchange(monkeypatch)
    started = google_oauth.start_connect("drive", "alice")
    redirect_uri = redirect_uri_from(started["url"])

    response = callback(redirect_uri, state=started["state"], code="auth-code")
    assert response.status_code == 200

    status = wait_for_status(started["state"])
    assert status["status"] == "connected" and status["error"] is None
    assert credentials[(google_oauth.KEYRING_SERVICE, "alice:drive")] == "refresh-token"
    assert google_oauth.has_refresh_token("alice", "drive")

    form = parse_qs(requests[0].content.decode())
    assert form["code"] == ["auth-code"]
    assert form["code_verifier"] != [""]
    assert form["redirect_uri"] == [redirect_uri]

    # The loopback server is closed once the flow finishes.
    assert google_oauth._FLOWS[started["state"]].server.socket.fileno() == -1


def test_exchange_failure_reports_a_safe_error(client_file, credentials, monkeypatch):
    install_exchange(monkeypatch, status=400)
    started = google_oauth.start_connect("gmail", "alice")
    callback(redirect_uri_from(started["url"]), state=started["state"], code="secret-code")

    status = wait_for_status(started["state"], "failed")
    assert status["error"] == "Google rejected the token exchange (HTTP 400)"
    assert "secret-code" not in status["error"]
    assert "refresh" not in status["error"].lower()
    assert credentials == {}
    assert google_oauth._FLOWS[started["state"]].server.socket.fileno() == -1


def test_missing_scope_marks_the_flow_failed(client_file, credentials, monkeypatch):
    install_exchange(monkeypatch, scope=google_oauth.GOOGLE_SCOPES["calendar"])
    started = google_oauth.start_connect("gmail", "alice")
    callback(redirect_uri_from(started["url"]), state=started["state"], code="auth-code")

    status = wait_for_status(started["state"], "failed")
    assert status["error"] == "Google did not grant the requested scope"
    assert credentials == {}


def test_provider_error_marks_the_flow_failed(client_file, credentials, monkeypatch):
    install_exchange(monkeypatch)
    started = google_oauth.start_connect("gmail", "alice")

    response = callback(redirect_uri_from(started["url"]), state=started["state"],
                        error="access_denied")
    assert response.status_code == 400

    status = wait_for_status(started["state"], "failed")
    assert status["error"] == "Google authorization failed: access_denied"
    assert credentials == {}


def test_wrong_state_is_rejected_and_the_flow_stays_pending(client_file, credentials, monkeypatch):
    install_exchange(monkeypatch)
    started = google_oauth.start_connect("calendar", "alice")

    response = callback(redirect_uri_from(started["url"]), state="not-the-state", code="stolen")
    assert response.status_code == 400
    assert google_oauth.connect_status(started["state"])["status"] == "pending"
    assert credentials == {}


def test_pending_flow_expires_and_closes_its_server(client_file, credentials, monkeypatch):
    monkeypatch.setattr(google_oauth, "FLOW_TIMEOUT_SECONDS", 0.2)
    install_exchange(monkeypatch)
    started = google_oauth.start_connect("gmail", "alice")
    flow = google_oauth._FLOWS[started["state"]]

    time.sleep(0.6)

    # The worker expires the flow without the UI having to poll.
    assert flow.status == "failed" and flow.error_kind == "timeout"
    status = google_oauth.connect_status(started["state"])
    assert status["status"] == "failed"
    assert status["error"] == "Timed out waiting for Google authorization"
    assert flow.server.socket.fileno() == -1
    assert credentials == {}


def test_unknown_state_reads_as_failed():
    status = google_oauth.connect_status("never-issued")
    assert status == {"state": "never-issued", "source": None, "owner": None,
                      "status": "failed", "error": "Unknown or expired authorization"}


def test_start_connect_validates_source_owner_and_client(client_file, monkeypatch, tmp_path):
    with pytest.raises(ValueError):
        google_oauth.start_connect("notion", "alice")
    with pytest.raises(ValueError):
        google_oauth.start_connect("gmail", "")

    missing = tmp_path / "missing.json"
    monkeypatch.setenv("ORIN_GOOGLE_CLIENT_FILE", str(missing))
    with pytest.raises(ValueError, match="missing"):
        google_oauth.start_connect("gmail", "alice")
    assert google_oauth._FLOWS == {}


def test_old_flows_are_purged_once_retained(client_file, credentials, monkeypatch):
    install_exchange(monkeypatch)
    monkeypatch.setattr(google_oauth, "FLOW_RETENTION_SECONDS", 1.0)
    first = google_oauth.start_connect("gmail", "alice")
    callback(redirect_uri_from(first["url"]), state=first["state"], code="auth-code")
    wait_for_status(first["state"])

    time.sleep(1.1)
    google_oauth.start_connect("calendar", "alice")
    assert first["state"] not in google_oauth._FLOWS


def test_concurrent_flows_do_not_share_state(client_file, credentials, monkeypatch):
    monkeypatch.setattr(google_oauth, "FLOW_TIMEOUT_SECONDS", 0.3)
    install_exchange(monkeypatch)
    started, errors = [], []

    def worker():
        try:
            started.append(google_oauth.start_connect("gmail", "alice"))
        except Exception as exc:  # pragma: no cover - surfaced below
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors
    assert len({item["state"] for item in started}) == 6
    time.sleep(0.5)
    for item in started:
        assert google_oauth.connect_status(item["state"])["status"] == "failed"


@pytest.mark.asyncio
async def test_connect_still_blocks_until_the_callback(client_file, credentials, monkeypatch, capsys):
    install_exchange(monkeypatch)
    task = asyncio.create_task(google_oauth.connect("gmail", "alice"))
    for _ in range(250):
        if google_oauth._FLOWS:
            break
        await asyncio.sleep(0.02)
    flow = next(iter(google_oauth._FLOWS.values()))
    assert not task.done()
    assert flow.url in capsys.readouterr().out

    callback(flow.redirect_uri, state=flow.state, code="auth-code")
    await asyncio.wait_for(task, timeout=5)
    assert credentials[(google_oauth.KEYRING_SERVICE, "alice:gmail")] == "refresh-token"


@pytest.mark.asyncio
async def test_connect_raises_timeout_without_a_callback(client_file, credentials, monkeypatch):
    monkeypatch.setattr(google_oauth, "FLOW_TIMEOUT_SECONDS", 0.2)
    with pytest.raises(TimeoutError):
        await google_oauth.connect("gmail", "alice")
