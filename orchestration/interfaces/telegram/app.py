"""Telegram application factory shared by the CLI entry and the local service.

The CLI (``main.py``) uses this builder and calls ``run_polling`` itself. The
desktop/local service keeps the same application alive with the supervisor in
``orchestration.interfaces.telegram.supervisor``. Both use one handler set.
"""

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from orchestration.interfaces.telegram.bot import (
    DENIED_REPLY,
    is_authorized,
    safe_reply,
    telegram_actions,
    telegram_approvals,
    telegram_approve,
    telegram_bot_message,
    telegram_cancel,
    telegram_deny,
    telegram_help,
    telegram_mcp_calls,
    telegram_mcp_confirm,
    telegram_mcp_deny,
    telegram_reconcile_action,
    telegram_resume_task,
    telegram_run_action,
    telegram_schedules,
    telegram_task_status,
    telegram_unschedule,
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message:
        return
    if not is_authorized(update):
        await safe_reply(update.message, DENIED_REPLY)
        return
    await safe_reply(
        update.message,
        "Hi! I'm Orin. I can check your connected sources, prepare a briefing, "
        "or help you review what needs a decision. What would you like me to look at?",
    )


def build_application(token: str) -> Application:
    application = Application.builder().token(token).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", telegram_help))
    application.add_handler(CommandHandler("status", telegram_task_status))
    application.add_handler(CommandHandler("resume", telegram_resume_task))
    application.add_handler(CommandHandler("cancel", telegram_cancel))
    application.add_handler(CommandHandler("approvals", telegram_approvals))
    application.add_handler(CommandHandler("approve", telegram_approve))
    application.add_handler(CommandHandler("deny", telegram_deny))
    application.add_handler(CommandHandler("schedules", telegram_schedules))
    application.add_handler(CommandHandler("unschedule", telegram_unschedule))
    application.add_handler(CommandHandler("mcp", telegram_mcp_calls))
    application.add_handler(CommandHandler("mcpconfirm", telegram_mcp_confirm))
    application.add_handler(CommandHandler("mcpdeny", telegram_mcp_deny))
    application.add_handler(CommandHandler("actions", telegram_actions))
    application.add_handler(CommandHandler("runaction", telegram_run_action))
    application.add_handler(CommandHandler("reconcile", telegram_reconcile_action))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, telegram_bot_message))
    return application
