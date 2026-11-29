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
def reset_telegram_selection():
    ui.reset_state()
    try:
        yield
    finally:
        ui.reset_state()
