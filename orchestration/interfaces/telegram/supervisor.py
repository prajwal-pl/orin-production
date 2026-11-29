"""Keep the Telegram polling bot running inside the local service process.

The CLI entry (``main.py``) owns Telegram when you run it directly. The
desktop/local service instead starts this supervisor beside uvicorn, so both
share one handler set from :mod:`orchestration.interfaces.telegram.app`.

The supervisor deliberately installs no signal handlers: uvicorn owns process
signals. Start and stop are idempotent and never raise for a missing token or a
provider failure; the failure is reported through :meth:`TelegramSupervisor.status`.
"""

import logging
import os

from orchestration.core.context import redact_text
from orchestration.interfaces.telegram.app import build_application

logger = logging.getLogger(__name__)

TOKEN_ENV = "TELEGRAM_BOT_TOKEN"
MAX_ERROR_LENGTH = 400


class TelegramSupervisor:
    """Lifecycle wrapper around one ``telegram.ext.Application``."""

    def __init__(self) -> None:
        self._token = ""
        self._application = None
        self._running = False
        self._starting = False
        self._stopping = False
        self._username = ""
        self._error: str | None = None

    def set_token(self, token: str) -> None:
        """Set the bot token at runtime (used by the local setup flow).

        An explicitly set token takes precedence over ``TELEGRAM_BOT_TOKEN`` for
        subsequent starts. Changing the token forgets the previous bot username
        but leaves an already running application untouched until it is stopped.
        """

        value = (token or "").strip()
        if value != self._token:
            self._username = ""
            self._error = None
        self._token = value

    def status(self) -> dict:
        return {
            "configured": bool(self._resolve_token()),
            "running": self._running,
            "username": self._username,
            "error": self._error,
        }

    async def start(self) -> None:
        """Build, initialize, and start polling. Safe to call more than once."""

        if self._running or self._starting:
            return
        self._starting = True
        try:
            token = self._resolve_token()
            if not token:
                self._error = None
                return
            self._error = None
            application = None
            try:
                application = build_application(token)
                await application.initialize()
                await application.start()
                updater = getattr(application, "updater", None)
                if updater is not None:
                    await updater.start_polling()
            except Exception as error:
                self._error = _describe_error(error, token)
                self._username = ""
                logger.warning("Telegram supervisor failed to start: %s", self._error)
                await self._discard(application)
                return
            self._application = application
            self._running = True
            self._username = _bot_username(application)
        finally:
            self._starting = False

    async def stop(self) -> None:
        """Stop polling and shut the application down. Safe before any start."""

        if self._stopping:
            return
        self._stopping = True
        application = self._application
        self._application = None
        self._running = False
        try:
            if application is None:
                return
            updater = getattr(application, "updater", None)
            if updater is not None and getattr(updater, "running", False):
                try:
                    await updater.stop()
                except Exception as error:
                    self._error = _describe_error(error, self._resolve_token())
                    logger.warning("Telegram updater did not stop cleanly: %s", self._error)
            if getattr(application, "running", False):
                try:
                    await application.stop()
                except Exception as error:
                    self._error = _describe_error(error, self._resolve_token())
                    logger.warning("Telegram application did not stop cleanly: %s", self._error)
            try:
                await application.shutdown()
            except Exception as error:
                self._error = _describe_error(error, self._resolve_token())
                logger.warning("Telegram application did not shut down cleanly: %s", self._error)
        finally:
            self._stopping = False

    def _resolve_token(self) -> str:
        return self._token or os.getenv(TOKEN_ENV, "").strip()

    async def _discard(self, application) -> None:
        if application is None:
            return
        updater = getattr(application, "updater", None)
        if updater is not None and getattr(updater, "running", False):
            try:
                await updater.stop()
            except Exception:
                logger.warning("Telegram updater cleanup failed")
        if getattr(application, "running", False):
            try:
                await application.stop()
            except Exception:
                logger.warning("Telegram application cleanup failed")
        try:
            await application.shutdown()
        except Exception:
            logger.warning("Telegram application shutdown cleanup failed")


def _bot_username(application) -> str:
    username = getattr(getattr(application, "bot", None), "username", None)
    return username if isinstance(username, str) else ""


def _describe_error(error: Exception, token: str) -> str:
    detail = f"{type(error).__name__}: {error}".strip()
    if token:
        detail = detail.replace(token, "[REDACTED]")
    detail = redact_text(detail)
    if len(detail) > MAX_ERROR_LENGTH:
        detail = detail[: MAX_ERROR_LENGTH - 3] + "..."
    return detail
