"""Owner-scoped non-secret settings and OS keyring secrets.

Settings live in ``~/.orion/config/settings.toml`` with mode ``0600``. Secrets
live in the OS keyring under the ``orin.runtime`` service and are only ever
read into the process environment by :func:`apply_settings_environment`.

Environment variables always win: :func:`get_secret` reads the process
environment before the keyring, and :func:`apply_settings_environment` uses
``os.environ.setdefault`` so an operator-provided value is never replaced.
Missing, unreadable, or corrupt files and unavailable keyring backends fall back
to defaults instead of raising, so headless startup always succeeds.
"""

from __future__ import annotations

import os
import tempfile
import tomllib
from dataclasses import dataclass
from pathlib import Path

KEYRING_SERVICE = "orin.runtime"
SETTINGS_FILENAME = "settings.toml"

# Secret name -> preferred environment variable.
SECRET_ENV: dict[str, str] = {
    "telegram_bot_token": "TELEGRAM_BOT_TOKEN",
    "openrouter_api_key": "OPENROUTER_API_KEY",
}

# Explicit path override for tests and embedders. ``None`` resolves the default
# location lazily so ``HOME`` changes are honoured.
SETTINGS_PATH: Path | None = None


@dataclass
class Settings:
    owner: str = "local"
    primary_model: str = "openrouter:nvidia/nemotron-3.5-lightning:free"
    fallback_model: str = ""
    ollama_base_url: str = "http://127.0.0.1:11434"
    telegram_username: str = ""
    telegram_owner_id: str = ""
    google_client_file: str = ""
    setup_completed: bool = False


def settings_path() -> Path:
    """Resolve the settings file path without touching the filesystem."""
    override = os.getenv("ORIN_SETTINGS_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    if SETTINGS_PATH is not None:
        return Path(SETTINGS_PATH)
    return Path("~/.orion/config").expanduser() / SETTINGS_FILENAME


def _keyring():
    """Return the keyring module, or ``None`` when it is unavailable."""
    try:
        import keyring  # imported lazily so headless runs work without it
    except Exception:  # pragma: no cover - import failure is environment-specific
        return None
    return keyring


def _text(value: object, default: str) -> str:
    return value if isinstance(value, str) else default


def _flag(value: object, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"true", "1", "yes", "on"}:
            return True
        if lowered in {"false", "0", "no", "off"}:
            return False
    if isinstance(value, int):
        return bool(value)
    return default


def load_settings() -> Settings:
    """Read settings, falling back to defaults on any problem.

    Individual keys with the wrong type are ignored so one bad field cannot
    discard the rest of a valid file.
    """
    defaults = Settings()
    try:
        with settings_path().open("rb") as handle:
            data = tomllib.load(handle)
    except (OSError, tomllib.TOMLDecodeError, UnicodeDecodeError, ValueError):
        return defaults
    if not isinstance(data, dict):
        return defaults

    def pick(name: str) -> object:
        return data.get(name, getattr(defaults, name))

    return Settings(
        owner=_text(pick("owner"), defaults.owner),
        primary_model=_text(pick("primary_model"), defaults.primary_model),
        fallback_model=_text(pick("fallback_model"), defaults.fallback_model),
        ollama_base_url=_text(pick("ollama_base_url"), defaults.ollama_base_url),
        telegram_username=_text(pick("telegram_username"), defaults.telegram_username),
        telegram_owner_id=_text(pick("telegram_owner_id"), defaults.telegram_owner_id),
        google_client_file=_text(pick("google_client_file"), defaults.google_client_file),
        setup_completed=_flag(pick("setup_completed"), defaults.setup_completed),
    )


def _toml_string(value: str) -> str:
    escaped = (
        value.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )
    return f'"{escaped}"'


def _toml_bool(value: bool) -> str:
    return "true" if value else "false"


def _render(settings: Settings) -> str:
    lines = [
        "# Orin settings. Written by the Orin setup wizard; secrets live in the OS keyring.",
        f"owner = {_toml_string(settings.owner)}",
        f"primary_model = {_toml_string(settings.primary_model)}",
        f"fallback_model = {_toml_string(settings.fallback_model)}",
        f"ollama_base_url = {_toml_string(settings.ollama_base_url)}",
        f"telegram_username = {_toml_string(settings.telegram_username)}",
        f"telegram_owner_id = {_toml_string(settings.telegram_owner_id)}",
        f"google_client_file = {_toml_string(settings.google_client_file)}",
        f"setup_completed = {_toml_bool(settings.setup_completed)}",
    ]
    return "\n".join(lines) + "\n"


def save_settings(settings: Settings) -> None:
    """Atomically write settings with mode ``0600``."""
    target = settings_path()
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = _render(settings).encode("utf-8")

    descriptor, temp_name = tempfile.mkstemp(
        dir=str(target.parent), prefix=f".{target.name}.", suffix=".tmp"
    )
    temp_path = Path(temp_name)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
    except BaseException:
        try:
            os.close(descriptor)
        except OSError:
            pass
        temp_path.unlink(missing_ok=True)
        raise
    try:
        os.chmod(target, 0o600)
    except OSError:  # pragma: no cover - filesystems without chmod support
        pass


def _env_name(name: str) -> str:
    return SECRET_ENV.get(name, name.upper())


def get_secret(name: str) -> str | None:
    """Return a secret from the process env, then the OS keyring."""
    from_env = os.getenv(_env_name(name), "")
    if from_env.strip():
        return from_env

    keyring = _keyring()
    if keyring is None:
        return None
    try:
        value = keyring.get_password(KEYRING_SERVICE, name)
    except Exception:
        return None
    if not isinstance(value, str) or not value.strip():
        return None
    return value


def set_secret(name: str, value: str) -> None:
    """Store a secret in the OS keyring; a blank value deletes it."""
    if not value or not value.strip():
        delete_secret(name)
        return
    keyring = _keyring()
    if keyring is None:
        return
    try:
        keyring.set_password(KEYRING_SERVICE, name, value)
    except Exception:
        return


def delete_secret(name: str) -> None:
    """Remove a secret from the OS keyring, ignoring missing backends."""
    keyring = _keyring()
    if keyring is None:
        return
    try:
        keyring.delete_password(KEYRING_SERVICE, name)
    except Exception:
        return


def apply_settings_environment() -> None:
    """Expose settings and keyring secrets to the runtime via ``setdefault``.

    Existing process values are never replaced, so environment variables and a
    loaded ``.env`` keep precedence over the settings file.
    """
    settings = load_settings()

    telegram_token = get_secret("telegram_bot_token")
    if telegram_token:
        os.environ.setdefault("TELEGRAM_BOT_TOKEN", telegram_token)

    openrouter_key = get_secret("openrouter_api_key")
    if openrouter_key:
        os.environ.setdefault("OPENROUTER_API_KEY", openrouter_key)

    for env_name, value in (
        ("TELEGRAM_ALLOWED_USER_IDS", settings.telegram_owner_id),
        ("ORIN_MODEL", settings.primary_model),
        ("ORIN_FALLBACK_MODEL", settings.fallback_model),
        ("OLLAMA_HOST", settings.ollama_base_url),
        ("ORIN_API_USER", settings.owner),
        ("ORIN_GOOGLE_CLIENT_FILE", settings.google_client_file),
        ("ORIN_GMAIL_ALLOWED_USERS", settings.owner),
        ("ORIN_DRIVE_ALLOWED_USERS", settings.owner),
        ("ORIN_CALENDAR_ALLOWED_USERS", settings.owner),
        ("ORIN_GITHUB_ALLOWED_USERS", settings.owner),
    ):
        if isinstance(value, str) and value.strip():
            os.environ.setdefault(env_name, value)
