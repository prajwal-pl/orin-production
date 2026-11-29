"""Supervise the local web/API service and optional Telegram polling."""

import argparse
import asyncio
import os

import uvicorn

from orchestration import settings as runtime_settings
from orchestration.config import load_environment
from orchestration.interfaces.api import app
from orchestration.interfaces.telegram.supervisor import TelegramSupervisor
from orchestration.interfaces.web_assets import WEB_OUTPUT
from orchestration.interfaces.web_auth import web_auth
from orchestration.logging_setup import configure_logging


async def run_service(port: int) -> None:
    runtime_settings.apply_settings_environment()
    owner = os.getenv("ORIN_API_USER", "").strip() or runtime_settings.load_settings().owner
    code = web_auth.start_pairing(owner)
    supervisor = TelegramSupervisor()
    app.state.telegram_supervisor = supervisor
    app.state.on_setup_complete = supervisor.start

    await supervisor.start()
    print(
        f"Open http://127.0.0.1:{port} and enter this one-time pairing code: {code}",
        flush=True,
    )
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    try:
        await server.serve()
    finally:
        await supervisor.stop()


def main() -> None:
    load_environment()
    runtime_settings.apply_settings_environment()
    configure_logging()
    parser = argparse.ArgumentParser(description="Start Orin's local service")
    parser.add_argument("--port", type=int, default=int(os.getenv("ORIN_WEB_PORT", "8000")))
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port must be between 1 and 65535")
    if not (WEB_OUTPUT / "index.html").is_file():
        parser.error("Control center is not built; run `npm install && npm run build` in web/")
    asyncio.run(run_service(args.port))


if __name__ == "__main__":
    main()
