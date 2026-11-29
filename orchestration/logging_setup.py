"""Process logging with a rotating local file and secret redaction.

Every externally sourced value that reaches a log record passes through
:func:`orchestration.core.context.redact_text` before it is written, so a log
file can be shared for support without leaking provider keys or tokens.
"""

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from orchestration.core.context import redact_text
from orchestration.core.store import database_path


LOG_FILE_NAME = "orin.log"
MAX_BYTES = 5 * 1024 * 1024
BACKUP_COUNT = 3
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
_MANAGED_FLAG = "_orin_managed"


def orion_home() -> Path:
    """The user-owned local data directory, respecting ``ORIN_DATABASE_PATH``."""
    database = database_path()
    return database.parent.parent if database.parent.name == "database" else database.parent


def default_log_dir() -> Path:
    return orion_home() / "logs"


def log_path(log_dir: Path | None = None) -> Path:
    directory = Path(log_dir).expanduser() if log_dir is not None else default_log_dir()
    return directory / LOG_FILE_NAME


class RedactingFilter(logging.Filter):
    """Redact the message and its string arguments before any handler formats it."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            if isinstance(record.msg, str):
                record.msg = redact_text(record.msg)
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_text(value) if isinstance(value, str) else value
                    for value in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    key: redact_text(value) if isinstance(value, str) else value
                    for key, value in record.args.items()
                }
        except Exception:
            # Redaction must never break logging.
            pass
        return True


class RedactingFormatter(logging.Formatter):
    """Final safety net for text assembled by handlers, including tracebacks."""

    def format(self, record: logging.LogRecord) -> str:
        try:
            return redact_text(super().format(record))
        except Exception:
            return "[unformattable log record]"


def _mark_managed(handler: logging.Handler) -> None:
    setattr(handler, _MANAGED_FLAG, True)


def _remove_managed_handlers(logger: logging.Logger) -> None:
    for handler in list(logger.handlers):
        if getattr(handler, _MANAGED_FLAG, False):
            logger.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass


def configure_logging(log_dir: Path | None = None, level: int = logging.INFO) -> Path:
    """Write redacted logs to ``~/.orion/logs/orin.log`` and return that path.

    Repeated calls replace the previously installed handlers, so a process that
    configures logging from more than one entry point never emits duplicates.
    """
    directory = Path(log_dir).expanduser() if log_dir is not None else default_log_dir()
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        os.chmod(directory, 0o700)
    except OSError:
        pass
    path = directory / LOG_FILE_NAME

    root = logging.getLogger()
    _remove_managed_handlers(root)

    formatter = RedactingFormatter(LOG_FORMAT)
    redactor = RedactingFilter()

    file_handler = RotatingFileHandler(
        path,
        maxBytes=MAX_BYTES,
        backupCount=BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    file_handler.addFilter(redactor)
    _mark_managed(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.addFilter(redactor)
    _mark_managed(console_handler)

    root.addHandler(file_handler)
    root.addHandler(console_handler)
    root.setLevel(level)
    # Request URLs can contain provider or bot tokens. Keep only warnings.
    for noisy in ("httpx", "httpcore", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path
