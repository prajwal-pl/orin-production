"""The Telegram user is a channel credential; the local owner owns the data."""

from orchestration import settings as runtime_settings
from orchestration.interfaces.telegram.bot import runtime_owner


def test_legacy_install_uses_telegram_id_when_setup_is_incomplete(monkeypatch):
    monkeypatch.delenv("ORIN_API_USER", raising=False)
    assert runtime_owner(1715011409) == "1715011409"


def test_configured_owner_wins(monkeypatch):
    monkeypatch.setenv("ORIN_API_USER", "alice")
    assert runtime_owner(1715011409) == "alice"


def test_completed_setup_uses_local_owner(monkeypatch):
    monkeypatch.delenv("ORIN_API_USER", raising=False)
    settings = runtime_settings.load_settings()
    settings.owner = "local"
    settings.setup_completed = True
    runtime_settings.save_settings(settings)
    assert runtime_owner(1715011409) == "local"
