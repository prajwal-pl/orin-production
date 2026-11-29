"""First-run setup API: token gate, model/Telegram/Google setup, completion."""

import os
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from orchestration import settings as runtime_settings
from orchestration.integrations import google_oauth
from orchestration.interfaces import api, setup_validation


class FakeKeyring:
    def __init__(self):
        self.values = {}

    def get_password(self, service, name):
        return self.values.get((service, name))

    def set_password(self, service, name, value):
        self.values[(service, name)] = value

    def delete_password(self, service, name):
        self.values.pop((service, name), None)


@pytest.fixture
def setup_env(tmp_path, monkeypatch):
    keys = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_ALLOWED_USER_IDS", "OPENROUTER_API_KEY",
            "ORIN_MODEL", "ORIN_FALLBACK_MODEL", "OLLAMA_HOST", "ORIN_API_USER",
            "ORIN_GOOGLE_CLIENT_FILE")
    original = {key: os.environ.get(key) for key in keys}
    monkeypatch.setenv("ORIN_SETUP_TOKEN", "setup-test-token")
    monkeypatch.setenv("ORIN_SETUP_OPEN_BROWSER", "0")
    monkeypatch.setenv("ORIN_SETTINGS_PATH", str(tmp_path / "settings.toml"))
    monkeypatch.setenv("HOME", str(tmp_path))
    fake = FakeKeyring()
    monkeypatch.setattr(runtime_settings, "_keyring", lambda: fake)
    monkeypatch.setattr(google_oauth, "client_file", lambda: tmp_path / "client.json")
    monkeypatch.setattr(google_oauth, "has_refresh_token", lambda owner, source: False)
    for key in keys:
        monkeypatch.delenv(key, raising=False)
    try:
        yield tmp_path
    finally:
        for key, value in original.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


HEADERS = {"X-Orin-Setup": "setup-test-token"}


def test_setup_page_and_token_gate(setup_env):
    client = TestClient(api.app)
    assert client.get("/setup").status_code == 200
    assert "Set up Orin" in client.get("/setup").text
    assert client.get("/setup/status").status_code == 403
    assert client.get("/setup/status", headers={"X-Orin-Setup": "wrong"}).status_code == 403
    status = client.get("/setup/status", headers=HEADERS)
    assert status.status_code == 200
    assert status.json()["completed"] is False


def test_setup_model_telegram_google_and_complete(setup_env, monkeypatch):
    monkeypatch.setattr(setup_validation, "validate_openrouter",
                        AsyncMock(return_value={"ok": True, "models": 3, "error": None}))
    monkeypatch.setattr(setup_validation, "validate_telegram_token",
                        AsyncMock(return_value={"ok": True, "username": "orin_test_bot", "error": None}))
    monkeypatch.setattr(setup_validation, "capture_telegram_owner",
                        AsyncMock(return_value={"ok": True, "user_id": 12345,
                                                "username": "tester", "error": None}))
    monkeypatch.setattr(google_oauth, "start_connect",
                        lambda source, owner: {"state": "state-1", "source": source,
                                               "owner": owner, "url": "https://example.test/auth"})
    monkeypatch.setattr(google_oauth, "connect_status",
                        lambda state: {"state": state, "source": "gmail", "owner": "local",
                                       "status": "connected", "error": None})
    client = TestClient(api.app)

    validation = client.post("/setup/model/validate", headers=HEADERS, json={
        "provider": "openrouter", "api_key": "sk-or-test", "model": "test/model"})
    assert validation.status_code == 200 and validation.json()["ok"] is True

    model = client.post("/setup/model", headers=HEADERS, json={
        "provider": "openrouter", "api_key": "sk-or-test",
        "model": "test/model", "fallback_model": ""})
    assert model.status_code == 200
    assert model.json()["model"] == "openrouter:test/model"
    assert os.environ["ORIN_MODEL"] == "openrouter:test/model"

    token = client.post("/setup/telegram/token", headers=HEADERS,
                        json={"token": "123:ABC"})
    assert token.status_code == 200
    assert token.json()["username"] == "orin_test_bot"

    owner = client.post("/setup/telegram/owner", headers=HEADERS,
                        json={"timeout_seconds": 30})
    assert owner.status_code == 200
    assert owner.json()["owner_id"] == "12345"

    connect = client.post("/setup/google/connect", headers=HEADERS,
                          json={"source": "gmail"})
    assert connect.status_code == 200
    assert connect.json()["url"].startswith("https://example.test")
    state = client.get("/setup/google/status?state=state-1", headers=HEADERS)
    assert state.status_code == 200 and state.json()["status"] == "connected"

    complete = client.post("/setup/complete", headers=HEADERS, json={})
    assert complete.status_code == 200
    assert complete.json()["completed"] is True
    assert runtime_settings.load_settings().setup_completed is True
    assert client.get("/setup/status", headers=HEADERS).json()["completed"] is True


def test_setup_rejects_invalid_input(setup_env, monkeypatch):
    monkeypatch.setattr(setup_validation, "validate_openrouter",
                        AsyncMock(return_value={"ok": False, "models": None,
                                                "error": "invalid key"}))
    monkeypatch.setattr(setup_validation, "validate_telegram_token",
                        AsyncMock(return_value={"ok": False, "username": "",
                                                "error": "invalid token"}))
    client = TestClient(api.app)
    assert client.post("/setup/model", headers=HEADERS, json={
        "provider": "openrouter", "api_key": "bad", "model": "x"}).status_code == 400
    assert client.post("/setup/telegram/token", headers=HEADERS,
                       json={"token": "bad"}).status_code == 400
    assert client.post("/setup/telegram/owner", headers=HEADERS,
                       json={"timeout_seconds": 5}).status_code == 400
    assert client.post("/setup/google/connect", headers=HEADERS,
                       json={"source": "unknown"}).status_code == 400
