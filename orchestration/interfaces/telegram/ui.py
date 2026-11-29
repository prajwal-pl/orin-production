"""Conversational Telegram formatting and natural-language control intents.

This module is presentation-only. Every action is still resolved through the
same owner-scoped Runtime, policy, action, schedule, MCP, and task records.
"""

import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from orchestration.autonomy.policy import PolicyDenied
from orchestration.integrations.google_oauth import has_refresh_token
from orchestration.integrations.google_writes import WRITE_SOURCES
from orchestration.runtime import Runtime, capability_help


_SELECTIONS: dict[str, dict] = {}
_SELECTION_TTL = 15 * 60

_GREETING = re.compile(
    r"^(?:hi|hello|hey|yo|good morning|good afternoon|good evening)[!. ]*$",
    re.IGNORECASE,
)
_THANKS = re.compile(r"^(?:thanks|thank you|ty|cheers)[!. ]*$", re.IGNORECASE)
_OVERVIEW = re.compile(
    r"^(?:what(?:'s| is)|anything) (?:waiting|pending)(?: for me| for my approval)?\??$|"
    r"^what needs my attention\??$",
    re.IGNORECASE,
)
_APPROVALS = re.compile(
    r"^(?:(?:show|list|any|what are) (?:my |the )?approvals?|(?:my )?approvals?|"
    r"approval queue)\??$",
    re.IGNORECASE,
)
_SCHEDULES = re.compile(
    r"^(?:(?:show|list|what(?:'s| is)|any) (?:my |the )?schedules?|"
    r"what(?:'s| is) scheduled|(?:my )?schedules?)\??$",
    re.IGNORECASE,
)
_TASKS = re.compile(
    r"^(?:(?:show|list|any|what are) (?:my |the )?tasks?|what(?:'s| is) running|"
    r"what are you working on|(?:my )?tasks?|status)\??$",
    re.IGNORECASE,
)
_MCP = re.compile(
    r"^(?:(?:show|list|any|what are) (?:the )?mcp calls?|what mcp calls?"
    r"(?: are waiting)?|(?:my )?mcp calls?)\??$",
    re.IGNORECASE,
)
_ACTIONS = re.compile(
    r"^(?:(?:show|list|any|what are) (?:the )?(?:prepared )?actions?|"
    r"(?:my )?actions?|prepared actions?)\??$",
    re.IGNORECASE,
)
_LATEST_TASK = re.compile(
    r"^(?:what happened|what(?:'s| is) the status|status)(?: with| of)? "
    r"(?:my )?(?:last|latest) task\??$",
    re.IGNORECASE,
)
_HELP = re.compile(
    r"^(?:help|what can you do|what can you help(?: me)? with|how can you help(?: me)?|"
    r"what are your capabilities|what do you do)\??$",
    re.IGNORECASE,
)
_APPROVE = re.compile(
    r"^(?:please )?(approve|deny|reject)(?: (?:the )?(first|last|it|that|this|\d+))?$",
    re.IGNORECASE,
)
_CANCEL = re.compile(
    r"^(?:please )?(?:cancel|stop|remove)(?: (?:the )?"
    r"(?:(first|last|it|that|this|\d+)(?: (task|schedule|job))?|"
    r"(task|schedule|job)(?: (first|last|it|that|this|\d+))?))?$",
    re.IGNORECASE,
)
_RESUME = re.compile(
    r"^(?:please )?(?:resume|continue)(?: (?:the )?"
    r"(?:(first|last|it|that|this|\d+)(?: (task))?|(task)(?: (first|last|it|that|this|\d+))?))?$",
    re.IGNORECASE,
)
_RUN = re.compile(
    r"^(?:please )?(?:run|execute|confirm|go ahead with)(?: (?:the )?"
    r"(?:(first|last|it|that|this|\d+)(?: (action|mcp|call|mcp call))?|"
    r"(action|mcp|call|mcp call)(?: (first|last|it|that|this|\d+))?))?$",
    re.IGNORECASE,
)
_RECONCILE = re.compile(
    r"^(?:please )?(?:reconcile)(?: (?:the )?"
    r"(?:(first|last|it|that|this|\d+)(?: (action))?|"
    r"(action)(?: (first|last|it|that|this|\d+))?))?$",
    re.IGNORECASE,
)
_DETAILS = re.compile(
    r"^(?:show )?details(?: (?:the )?(first|last|it|that|this|\d+))?$",
    re.IGNORECASE,
)
_CALENDAR_WRITE = re.compile(
    r"^(?:please\s+)?(?:create|add|schedule|book)\s+(?:an?\s+)?(?:calendar\s+)?"
    r"(?:event|meeting)\b(?P<rest>.*)$",
    re.IGNORECASE | re.DOTALL,
)
_GMAIL_WRITE = re.compile(
    r"^(?:please\s+)?send\s+(?:an?\s+)?email\s+to\s+"
    r"(?P<to>[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+)\b(?P<rest>.*)$",
    re.IGNORECASE | re.DOTALL,
)
_DRIVE_WRITE = re.compile(
    r"^(?:please\s+)?create\s+(?:a\s+)?(?:new\s+)?"
    r"(?:drive\s+folder|folder\s+in\s+(?:my\s+)?drive)\b(?P<rest>.*)$",
    re.IGNORECASE | re.DOTALL,
)
_QUOTED = re.compile(r"[\"“](?P<value>.+?)[\"”]", re.DOTALL)
_WRITE_HELP = {
    "calendar": ("create event “Team sync” tomorrow at 10:00 for 30 minutes",),
    "gmail": ("send email to you@example.com subject “Hello” body “From Orin”",),
    "drive": ("create a drive folder called “Orin test”",),
}


def reset_state() -> None:
    _SELECTIONS.clear()


def _remember(owner: str, kind: str, ids: list[str]) -> None:
    _SELECTIONS[owner] = {"kind": kind, "ids": ids, "at": time.time()}


def _forget(owner: str, kind: str, item_id: str) -> None:
    selection = _SELECTIONS.get(owner)
    if not selection or selection["kind"] != kind:
        return
    selection["ids"] = [value for value in selection["ids"] if value != item_id]
    selection["at"] = time.time()
    if not selection["ids"]:
        _SELECTIONS.pop(owner, None)


def _selection(owner: str) -> dict | None:
    selection = _SELECTIONS.get(owner)
    if not selection:
        return None
    if time.time() - selection["at"] > _SELECTION_TTL:
        _SELECTIONS.pop(owner, None)
        return None
    return selection


def _resolve(owner: str, hint: str | None, kind: str | None = None) -> str | None:
    selection = _selection(owner)
    if not selection:
        return None
    if kind and selection["kind"] != kind:
        return None
    token = (hint or "it").strip().lower().strip(".,!?")
    ids = selection["ids"]
    if token.isdigit():
        index = int(token) - 1
    elif token in {"last", "the last"}:
        index = len(ids) - 1
    elif token in {"it", "that", "this"}:
        if len(ids) != 1:
            return None
        index = 0
    elif token in {"first", "the first"}:
        index = 0
    else:
        matches = [item for item in ids if item.startswith(token)]
        return matches[0] if len(matches) == 1 else None
    return ids[index] if 0 <= index < len(ids) else None


def _local_dt(value: object, zone: ZoneInfo | None = None) -> datetime | None:
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(float(value), timezone.utc).astimezone(zone)
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(zone)
    except (TypeError, ValueError, OSError):
        return None


def _when(value: object) -> str:
    parsed = _local_dt(value)
    return parsed.strftime("%a %d %b, %-I:%M %p %Z") if parsed else "an unknown time"


def _relative(epoch: object) -> str:
    try:
        minutes = int((float(epoch) - time.time()) / 60)
    except (TypeError, ValueError):
        return "at an unknown time"
    if minutes <= 0:
        return "already expired"
    if minutes == 1:
        return "in about a minute"
    if minutes < 60:
        return f"in {minutes} minutes"
    hours = minutes // 60
    return f"in about {hours} hour{'s' if hours != 1 else ''}"


_PARAM_LABELS = {
    "summary": "Summary", "start": "Starts", "end": "Ends", "to": "To",
    "subject": "Subject", "body": "Body", "path": "Path", "sha256": "Fingerprint",
    "name": "Name", "argv": "Command", "root": "Workspace", "url": "URL",
}


def _details(parameters: dict, indent: str = "   ") -> str:
    lines = []
    for key, value in (parameters or {}).items():
        if key == "argv" and isinstance(value, list):
            value = " ".join(str(part) for part in value)
        elif key in {"start", "end"} and isinstance(value, str):
            value = _when(value)
        elif isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False)
        elif isinstance(value, str) and key in {"body", "content"}:
            value = value[:300] + ("…" if len(value) > 300 else "")
        lines.append(f"{indent}{_PARAM_LABELS.get(key, key.replace('_', ' ').title())}: {value}")
    return "\n".join(lines) or f"{indent}(no parameters)"


def _capability_phrase(capability: str, parameters: dict) -> str:
    if capability == "calendar.events.create":
        return (f'Create “{parameters.get("summary", "an event")}” '
                f'on {_when(parameters.get("start"))}')
    if capability == "gmail.send":
        return f'Send “{parameters.get("subject", "an email")}” to {parameters.get("to", "the recipient")}'
    if capability == "drive.folder.create":
        return f'Create a Drive folder named “{parameters.get("name", "Untitled")}”'
    if capability == "filesystem":
        return f'Write {parameters.get("path", "a file")}' if parameters.get("path") else "Use the filesystem"
    if capability == "terminal":
        return "Run a terminal command"
    return capability.replace(".", " ").replace("_", " ").strip().capitalize()


_WRITE_LABELS = {
    "gmail.send": "Gmail",
    "calendar.events.create": "Calendar",
    "drive.folder.create": "Drive",
}


def _unquote(value: str) -> str:
    value = value.strip()
    match = re.fullmatch(r"[\"“](.*?)[\"”]", value, re.DOTALL)
    return match.group(1).strip() if match else value.strip(" ,.")


def _calendar_title(rest: str) -> str | None:
    labeled = re.search(
        r"(?:called|titled|named)\s+[\"“]?(?P<title>.+?)[\"”]?"
        r"(?=\s+(?:on|at|from|for|today|tomorrow)\b|$)",
        rest, re.IGNORECASE | re.DOTALL)
    if labeled:
        title = _unquote(labeled.group("title"))
        return title or None
    quoted = _QUOTED.search(rest)
    if quoted:
        title = quoted.group("value").strip()
        return title or None
    leading = re.split(r"\b(?:on|at|from|for|today|tomorrow)\b", rest,
                       maxsplit=1, flags=re.IGNORECASE)[0]
    title = _unquote(leading)
    return title or None


def _calendar_times(rest: str) -> tuple[datetime, datetime] | None:
    local = datetime.now().astimezone().tzinfo
    explicit = re.search(r"\bfrom\s+(?P<start>\S+)\s+to\s+(?P<end>\S+)",
                         rest, re.IGNORECASE)
    if explicit:
        try:
            start = datetime.fromisoformat(explicit.group("start"))
            end = datetime.fromisoformat(explicit.group("end"))
        except ValueError:
            return None
        if start.tzinfo is None:
            start = start.replace(tzinfo=local)
        if end.tzinfo is None:
            end = end.replace(tzinfo=local)
        return (start, end) if end > start else None

    day_match = re.search(r"\b(?P<relative>today|tomorrow)\b|"
                          r"\bon\s+(?P<date>\d{4}-\d{2}-\d{2})\b", rest, re.IGNORECASE)
    time_match = re.search(r"\bat\s+(?P<hour>\d{1,2})(?::(?P<minute>\d{2}))?"
                           r"\s*(?P<meridiem>am|pm)?\b", rest, re.IGNORECASE)
    if not time_match:
        return None
    hour = int(time_match.group("hour"))
    minute = int(time_match.group("minute") or 0)
    meridiem = (time_match.group("meridiem") or "").lower()
    if meridiem == "pm" and hour < 12:
        hour += 12
    elif meridiem == "am" and hour == 12:
        hour = 0
    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        return None

    if day_match and day_match.group("date"):
        try:
            day = date.fromisoformat(day_match.group("date"))
        except ValueError:
            return None
    else:
        day = date.today()
        if day_match and day_match.group("relative").lower() == "tomorrow":
            day += timedelta(days=1)
    duration = re.search(r"\bfor\s+(?P<count>\d{1,3})\s*"
                         r"(?P<unit>minutes?|mins?|hours?|hrs?)\b", rest, re.IGNORECASE)
    minutes = 30
    if duration:
        count = int(duration.group("count"))
        minutes = count * 60 if duration.group("unit").lower().startswith(("hour", "hr")) else count
    if minutes <= 0 or minutes > 24 * 60:
        return None
    start = datetime(day.year, day.month, day.day, hour, minute, tzinfo=local)
    return start, start + timedelta(minutes=minutes)


def _gmail_fields(rest: str) -> tuple[str, str] | None:
    subject = re.search(r"\bsubject\s+(?P<subject>.+?)(?=\s+body\b|$)",
                        rest, re.IGNORECASE | re.DOTALL)
    body = re.search(r"\bbody\s+(?P<body>.+)$", rest, re.IGNORECASE | re.DOTALL)
    if not subject or not body:
        return None
    subject_text = _unquote(subject.group("subject"))
    body_text = _unquote(body.group("body"))
    return (subject_text, body_text) if subject_text and body_text else None


def _drive_folder_name(rest: str) -> str | None:
    named = re.search(r"(?:called|named)\s+(?P<name>.+)$", rest,
                      re.IGNORECASE | re.DOTALL)
    name = _unquote(named.group("name") if named else rest)
    return name or None


def _write_example(kind: str) -> str:
    return (f"I can prepare that as an action. Try:\n"
            f"“{_WRITE_HELP[kind][0]}”\n"
            "You'll approve the exact details before anything runs.")


async def _prepare_write(owner: str, capability: str, parameters: dict,
                         service: Runtime, idempotency_key: str | None) -> str:
    label = _WRITE_LABELS[capability]
    if not has_refresh_token(owner, WRITE_SOURCES[capability]):
        return (f"{label} write access isn't connected for this account yet. "
                "Connect it on the computer that runs Orin, then try again.")
    try:
        action = service.actions.prepare(
            owner, capability, parameters,
            idempotency_key or f"telegram-write:{uuid4()}")
    except PolicyDenied:
        return (f"I can prepare that, but {label} write access isn't granted for "
                "this account. Grant it in Connections or the local API, then try again.")
    except ValueError as error:
        return f"I couldn't prepare that: {error}."
    approval = service.policy.get_approval(owner, action["approval_id"])
    expires = f" and expires {_relative(approval['expires_at'])}" if approval else ""
    return (f"Prepared: {_action_phrase(action)}.\n\n"
            f"Approval needed{expires}. Say “show approvals” to review the exact "
            "details, then “approve 1” and “run 1”.")


async def _handle_write(owner: str, text: str, service: Runtime,
                        idempotency_key: str | None) -> str | None:
    calendar = _CALENDAR_WRITE.match(text)
    if calendar:
        rest = calendar.group("rest")
        title = _calendar_title(rest)
        times = _calendar_times(rest)
        if not title or not times:
            return _write_example("calendar")
        start, end = times
        return await _prepare_write(owner, "calendar.events.create", {
            "summary": title, "start": start.isoformat(), "end": end.isoformat(),
        }, service, idempotency_key)

    gmail = _GMAIL_WRITE.match(text)
    if gmail:
        fields = _gmail_fields(gmail.group("rest"))
        if not fields:
            return _write_example("gmail")
        subject, body = fields
        return await _prepare_write(owner, "gmail.send", {
            "to": gmail.group("to"), "subject": subject, "body": body,
        }, service, idempotency_key)

    drive = _DRIVE_WRITE.match(text)
    if drive:
        name = _drive_folder_name(drive.group("rest"))
        if not name:
            return _write_example("drive")
        return await _prepare_write(owner, "drive.folder.create", {
            "name": name,
        }, service, idempotency_key)
    return None


def _approval_phrase(approval: dict) -> str:
    return _capability_phrase(approval["capability"], approval.get("parameters") or {})


def _action_phrase(action: dict) -> str:
    return _capability_phrase(action["capability"], action.get("parameters") or {})


def _mcp_phrase(call: dict) -> str:
    return f'Run “{call["tool"]}” on {call["server_id"]}'


def _task_phrase(task: dict) -> str:
    request = str(task.get("request") or "task").replace("\n", " ")
    return request[:100] + ("…" if len(request) > 100 else "")


def _paused_reason(error: str | None) -> str:
    return {
        "Cancelled": "It was interrupted.",
        "Interrupted": "It was interrupted.",
        "BudgetExhausted": "It ran out of my model budget for that task.",
        "ProviderCallError": "No model was available when I tried.",
        "MissingCredential": "One of the sources it needs isn't connected.",
        "PermissionError": "A permission wasn't granted for that step.",
        "OSError": "Something went wrong on this machine.",
    }.get(error or "", f"It paused after {error or 'an unexpected error'}.")


def task_reply(task: dict) -> str:
    if task.get("result"):
        return task["result"]
    request = _task_phrase(task)
    status = task["status"]
    if status == "paused":
        return (f'I couldn\'t finish “{request}”. {_paused_reason(task.get("error"))} '
                "I saved where I stopped — say “resume it” or ask “show my tasks”.")
    if status == "running":
        return f'I\'m still working on “{request}”. You can ask “show my tasks” for an update.'
    if status == "pending":
        return f'“{request}” is queued. Say “run it” or ask me to run it.'
    if status == "cancelled":
        return f'“{request}” was cancelled.'
    if status == "completed":
        return f'“{request}” finished, but I don\'t have a result to show.'
    return f'“{request}” is {status}.'


def _approval_status(approval: dict) -> str:
    if approval["status"] == "approved":
        return "ready to run"
    if approval["status"] == "pending":
        return f"waiting for your OK · expires {_relative(approval['expires_at'])}"
    return approval["status"]


def approval_review(approval: dict, linked: dict | None = None) -> str:
    lines = [
        _approval_phrase(approval),
        "",
        "Details:",
        _details(approval.get("parameters") or {}),
        "",
        _approval_status(approval).capitalize() + ".",
    ]
    if linked:
        lines.append(f"Linked action: {linked['status']}.")
    return "\n".join(lines)


def action_review(action: dict, approval: dict | None = None) -> str:
    lines = [
        _action_phrase(action),
        "",
        "Details:",
        _details(action.get("parameters") or {}),
        "",
        f"Status: {action['status']}.",
    ]
    if approval:
        lines.append(f"Approval: {approval['status']}.")
    return "\n".join(lines)


def mcp_review(call: dict) -> str:
    return (f"{_mcp_phrase(call)}\n\nNo arguments.\n"
            f"It expires {_relative(call['expires_at'])}.")


def approvals_reply(service: Runtime, owner: str) -> str:
    approvals = [item for item in service.policy.list_approvals(owner)
                 if item["status"] == "pending"]
    approved = [item for item in service.policy.list_approvals(owner)
                if item["status"] == "approved"]
    if not approvals:
        if approved:
            return (f"Nothing is waiting for approval. {len(approved)} approved "
                    "action(s) are ready to run — say “show actions” to review them.")
        return ("Nothing needs your approval right now. I'll ask before I run any "
                "write action.")
    _remember(owner, "approvals", [item["id"] for item in approvals])
    linked = {item["approval_id"]: item for item in service.actions.list(owner)}
    lines = [f"I need your OK on {len(approvals)} "
             f"{'thing' if len(approvals) == 1 else 'things'}:", ""]
    for index, approval in enumerate(approvals[:5], start=1):
        lines.append(f"{index}. {_approval_phrase(approval)}")
        lines.append(f"   {_approval_status(approval)}")
        action = linked.get(approval["id"])
        if action:
            lines.append(f"   Linked action: {action['status']}")
        lines.append("   Details:")
        lines.append(_details(approval.get("parameters") or {}))
    if len(approvals) > 5:
        lines.append(f"\n… and {len(approvals) - 5} more.")
    lines.append("\nSay “approve 1” or “deny 1”. I'll only act on the one you name.")
    return "\n".join(lines)


def mcp_reply(service: Runtime, owner: str) -> str:
    calls = service.mcp_calls.list_pending(owner)
    if not calls:
        return ("No MCP calls are waiting for confirmation. If the planner proposes "
                "one, I'll show it here before anything runs.")
    _remember(owner, "mcp", [item["id"] for item in calls])
    lines = [f"I have {len(calls)} MCP "
             f"{'call' if len(calls) == 1 else 'calls'} waiting for your OK:", ""]
    for index, call in enumerate(calls[:5], start=1):
        lines.append(f"{index}. {_mcp_phrase(call)}")
        lines.append(f"   No arguments · expires {_relative(call['expires_at'])}")
    if len(calls) > 5:
        lines.append(f"\n… and {len(calls) - 5} more.")
    lines.append("\nSay “run 1” to confirm or “deny 1” to skip it.")
    return "\n".join(lines)


def actions_reply(service: Runtime, owner: str) -> str:
    actions = service.actions.list(owner)
    active = [item for item in actions
              if item["status"] in {"prepared", "executing", "unknown", "failed"}]
    if not active:
        return ("No actions need attention. I'll show prepared writes here before "
                "they can run.")
    _remember(owner, "actions", [item["id"] for item in active])
    lines = [f"I have {len(active)} "
             f"{'action' if len(active) == 1 else 'actions'} to review:", ""]
    for index, action in enumerate(active[:5], start=1):
        approval = service.policy.get_approval(owner, action["approval_id"])
        lines.append(f"{index}. {_action_phrase(action)}")
        lines.append(f"   {action['status'].capitalize()}"
                     + (f" · approval {approval['status']}" if approval else ""))
        lines.append("   Details:")
        lines.append(_details(action.get("parameters") or {}))
    if len(active) > 5:
        lines.append(f"\n… and {len(active) - 5} more.")
    lines.append("\nSay “run 1” for a prepared action, or “reconcile 1” if its "
                 "outcome is unknown.")
    return "\n".join(lines)


def _schedule_phrase(job: dict) -> str:
    request = _task_phrase(job)
    try:
        zone = ZoneInfo(job["timezone"])
        next_run = _local_dt(job["next_run_at"], zone)
        next_text = next_run.strftime("%a %d %b, %-I:%M %p") if next_run else "an unknown time"
    except Exception:
        next_text = _when(job["next_run_at"])
    if job["recurrence"] == "daily":
        return (f'“{request}” every day at {int(job["hour"]):02d}:{int(job["minute"]):02d} '
                f'({job["timezone"]}); next {next_text}')
    return f'“{request}” once at {next_text}'


def schedules_reply(service: Runtime, owner: str) -> str:
    jobs = [job for job in service.schedules.list(owner) if job["status"] == "active"]
    if not jobs:
        return "No active schedules. You can create one from the control center."
    _remember(owner, "schedules", [job["id"] for job in jobs])
    lines = [f"You have {len(jobs)} active "
             f"{'schedule' if len(jobs) == 1 else 'schedules'}:", ""]
    for index, job in enumerate(jobs[:5], start=1):
        lines.append(f"{index}. {_schedule_phrase(job)}")
    if len(jobs) > 5:
        lines.append(f"\n… and {len(jobs) - 5} more.")
    lines.append("\nSay “cancel 1” to stop one.")
    return "\n".join(lines)


def tasks_reply(service: Runtime, owner: str) -> str:
    tasks = [task for task in service.store.list_tasks(owner, limit=20)
             if task["status"] in {"pending", "running", "paused"}]
    if not tasks:
        return ("You don't have any active tasks. I can prepare a briefing, check "
                "your inbox, or look at your calendar.")
    _remember(owner, "tasks", [task["id"] for task in tasks])
    lines = ["Here's what's in progress:", ""]
    for index, task in enumerate(tasks[:8], start=1):
        lines.append(f"{index}. {_task_phrase(task)} — {task['status']}")
        if task["status"] == "paused":
            lines.append(f"   {_paused_reason(task.get('error'))}")
    if len(tasks) > 8:
        lines.append(f"\n… and {len(tasks) - 8} more.")
    lines.append("\nSay “cancel 1” or “resume 1”.")
    return "\n".join(lines)


def overview_reply(service: Runtime, owner: str) -> str:
    approvals = [item for item in service.policy.list_approvals(owner)
                 if item["status"] == "pending"]
    mcp = service.mcp_calls.list_pending(owner)
    actions = [item for item in service.actions.list(owner)
               if item["status"] in {"prepared", "unknown"}]
    paused = [task for task in service.store.list_tasks(owner, limit=20)
              if task["status"] == "paused"]
    schedules = [job for job in service.schedules.list(owner) if job["status"] == "active"]
    if not any((approvals, mcp, actions, paused)):
        return ("Nothing is waiting on you right now. I can run a briefing, check a "
                "connected source, read an approved file, or fetch a page.")
    lines = ["Here's what's waiting on you:", ""]
    if approvals:
        lines.append(f"• {len(approvals)} approval{'s' if len(approvals) != 1 else ''} to review")
    if mcp:
        lines.append(f"• {len(mcp)} MCP call{'s' if len(mcp) != 1 else ''} to confirm")
    if actions:
        lines.append(f"• {len(actions)} prepared action{'s' if len(actions) != 1 else ''}")
    if paused:
        lines.append(f"• {len(paused)} paused task{'s' if len(paused) != 1 else ''}")
    if schedules:
        lines.append(f"You also have {len(schedules)} active schedule{'s' if len(schedules) != 1 else ''}.")
    lines.append("\nSay “show approvals”, “show MCP calls”, “show actions”, or "
                 "“show my tasks” to review one.")
    return "\n".join(lines)


def latest_task_reply(service: Runtime, owner: str) -> str:
    tasks = service.store.list_tasks(owner, limit=1)
    if not tasks:
        return "You don't have any tasks yet."
    return task_reply(tasks[0])


def help_reply(service: Runtime, owner: str) -> str:
    return capability_help(owner, service.policy)


def resolve_reference(service: Runtime, owner: str, kind: str,
                      hint: str | None) -> str | None:
    hint = (hint or "").strip()
    if kind == "approvals":
        items = service.policy.list_approvals(owner)
    elif kind == "actions":
        items = service.actions.list(owner)
    elif kind == "mcp":
        items = service.mcp_calls.list_pending(owner)
    elif kind == "schedules":
        items = service.schedules.list(owner)
    elif kind == "tasks":
        items = service.store.list_tasks(owner, limit=100)
    else:
        return None
    if hint:
        for item in items:
            if item["id"] == hint:
                return hint
        matches = [item["id"] for item in items if item["id"].startswith(hint)]
        if len(matches) == 1:
            return matches[0]
    return _resolve(owner, hint or "it", kind)


def _unavailable(kind: str) -> str:
    return {
        "approvals": "I don't have an approval list in front of me. Say “show approvals” first.",
        "mcp": "I don't have an MCP call list in front of me. Say “show MCP calls” first.",
        "actions": "I don't have an action list in front of me. Say “show actions” first.",
        "schedules": "I don't have a schedule list in front of me. Say “show schedules” first.",
        "tasks": "I don't have a task list in front of me. Say “show my tasks” first.",
    }[kind]


async def handle_natural(owner: str, text: str, service: Runtime,
                         idempotency_key: str | None = None) -> str | None:
    """Return a reply for a control-style message, or None to run a normal task.

    Write requests prepare a durable action and approval; they never execute
    directly. The Telegram message ID is reused as the action idempotency key.
    """
    raw = text.strip()
    lower = " ".join(raw.lower().split())
    bare = lower.rstrip("?!. ")

    if _GREETING.fullmatch(raw):
        return ("Hi! I'm Orin. I can check your connected sources, prepare a briefing, "
                "or help you review what needs a decision. What would you like me to "
                "look at?")
    if _THANKS.fullmatch(raw):
        return "Anytime. Just tell me what you'd like to look at next."
    if _HELP.fullmatch(bare):
        return help_reply(service, owner)
    if _OVERVIEW.fullmatch(lower):
        return overview_reply(service, owner)
    if _APPROVALS.fullmatch(lower):
        return approvals_reply(service, owner)
    if _MCP.fullmatch(lower):
        return mcp_reply(service, owner)
    if _ACTIONS.fullmatch(lower):
        return actions_reply(service, owner)
    if _SCHEDULES.fullmatch(lower):
        return schedules_reply(service, owner)
    if _TASKS.fullmatch(lower):
        return tasks_reply(service, owner)
    if _LATEST_TASK.fullmatch(lower):
        return latest_task_reply(service, owner)

    match = _APPROVE.fullmatch(bare)
    if match:
        verb, hint = match.group(1).lower(), match.group(2)
        approval_id = _resolve(owner, hint, "approvals")
        if not approval_id:
            return _unavailable("approvals")
        approval = service.policy.get_approval(owner, approval_id)
        if approval is None or approval["status"] != "pending":
            return "That approval isn't waiting anymore. Say “show approvals” to refresh."
        if verb in {"deny", "reject"}:
            try:
                service.policy.deny(owner, approval_id)
            except PolicyDenied:
                return "That approval is already unavailable or used."
            _forget(owner, "approvals", approval_id)
            return f"Denied — {_approval_phrase(approval)}. Nothing will run."
        try:
            service.policy.approve(owner, approval_id)
        except PolicyDenied:
            return "That approval expired or is no longer available."
        _forget(owner, "approvals", approval_id)
        linked = next((item for item in service.actions.list(owner)
                       if item["approval_id"] == approval_id), None)
        reply = f"Approved — {_approval_phrase(approval)}. The approval is single-use."
        if linked:
            reply += f" The linked action is {linked['status']}; say “show actions” to run it."
        return reply

    match = _CANCEL.fullmatch(bare)
    if match:
        hint = match.group(1) or match.group(4)
        noun = (match.group(2) or match.group(3) or "").lower()
        selection = _selection(owner)
        kind = "schedules" if noun in {"schedule", "job"} else "tasks" if noun == "task" else (
            selection["kind"] if selection else None)
        if kind not in {"tasks", "schedules"}:
            return "If you mean an approval, MCP call, or action, say “deny 1” instead."
        item_id = _resolve(owner, hint, kind)
        if not item_id:
            return _unavailable(kind)
        if kind == "schedules":
            if not service.schedules.cancel(owner, item_id):
                return "That schedule isn't active anymore."
            _forget(owner, "schedules", item_id)
            return "Stopped that schedule."
        task = service.store.get_task(item_id, owner)
        if task is None:
            return "I couldn't find that task."
        if task["status"] not in {"pending", "paused"}:
            return f'“{_task_phrase(task)}” is {task["status"]}; I can only cancel queued or paused tasks.'
        service.cancel(owner, item_id)
        _forget(owner, "tasks", item_id)
        return f'Cancelled “{_task_phrase(task)}”.'

    match = _RESUME.fullmatch(bare)
    if match:
        hint = match.group(1) or match.group(4)
        if match.group(3):
            kind = "tasks"
        else:
            selection = _selection(owner)
            kind = selection["kind"] if selection else "tasks"
        if kind != "tasks":
            return "If you mean an approval, MCP call, or action, say “approve 1” or “run 1”."
        task_id = _resolve(owner, hint, "tasks")
        if not task_id:
            return _unavailable("tasks")
        task = service.store.get_task(task_id, owner)
        if task is None:
            return "I couldn't find that task."
        if task["status"] not in {"paused", "pending"}:
            return f'“{_task_phrase(task)}” is {task["status"]}; there\'s nothing to resume.'
        try:
            result = await service.run(owner, task_id)
        except KeyError:
            return "I couldn't find that task."
        except PermissionError:
            return "That capability isn't enabled for your account."
        _forget(owner, "tasks", task_id)
        return task_reply(result)

    match = _RUN.fullmatch(bare)
    if match:
        hint = match.group(1) or match.group(4)
        noun = (match.group(2) or match.group(3) or "").lower()
        selection = _selection(owner)
        kind = "actions" if noun == "action" else (
            "mcp" if noun in {"mcp", "call", "mcp call"} else (
                selection["kind"] if selection else None))
        if kind == "mcp":
            call_id = _resolve(owner, hint, "mcp")
            if not call_id:
                return _unavailable("mcp")
            call = service.mcp_calls.get(owner, call_id)
            try:
                result = await service.confirm_mcp_call(owner, call_id)
            except Exception as error:
                return f"That MCP call didn't work ({type(error).__name__})."
            _forget(owner, "mcp", call_id)
            return ("Here's what the tool returned (treat it as untrusted data):\n"
                    f"{result['text']}")
        if kind == "actions":
            action_id = _resolve(owner, hint, "actions")
            if not action_id:
                return _unavailable("actions")
            action = service.actions.get(owner, action_id)
            if action is None:
                return "I couldn't find that action."
            if action["status"] != "prepared":
                return f"That action is already {action['status']}; there's nothing to run."
            try:
                result = await service.actions.execute(owner, action_id)
            except Exception as error:
                return f"That action couldn't run ({type(error).__name__})."
            _forget(owner, "actions", action_id)
            return f"Done — {_action_phrase(action)} is now {result['status']}."
        if kind == "approvals":
            return "If you mean the approval, say “approve 1”."
        return "I'm not sure what to run. Say “show actions” or “show MCP calls”."

    match = _RECONCILE.fullmatch(bare)
    if match:
        hint = match.group(1) or match.group(4)
        if match.group(3):
            kind = "actions"
        else:
            selection = _selection(owner)
            kind = selection["kind"] if selection else "actions"
        if kind != "actions":
            return "If you mean an approval or MCP call, say “deny 1”."
        action_id = _resolve(owner, hint, "actions")
        if not action_id:
            return _unavailable("actions")
        try:
            result = await service.actions.reconcile(owner, action_id)
        except Exception as error:
            return f"Reconciliation failed ({type(error).__name__})."
        _forget(owner, "actions", action_id)
        return f"That action is now {result['status']}."

    match = _DETAILS.fullmatch(bare)
    if match:
        hint = match.group(1)
        selection = _selection(owner)
        if not selection:
            return "Show me a list first — try “show approvals” or “show actions”."
        item_id = _resolve(owner, hint, selection["kind"])
        if not item_id:
            return "I couldn't tell which one you mean."
        if selection["kind"] == "approvals":
            approval = service.policy.get_approval(owner, item_id)
            return (f"{_approval_phrase(approval)}\n\n"
                    f"{_details(approval.get('parameters') or {})}\n\n"
                    f"{_approval_status(approval)}")
        if selection["kind"] == "actions":
            action = service.actions.get(owner, item_id)
            return (f"{_action_phrase(action)}\n\n"
                    f"{_details(action.get('parameters') or {})}\n\n"
                    f"Status: {action['status']}")
        if selection["kind"] == "mcp":
            call = service.mcp_calls.get(owner, item_id)
            return mcp_review(call)
        if selection["kind"] == "schedules":
            job = service.schedules.get(owner, item_id)
            return _schedule_phrase(job)
        task = service.store.get_task(item_id, owner)
        return task_reply(task)

    return await _handle_write(owner, raw, service, idempotency_key)
