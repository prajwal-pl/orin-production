"""Credential-free tests for the embeddable Telegram supervisor."""

import json
from types import SimpleNamespace

import pytest

from orchestration.interfaces.telegram import supervisor


class FakeUpdater:
    def __init__(self, fail_polling: bool = False):
        self.running = False
        self.fail_polling = fail_polling
        self.start_calls = 0
        self.stop_calls = 0

    async def start_polling(self):
        self.start_calls += 1
        if self.fail_polling:
            raise RuntimeError("polling failed")
        self.running = True

    async def stop(self):
        self.stop_calls += 1
        if not self.running:
            raise RuntimeError("This Updater is not running!")
        self.running = False


class FakeApplication:
    def __init__(
        self,
        username: str | None = "orin_test_bot",
        fail_initialize: str | None = None,
        fail_polling: bool = False,
    ):
        self.bot = SimpleNamespace(username=username)
        self.updater = FakeUpdater(fail_polling=fail_polling)
        self.running = False
        self.initialized = False
        self.initialize_calls = 0
        self.start_calls = 0
        self.stop_calls = 0
        self.shutdown_calls = 0
        self.fail_initialize = fail_initialize

    async def initialize(self):
        self.initialize_calls += 1
        if self.fail_initialize:
            raise RuntimeError(self.fail_initialize)
        self.initialized = True

    async def start(self):
        self.start_calls += 1
        self.running = True

    async def stop(self):
        self.stop_calls += 1
        self.running = False

    async def shutdown(self):
        self.shutdown_calls += 1
        self.initialized = False


@pytest.fixture(autouse=True)
def no_token_environment(monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)


@pytest.fixture
def built(monkeypatch):
    calls: list[tuple[str, FakeApplication]] = []

    def install(**options):
        def fake_build(token: str) -> FakeApplication:
            application = FakeApplication(**options)
            calls.append((token, application))
            return application

        monkeypatch.setattr(supervisor, "build_application", fake_build)
        return calls

    return install


def _instance() -> supervisor.TelegramSupervisor:
    return supervisor.TelegramSupervisor()


@pytest.mark.asyncio
async def test_missing_token_is_not_configured(built):
    calls = built()
    service = _instance()
    await service.start()
    assert calls == []
    assert service.status() == {
        "configured": False,
        "running": False,
        "username": "",
        "error": None,
    }


@pytest.mark.asyncio
async def test_start_reads_token_from_environment(built, monkeypatch):
    calls = built()
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:ABC")
    service = _instance()
    await service.start()
    assert calls[0][0] == "123:ABC"
    assert service.status()["running"] is True
    assert service.status()["username"] == "orin_test_bot"
    assert service.status()["error"] is None
    await service.stop()


@pytest.mark.asyncio
async def test_start_and_stop_are_idempotent(built):
    calls = built()
    service = _instance()
    service.set_token("123:ABC")
    await service.start()
    await service.start()
    assert len(calls) == 1
    application = calls[0][1]
    assert application.initialize_calls == 1
    assert application.start_calls == 1
    assert application.updater.start_calls == 1

    await service.stop()
    await service.stop()
    assert application.updater.stop_calls == 1
    assert application.stop_calls == 1
    assert application.shutdown_calls == 1
    assert service.status()["running"] is False


@pytest.mark.asyncio
async def test_stop_without_start_is_safe():
    service = _instance()
    await service.stop()
    assert service.status()["running"] is False
    assert service.status()["error"] is None


@pytest.mark.asyncio
async def test_initialize_error_is_captured_and_cleaned_up(built):
    calls = built(fail_initialize="telegram is unreachable")
    service = _instance()
    service.set_token("123:ABC")
    await service.start()
    application = calls[0][1]
    status = service.status()
    assert status["configured"] is True
    assert status["running"] is False
    assert "telegram is unreachable" in status["error"]
    assert application.start_calls == 0
    assert application.shutdown_calls == 1

    # A later stop is still safe after a failed start.
    await service.stop()
    assert service.status()["running"] is False


@pytest.mark.asyncio
async def test_polling_error_stops_the_application(built):
    calls = built(fail_polling=True)
    service = _instance()
    service.set_token("123:ABC")
    await service.start()
    application = calls[0][1]
    status = service.status()
    assert status["running"] is False
    assert "polling failed" in status["error"]
    assert application.running is False
    assert application.stop_calls == 1
    assert application.shutdown_calls == 1


@pytest.mark.asyncio
async def test_token_is_never_exposed_in_status(built):
    calls = built(fail_initialize="Invalid token 123:SECRET rejected")
    service = _instance()
    service.set_token("123:SECRET")
    await service.start()
    status = service.status()
    assert calls[0][0] == "123:SECRET"
    assert "123:SECRET" not in json.dumps(status)
    assert status["error"] is not None


@pytest.mark.asyncio
async def test_set_token_overrides_environment_for_next_start(monkeypatch, built):
    calls = built()
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "env:TOKEN")
    service = _instance()
    service.set_token("explicit:TOKEN")
    assert service.status()["configured"] is True
    await service.start()
    assert calls[0][0] == "explicit:TOKEN"
    service.set_token("other:TOKEN")
    assert service.status()["username"] == ""
    await service.stop()


@pytest.mark.asyncio
async def test_status_shape_is_stable():
    assert set(_instance().status()) == {"configured", "running", "username", "error"}
