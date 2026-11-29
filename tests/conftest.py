"""Shared test isolation for credential-free planner behavior."""

import pytest

from orchestration.interfaces.telegram import ui


@pytest.fixture(autouse=True)
def disable_live_planner(monkeypatch):
    """Never call a live planner model from the automated suite.

    Planner tests explicitly switch ORIN_PLANNER back to auto and patch the
    provider boundary.
    """
    monkeypatch.setenv("ORIN_PLANNER", "off")


@pytest.fixture(autouse=True)
def isolate_runtime_settings(tmp_path, monkeypatch):
    """Never read the developer's real settings or owner during tests."""
    monkeypatch.setenv("ORIN_SETTINGS_PATH", str(tmp_path / "settings.toml"))
    monkeypatch.delenv("ORIN_API_USER", raising=False)


@pytest.fixture(autouse=True)
def reset_telegram_selection():
    ui.reset_state()
    try:
        yield
    finally:
        ui.reset_state()
