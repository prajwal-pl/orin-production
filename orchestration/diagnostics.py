"""Secret-free diagnostics for local support reports.

The report intentionally contains only presence booleans for credentials, a
bounded tail of the local log, and file metadata. It never reads or returns
secret values, message bodies, or HTTP headers. Log lines are redacted with
:func:`orchestration.core.context.redact_text` and truncated so a pasted report
stays small.
"""

import json
import os
import platform
import re
import sqlite3
import tomllib
from collections import deque
from pathlib import Path

from orchestration import logging_setup
from orchestration.core.context import redact_text
from orchestration.core.store import database_path


MAX_LOG_LINES = 40
MAX_LOG_LINE_CHARS = 500
PROJECT_ROOT = Path(__file__).resolve().parents[1]
_HEADER_VALUE = re.compile(
    r"(?i)\b(authorization|proxy-authorization|cookie|set-cookie|x-api-key"
    r"|x-goog-api-key|api-key|apikey)\s*:\s*[^\r\n]+"
)
_DB_SUFFIXES = (
    ("main", ""),
    ("checkpoints", "-checkpoints"),
    ("policy", "-policy"),
    ("actions", "-actions"),
    ("schedules", "-schedules"),
    ("sync", "-sync"),
    ("mcp", "-mcp-calls"),
)
_GOOGLE_GRANTS = (
    "ORIN_GMAIL_ALLOWED_USERS",
    "ORIN_DRIVE_ALLOWED_USERS",
    "ORIN_CALENDAR_ALLOWED_USERS",
)


def _config_dir(home: Path) -> Path:
    override = os.getenv("ORIN_CONFIG_DIR", "").strip()
    return Path(override).expanduser() if override else home / "config"


def _settings_path(home: Path) -> Path:
    return _config_dir(home) / "settings.toml"


def _google_client_path(home: Path) -> Path:
    override = os.getenv("ORIN_GOOGLE_CLIENT_FILE", "").strip()
    if override:
        return Path(override).expanduser()
    configured = _config_dir(home) / "google_oauth_client.json"
    return configured if configured.is_file() else Path("~/.orion/config/google_oauth_client.json").expanduser()


def _project_version() -> str:
    try:
        with (PROJECT_ROOT / "pyproject.toml").open("rb") as file:
            return str(tomllib.load(file).get("project", {}).get("version") or "unknown")
    except Exception:
        return "unknown"


def _schema_version(path: Path) -> int | None:
    if not path.is_file():
        return None
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5) as db:
            return int(db.execute("PRAGMA user_version").fetchone()[0])
    except (sqlite3.Error, TypeError, ValueError):
        return None


def _database_records() -> dict[str, dict]:
    database = database_path()
    stem = database.stem
    records: dict[str, dict] = {}
    for name, suffix in _DB_SUFFIXES:
        path = database if not suffix else database.with_name(f"{stem}{suffix}.db")
        records[name] = {
            "path": str(path),
            "exists": path.is_file(),
            "schema_version": _schema_version(path),
        }
    return records


def _sanitize_log_line(line: str) -> str:
    cleaned = _HEADER_VALUE.sub(r"\1: [REDACTED]", line.rstrip("\r\n"))
    return redact_text(cleaned)[:MAX_LOG_LINE_CHARS]


def _recent_log_lines(path: Path) -> list[str]:
    if not path.is_file():
        return []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as file:
            tail = deque(file, maxlen=MAX_LOG_LINES)
    except OSError:
        return []
    return [_sanitize_log_line(line) for line in tail if line.strip()]


def _model_provider(model: str) -> str:
    if ":" in model:
        return model.split(":", 1)[0]
    if os.getenv("OLLAMA_HOST", "").strip() or os.getenv("OLLAMA_BASE_URL", "").strip():
        return "ollama"
    return "openrouter"


def build_diagnostics() -> dict:
    """Return a JSON-serializable support report with no secret values."""
    home = logging_setup.orion_home()
    settings = _settings_path(home)
    client_file = _google_client_path(home)
    model = os.getenv("ORIN_MODEL", "").strip()
    api_key_present = bool(os.getenv("OPENROUTER_API_KEY", "").strip())
    ollama_present = bool(
        os.getenv("OLLAMA_HOST", "").strip() or os.getenv("OLLAMA_BASE_URL", "").strip()
    )
    google_grants = [name for name in _GOOGLE_GRANTS if os.getenv(name, "").strip()]
    env_files = [
        Path.cwd() / ".env",
        _config_dir(home) / ".env",
        PROJECT_ROOT / ".env",
    ]
    return {
        "version": _project_version(),
        "platform": {
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
        },
        "paths": {
            "home": str(home),
            "database_dir": str(database_path().parent),
            "log_file": str(logging_setup.log_path()),
            "skills": str(home / "skills"),
            "artifacts": str(database_path().parent / "artifacts"),
            "config_dir": str(_config_dir(home)),
        },
        "databases": _database_records(),
        "config": {
            "settings_file": settings.is_file(),
            "env_file": any(path.is_file() for path in env_files),
            "google_client_file": client_file.is_file(),
            "api_token": bool(os.getenv("ORIN_API_TOKEN", "").strip()),
            "planner_enabled": os.getenv("ORIN_PLANNER", "auto").strip().lower() != "off",
        },
        "telegram": {
            "configured": bool(os.getenv("TELEGRAM_BOT_TOKEN", "").strip()),
            "owner_configured": bool(os.getenv("TELEGRAM_ALLOWED_USER_IDS", "").strip()),
        },
        "google": {
            "configured": bool(google_grants) or client_file.is_file(),
            "sources": sorted(name.removeprefix("ORIN_").removesuffix("_ALLOWED_USERS").lower()
                              for name in google_grants),
        },
        "model": {
            "configured": bool(model or api_key_present or ollama_present),
            "primary": model or "default",
            "provider": _model_provider(model),
        },
        "log_lines": _recent_log_lines(logging_setup.log_path()),
    }


def main() -> None:
    print(json.dumps(build_diagnostics(), indent=2))


if __name__ == "__main__":
    main()
