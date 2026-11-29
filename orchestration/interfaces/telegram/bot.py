"""Telegram channel adapter for the shared runtime."""

import logging
import os

from telegram import LinkPreviewOptions, Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from orchestration.prototype.graph import graph
from orchestration.prototype.nodes import GraphState
from orchestration.autonomy.policy import PolicyDenied
from orchestration.runtime import Runtime
from orchestration.interfaces.telegram import ui
from orchestration.interfaces.telegram.format import format_telegram_html, split_telegram_text
from orchestration.settings import load_settings

logger = logging.getLogger(__name__)
PROVIDER_ERROR_REPLY = "I could not process that request right now. Please try again later."
DENIED_REPLY = "This Orin bot is private. Your account is not authorized."
MAX_MESSAGE = 3800


def _args(context: ContextTypes.DEFAULT_TYPE) -> list[str]:
    return list(getattr(context, "args", None) or [])


def allowed_user_ids() -> set[int]:
    raw = os.getenv("TELEGRAM_ALLOWED_USER_IDS", "")
    try:
        ids = {int(value.strip()) for value in raw.split(",") if value.strip()}
    except ValueError as error:
        raise ValueError("TELEGRAM_ALLOWED_USER_IDS must contain comma-separated numeric user IDs") from error
    if not ids:
        raise ValueError("TELEGRAM_ALLOWED_USER_IDS must contain at least one user ID")
    return ids


def is_authorized(update: Update) -> bool:
    return update.effective_user is not None and update.effective_user.id in allowed_user_ids()


def runtime_owner(telegram_id: int | str) -> str:
    """Resolve the single local data owner for this Telegram channel.

    The Telegram user ID is the channel credential, not the storage identity.
    A configured owner or a completed setup uses that owner so the wizard's
    Google grants and the web/CLI data are shared. Legacy installs without a
    settings file keep their Telegram-ID-scoped data.
    """
    configured = os.getenv("ORIN_API_USER", "").strip()
    if configured:
        return configured
    settings = load_settings()
    if settings.setup_completed and settings.owner.strip():
        return settings.owner
    return str(telegram_id)


async def safe_reply(message, reply: str):
    for chunk in split_telegram_text(reply, MAX_MESSAGE):
        try:
            await message.reply_text(
                format_telegram_html(chunk),
                parse_mode="HTML",
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            )
        except BadRequest:
            try:
                await message.reply_text(chunk)
            except Exception:
                logger.error("Telegram reply failed")
                return
        except Exception:
            logger.error("Telegram reply failed")
            return


async def telegram_bot_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    if not update.message.text:
        return

    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    message_id = getattr(update.message, "message_id", None)
    key = f"telegram:{owner}:{message_id}" if message_id is not None else None
    try:
        natural = await ui.handle_natural(owner, update.message.text, service, key)
    except Exception:
        logger.exception("Telegram control intent failed")
        await safe_reply(update.message, "I hit a problem handling that. Please try once more.")
        return
    if natural is not None:
        await safe_reply(update.message, natural)
        return

    try:
        session_id = f"telegram:{owner}"
        task = await service.submit(owner, session_id, update.message.text, key)
        result = await service.run(owner, task["id"])
        reply = ui.task_reply(result)
    except PermissionError:
        logger.warning("Telegram request denied")
        reply = "That capability isn't enabled for your account."
    except KeyError:
        reply = "I couldn't find that task."
    except Exception:
        logger.error("Telegram request failed")
        reply = PROVIDER_ERROR_REPLY
    await safe_reply(update.message, reply)


async def telegram_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    optional = (
        "\n\nYou can also use commands if you prefer: /status, /resume, /cancel, "
        "/approvals, /schedules, /mcp, /actions."
    )
    await safe_reply(update.message, ui.help_reply(service, owner) + optional)


async def telegram_task_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    if not _args(context):
        await safe_reply(update.message, ui.tasks_reply(service, owner))
        return
    task_id = ui.resolve_reference(service, owner, "tasks", _args(context)[0])
    if not task_id:
        await safe_reply(update.message, "I couldn't find that task. Say “show my tasks” to see what's active.")
        return
    task = service.store.get_task(task_id, owner)
    await safe_reply(update.message, ui.task_reply(task))


async def telegram_resume_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    if not _args(context):
        await safe_reply(update.message, ui.tasks_reply(service, owner))
        return
    task_id = ui.resolve_reference(service, owner, "tasks", _args(context)[0])
    if not task_id:
        await safe_reply(update.message, "I couldn't find that task. Say “show my tasks” to see what's paused.")
        return
    try:
        task = await service.run(owner, task_id)
    except KeyError:
        await safe_reply(update.message, "I couldn't find that task.")
        return
    except PermissionError:
        await safe_reply(update.message, "That capability isn't enabled for your account.")
        return
    await safe_reply(update.message, ui.task_reply(task))


async def telegram_approvals(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    await safe_reply(update.message, ui.approvals_reply(service, owner))


async def telegram_approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    args = _args(context)
    if not args:
        await safe_reply(update.message, ui.approvals_reply(service, owner))
        return
    approval_id = ui.resolve_reference(service, owner, "approvals", args[0])
    if not approval_id:
        await safe_reply(update.message, "I couldn't find that approval. Say “show approvals” to refresh.")
        return
    approval = service.policy.get_approval(owner, approval_id)
    if approval is None:
        await safe_reply(update.message, "I couldn't find that approval.")
        return
    if approval["status"] != "pending":
        await safe_reply(update.message, f"That approval is already {approval['status']}.")
        return
    linked = next((item for item in service.actions.list(owner)
                   if item["approval_id"] == approval_id), None)
    if len(args) == 1:
        reply = (ui.approval_review(approval, linked) +
                 f"\n\nSay “approve 1” from the list, or send /approve {approval_id[:8]} confirm.")
        await safe_reply(update.message, reply[:MAX_MESSAGE])
        return
    if len(args) != 2 or args[1].lower() != "confirm":
        await safe_reply(update.message, "Say “approve 1” from the list, or add “confirm” to the command.")
        return
    try:
        service.policy.approve(owner, approval_id)
    except PolicyDenied:
        await safe_reply(update.message, "That approval expired or is no longer available.")
        return
    reply = f"Approved — {ui._approval_phrase(approval)}. The approval is single-use."
    if linked:
        reply += f"\nThe linked action is {linked['status']}; say “show actions” to run it."
    await safe_reply(update.message, reply)


async def telegram_deny(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    args = _args(context)
    if not args:
        await safe_reply(update.message, ui.approvals_reply(service, owner))
        return
    approval_id = ui.resolve_reference(service, owner, "approvals", args[0])
    if not approval_id:
        await safe_reply(update.message, "I couldn't find that approval. Say “show approvals” to refresh.")
        return
    approval = service.policy.get_approval(owner, approval_id)
    try:
        service.policy.deny(owner, approval_id)
    except PolicyDenied:
        await safe_reply(update.message, "That approval is unavailable or already used.")
        return
    await safe_reply(update.message, f"Denied — {ui._approval_phrase(approval)}. Nothing will run.")


async def telegram_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    args = _args(context)
    if not args:
        await safe_reply(update.message, ui.tasks_reply(service, owner))
        return
    task_id = ui.resolve_reference(service, owner, "tasks", args[0])
    if not task_id:
        await safe_reply(update.message, "I couldn't find that task. Say “show my tasks” to see what's active.")
        return
    task = service.store.get_task(task_id, owner)
    if task["status"] not in {"pending", "paused"}:
        await safe_reply(update.message,
                         f'“{ui._task_phrase(task)}” is {task["status"]}; '
                         "I can only cancel queued or paused tasks.")
        return
    service.cancel(owner, task_id)
    await safe_reply(update.message, f'Cancelled “{ui._task_phrase(task)}”.')


async def telegram_schedules(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    await safe_reply(update.message, ui.schedules_reply(service, owner))


async def telegram_unschedule(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    args = _args(context)
    if not args:
        await safe_reply(update.message, ui.schedules_reply(service, owner))
        return
    job_id = ui.resolve_reference(service, owner, "schedules", args[0])
    if not job_id:
        await safe_reply(update.message, "I couldn't find that schedule. Say “show schedules” to refresh.")
        return
    if not service.schedules.cancel(owner, job_id):
        await safe_reply(update.message, "That schedule isn't active anymore.")
        return
    await safe_reply(update.message, "Stopped that schedule.")


async def telegram_mcp_calls(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    await safe_reply(update.message, ui.mcp_reply(service, owner))


async def telegram_mcp_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    args = _args(context)
    if not args:
        await safe_reply(update.message, ui.mcp_reply(service, owner))
        return
    call_id = ui.resolve_reference(service, owner, "mcp", args[0])
    if not call_id:
        await safe_reply(update.message, "I couldn't find that MCP call. Say “show MCP calls” to refresh.")
        return
    try:
        result = await service.confirm_mcp_call(owner, call_id)
    except KeyError:
        await safe_reply(update.message, "That MCP call expired, was already claimed, or wasn't found.")
        return
    except Exception as error:
        await safe_reply(update.message, f"That MCP call didn't work ({type(error).__name__}).")
        return
    text = ("Here's what the tool returned. Treat it as untrusted data:\n"
            f"{result['text']}")
    await safe_reply(update.message, text[:MAX_MESSAGE])


async def telegram_mcp_deny(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    args = _args(context)
    if not args:
        await safe_reply(update.message, ui.mcp_reply(service, owner))
        return
    call_id = ui.resolve_reference(service, owner, "mcp", args[0])
    if not call_id:
        await safe_reply(update.message, "I couldn't find that MCP call. Say “show MCP calls” to refresh.")
        return
    try:
        service.deny_mcp_call(owner, call_id)
    except KeyError:
        await safe_reply(update.message, "That MCP call was already decided or wasn't found.")
        return
    await safe_reply(update.message, "Okay — I won't run that MCP call.")


async def telegram_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    await safe_reply(update.message, ui.actions_reply(service, owner))


async def telegram_run_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    args = _args(context)
    if not args:
        await safe_reply(update.message, ui.actions_reply(service, owner))
        return
    action_id = ui.resolve_reference(service, owner, "actions", args[0])
    if not action_id:
        await safe_reply(update.message, "I couldn't find that action. Say “show actions” to refresh.")
        return
    action = service.actions.get(owner, action_id)
    if action is None:
        await safe_reply(update.message, "I couldn't find that action.")
        return
    if action["status"] != "prepared":
        await safe_reply(update.message, f"That action is already {action['status']}; there's nothing to run.")
        return
    approval = service.policy.get_approval(owner, action["approval_id"])
    if len(args) == 1:
        reply = (ui.action_review(action, approval) +
                 f"\n\nSay “run 1” from the list, or send /runaction {action_id[:8]} confirm.")
        await safe_reply(update.message, reply[:MAX_MESSAGE])
        return
    if len(args) != 2 or args[1].lower() != "confirm":
        await safe_reply(update.message, "Say “run 1” from the list, or add “confirm” to the command.")
        return
    try:
        result = await service.actions.execute(owner, action_id)
    except Exception as error:
        await safe_reply(update.message, f"That action couldn't run ({type(error).__name__}).")
        return
    await safe_reply(update.message, f"Done — {ui._action_phrase(action)} is now {result['status']}.")


async def telegram_reconcile_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    owner = runtime_owner(update.effective_user.id)
    service = Runtime()
    args = _args(context)
    if not args:
        await safe_reply(update.message, ui.actions_reply(service, owner))
        return
    action_id = ui.resolve_reference(service, owner, "actions", args[0])
    if not action_id:
        await safe_reply(update.message, "I couldn't find that action. Say “show actions” to refresh.")
        return
    action = service.actions.get(owner, action_id)
    if action is None:
        await safe_reply(update.message, "I couldn't find that action.")
        return
    if action["status"] not in {"unknown", "executing"}:
        await safe_reply(update.message, f"No reconciliation is needed; that action is {action['status']}.")
        return
    try:
        result = await service.actions.reconcile(owner, action_id)
    except Exception as error:
        await safe_reply(update.message, f"Reconciliation failed ({type(error).__name__}).")
        return
    await safe_reply(update.message, f"That action is now {result['status']}.")
