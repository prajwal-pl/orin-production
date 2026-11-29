"""Natural-language Telegram control flow and friendly formatting."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest

from orchestration.interfaces.telegram import ui
from orchestration.autonomy.actions import ActionStore
from orchestration.runtime import Runtime


@pytest.fixture
def local_db(tmp_path, monkeypatch):
    path = tmp_path / "orin.db"
    monkeypatch.setenv("ORIN_DATABASE_PATH", str(path))
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "123")
    return path


def _approval(service, owner="123", path="/tmp/natural-approval"):
    service.policy.grant(owner, "filesystem", "write")
    return service.policy.request_approval(owner, "filesystem", {
        "path": path, "sha256": "synthetic"})


def _action(service, owner="123"):
    service.policy.grant(owner, "calendar.events.create", "write")
    start = (datetime.now(timezone.utc) + timedelta(days=1)).replace(microsecond=0)
    action = service.actions.prepare(owner, "calendar.events.create", {
        "summary": "Natural language review",
        "start": start.isoformat(),
        "end": (start + timedelta(hours=1)).isoformat(),
    }, "natural-action")
    service.policy.approve(owner, action["approval_id"])
    return action


@pytest.mark.asyncio
async def test_greeting_help_and_normal_reads_pass_through(local_db):
    service = Runtime(local_db)
    assert "Hi!" in await ui.handle_natural("123", "hi", service)
    assert "help with" in await ui.handle_natural("123", "what can you do?", service)
    assert await ui.handle_natural("123", "what's on my calendar today?", service) is None
    assert await ui.handle_natural("123", "what's pending in my inbox?", service) is None


@pytest.mark.asyncio
async def test_approval_list_and_natural_approve_deny(local_db):
    service = Runtime(local_db)
    first = _approval(service, path="/tmp/first-approval")
    second = _approval(service, path="/tmp/second-approval")

    overview = await ui.handle_natural("123", "what's waiting for me?", service)
    assert "2 approvals" in overview

    listing = await ui.handle_natural("123", "show approvals", service)
    assert "1." in listing and "2." in listing
    assert "/tmp/first-approval" in listing and "/tmp/second-approval" in listing

    reply = await ui.handle_natural("123", "approve 2", service)
    assert "Approved" in reply
    assert service.policy.get_approval("123", first["id"])["status"] == "approved"

    reply = await ui.handle_natural("123", "deny 1", service)
    assert "Denied" in reply
    assert service.policy.get_approval("123", second["id"])["status"] == "denied"


@pytest.mark.asyncio
async def test_task_list_and_natural_cancel(local_db):
    service = Runtime(local_db)
    pending = service.store.create_task("123", "tg", "read the notes later", "prototype")

    listing = await ui.handle_natural("123", "show my tasks", service)
    assert "1." in listing and "read the notes later" in listing

    reply = await ui.handle_natural("123", "cancel 1", service)
    assert "Cancelled" in reply
    assert service.store.get_task(pending["id"], "123")["status"] == "cancelled"


@pytest.mark.asyncio
async def test_schedule_list_and_natural_cancel(local_db):
    service = Runtime(local_db)
    job = service.schedules.create_daily("123", "tg", "Daily briefing", "UTC", 9, 0)
    listing = await ui.handle_natural("123", "what's scheduled?", service)
    assert "Daily briefing" in listing and "1." in listing
    reply = await ui.handle_natural("123", "cancel 1", service)
    assert "Stopped" in reply
    assert service.schedules.get("123", job["id"])["status"] == "cancelled"


@pytest.mark.asyncio
async def test_mcp_list_and_natural_run(local_db, monkeypatch):
    service = Runtime(local_db)
    service.mcp_calls.create("123", "sample", "ping", {})
    monkeypatch.setattr(Runtime, "confirm_mcp_call", AsyncMock(return_value={
        "status": "completed", "server_id": "sample", "tool": "ping",
        "text": "pong", "untrusted": True}))
    listing = await ui.handle_natural("123", "show MCP calls", service)
    assert "ping" in listing and "1." in listing
    reply = await ui.handle_natural("123", "run 1", service)
    assert "pong" in reply and "untrusted" in reply.lower()


@pytest.mark.asyncio
async def test_action_list_and_natural_run(local_db, monkeypatch):
    service = Runtime(local_db)
    action = _action(service)
    monkeypatch.setattr(ActionStore, "execute", AsyncMock(return_value={
        **action, "status": "completed"}))
    listing = await ui.handle_natural("123", "show actions", service)
    assert "Natural language review" in listing and "1." in listing
    reply = await ui.handle_natural("123", "run 1", service)
    assert "Done" in reply and "completed" in reply


@pytest.mark.asyncio
async def test_actions_require_a_prior_list(local_db):
    service = Runtime(local_db)
    reply = await ui.handle_natural("123", "approve 1", service)
    assert "show approvals" in reply
    reply = await ui.handle_natural("123", "run 1", service)
    assert "show actions" in reply or "show mcp" in reply.lower()


def _grant_writes(service, owner="123"):
    for capability in ("gmail.send", "calendar.events.create", "drive.folder.create"):
        service.policy.grant(owner, capability, "write")


@pytest.mark.asyncio
async def test_write_intents_prepare_exact_approvals(local_db, monkeypatch):
    service = Runtime(local_db)
    _grant_writes(service)
    monkeypatch.setattr(ui, "has_refresh_token", lambda owner, source: True)

    reply = await ui.handle_natural(
        "123",
        'create event "Team sync" from 2026-12-01T10:00:00+05:30 '
        "to 2026-12-01T10:30:00+05:30",
        service, "message-1")
    assert "Prepared" in reply and "show approvals" in reply
    action = service.actions.list("123")[0]
    assert action["capability"] == "calendar.events.create"
    assert action["parameters"] == {
        "summary": "Team sync", "start": "2026-12-01T10:00:00+05:30",
        "end": "2026-12-01T10:30:00+05:30"}
    assert service.policy.get_approval("123", action["approval_id"])["status"] == "pending"

    reply = await ui.handle_natural(
        "123", 'send email to test@example.com subject "Hello" body "From Orin"',
        service, "message-2")
    assert "Prepared" in reply
    mail = [item for item in service.actions.list("123")
            if item["capability"] == "gmail.send"][0]
    assert mail["parameters"] == {
        "to": "test@example.com", "subject": "Hello", "body": "From Orin"}

    reply = await ui.handle_natural(
        "123", 'create a drive folder called "Orin test"', service, "message-3")
    assert "Prepared" in reply
    folder = [item for item in service.actions.list("123")
              if item["capability"] == "drive.folder.create"][0]
    assert folder["parameters"] == {"name": "Orin test"}


@pytest.mark.asyncio
async def test_calendar_write_relative_time(local_db, monkeypatch):
    service = Runtime(local_db)
    service.policy.grant("123", "calendar.events.create", "write")
    monkeypatch.setattr(ui, "has_refresh_token", lambda owner, source: True)

    reply = await ui.handle_natural(
        "123", "create event Team sync tomorrow at 10:00 for 30 minutes",
        service, "message-time")
    assert "Prepared" in reply
    action = service.actions.list("123")[0]
    start = datetime.fromisoformat(action["parameters"]["start"])
    end = datetime.fromisoformat(action["parameters"]["end"])
    assert action["parameters"]["summary"] == "Team sync"
    assert end - start == timedelta(minutes=30)
    assert start.hour == 10 and start.minute == 0
    assert start.date() == (datetime.now().astimezone() + timedelta(days=1)).date()


@pytest.mark.asyncio
async def test_write_intent_requires_grant_and_connection(local_db, monkeypatch):
    service = Runtime(local_db)
    monkeypatch.setattr(ui, "has_refresh_token", lambda owner, source: True)

    reply = await ui.handle_natural(
        "123", 'create event "Blocked" from 2026-12-01T10:00:00+05:30 '
        "to 2026-12-01T10:30:00+05:30", service, "message-4")
    assert "isn't granted" in reply
    assert service.actions.list("123") == []

    _grant_writes(service)
    monkeypatch.setattr(ui, "has_refresh_token", lambda owner, source: False)
    reply = await ui.handle_natural(
        "123", 'create a drive folder called "Blocked"', service, "message-5")
    assert "isn't connected" in reply
    assert service.actions.list("123") == []


@pytest.mark.asyncio
async def test_write_flow_prepare_approve_run(local_db, monkeypatch):
    service = Runtime(local_db)
    service.policy.grant("123", "calendar.events.create", "write")
    monkeypatch.setattr(ui, "has_refresh_token", lambda owner, source: True)

    assert "Prepared" in await ui.handle_natural(
        "123", 'create event "Review" from 2026-12-02T09:00:00+05:30 '
        "to 2026-12-02T09:30:00+05:30", service, "message-6")
    listing = await ui.handle_natural("123", "show approvals", service)
    assert "Create “Review”" in listing
    assert "Approved" in await ui.handle_natural("123", "approve 1", service)
    assert "Review" in await ui.handle_natural("123", "show actions", service)

    action = service.actions.list("123")[0]
    monkeypatch.setattr(ActionStore, "execute", AsyncMock(return_value={
        **action, "status": "completed"}))
    reply = await ui.handle_natural("123", "run 1", service)
    assert "Done" in reply and "completed" in reply


def test_help_advertises_granted_writes(local_db, monkeypatch):
    from orchestration import runtime as runtime_module

    service = Runtime(local_db)
    _grant_writes(service)
    monkeypatch.setattr(runtime_module, "has_refresh_token", lambda owner, source: True)
    help_text = runtime_module.capability_help("123", service.policy)
    assert "create event" in help_text
    assert "send email" in help_text
    assert "drive folder" in help_text
