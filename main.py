import os

from orchestration import settings as runtime_settings
from orchestration.core.agents import configured_models
from orchestration.interfaces.telegram.app import build_application, start  # noqa: F401 (re-exported)
from orchestration.interfaces.telegram.bot import allowed_user_ids
from orchestration.config import load_environment
from orchestration.logging_setup import configure_logging

load_environment()
runtime_settings.apply_settings_environment()


def validate_configuration() -> str:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise ValueError("TELEGRAM_BOT_TOKEN is required")
    allowed_user_ids()
    if any(value.startswith("openrouter:") for value in configured_models()):
        if not os.getenv("OPENROUTER_API_KEY", "").strip():
            raise ValueError("OPENROUTER_API_KEY is required for an OpenRouter model")
    return token


def main():
    configure_logging()
    build_application(validate_configuration()).run_polling()


if __name__ == "__main__":
    main()
