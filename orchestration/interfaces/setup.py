"""Loopback-only first-run setup API and static setup page."""

import inspect
import os
import secrets
import threading
import webbrowser
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from orchestration import settings as runtime_settings
from orchestration.autonomy.policy import PolicyStore
from orchestration.core.store import database_path
from orchestration.integrations import google_oauth
from orchestration.interfaces import setup_validation


router = APIRouter(prefix="/setup", tags=["setup"])
SETUP_PAGE = Path(__file__).with_name("setup.html")


class ModelConfig(BaseModel):
    provider: Literal["openrouter", "ollama"]
    api_key: str = ""
    model: str
    fallback_model: str = ""
    base_url: str = "http://127.0.0.1:11434"


class TelegramToken(BaseModel):
    token: str


class TelegramOwner(BaseModel):
    timeout_seconds: int = 60


class GoogleConnect(BaseModel):
    source: str


class GoogleGrant(BaseModel):
    source: str
    enabled: bool = True


GOOGLE_WRITE_CAPABILITIES = {
    "gmail_send": "gmail.send",
    "calendar_write": "calendar.events.create",
    "drive_write": "drive.folder.create",
}


def _policy() -> PolicyStore:
    base = database_path()
    return PolicyStore(base.with_name(base.stem + "-policy.db"))


def require_setup_token(x_orin_setup: str | None = Header(default=None)) -> None:
    expected = os.getenv("ORIN_SETUP_TOKEN", "").strip()
    if not expected or not x_orin_setup or not secrets.compare_digest(expected, x_orin_setup):
        raise HTTPException(403, "Setup is not available")


def _connected(owner: str, source: str) -> bool:
    try:
        return google_oauth.has_refresh_token(owner, source)
    except Exception:
        return False


def _google_state() -> dict:
    owner = runtime_settings.load_settings().owner
    return {source: _connected(owner, source) for source in google_oauth.GOOGLE_SCOPES}


def _status() -> dict:
    settings = runtime_settings.load_settings()
    client = google_oauth.client_file()
    telegram_token = runtime_settings.get_secret("telegram_bot_token")
    openrouter_key = runtime_settings.get_secret("openrouter_api_key")
    return {
        "completed": settings.setup_completed,
        "settings_present": runtime_settings.settings_path().is_file(),
        "owner": settings.owner,
        "model": {
            "primary": settings.primary_model,
            "fallback": settings.fallback_model,
            "configured": bool(openrouter_key or settings.primary_model.startswith("ollama:")),
        },
        "telegram": {
            "configured": bool(telegram_token),
            "username": settings.telegram_username,
            "owner_id": settings.telegram_owner_id,
        },
        "google": {
            "client_available": client.is_file(),
            "connected": _google_state(),
            "write_connected": {
                source: _connected(settings.owner, source)
                for source in GOOGLE_WRITE_CAPABILITIES
            },
            "write_granted": {
                source: _policy().has_grant(settings.owner, capability, "write")
                for source, capability in GOOGLE_WRITE_CAPABILITIES.items()
            },
        },
    }


@router.get("")
def setup_page():
    if not SETUP_PAGE.is_file():
        raise HTTPException(503, "Setup page is missing from this build")
    return FileResponse(SETUP_PAGE, media_type="text/html")


@router.get("/status")
def setup_status(_: None = Depends(require_setup_token)):
    return _status()


@router.post("/model")
async def save_model(body: ModelConfig, _: None = Depends(require_setup_token)):
    if body.provider == "openrouter":
        key = body.api_key.strip()
        result = await setup_validation.validate_openrouter(key)
        if not result.get("ok"):
            raise HTTPException(400, result.get("error") or "OpenRouter key is not valid")
        model = body.model if body.model.startswith("openrouter:") else f"openrouter:{body.model}"
        runtime_settings.set_secret("openrouter_api_key", key)
        os.environ["OPENROUTER_API_KEY"] = key
        os.environ["ORIN_MODEL"] = model
    else:
        result = await setup_validation.validate_ollama(body.base_url, body.model)
        if not result.get("ok"):
            raise HTTPException(400, result.get("error") or "Ollama is not reachable")
        model = body.model if body.model.startswith("ollama:") else f"ollama:{body.model}"
        os.environ["OLLAMA_HOST"] = body.base_url
        os.environ["ORIN_MODEL"] = model

    settings = runtime_settings.load_settings()
    settings.primary_model = model
    settings.fallback_model = body.fallback_model.strip()
    settings.ollama_base_url = body.base_url
    runtime_settings.save_settings(settings)
    return {"saved": True, "model": model, "status": _status()}


@router.post("/model/validate")
async def validate_model(body: ModelConfig, _: None = Depends(require_setup_token)):
    if body.provider == "openrouter":
        return await setup_validation.validate_openrouter(body.api_key.strip())
    return await setup_validation.validate_ollama(body.base_url, body.model)


@router.post("/telegram/token")
async def save_telegram_token(body: TelegramToken, _: None = Depends(require_setup_token)):
    token = body.token.strip()
    result = await setup_validation.validate_telegram_token(token)
    if not result.get("ok"):
        raise HTTPException(400, result.get("error") or "Telegram token is not valid")
    runtime_settings.set_secret("telegram_bot_token", token)
    os.environ["TELEGRAM_BOT_TOKEN"] = token
    settings = runtime_settings.load_settings()
    settings.telegram_username = result.get("username") or ""
    runtime_settings.save_settings(settings)
    return {"saved": True, "username": settings.telegram_username, "status": _status()}


@router.post("/telegram/owner")
async def capture_telegram_owner(body: TelegramOwner, _: None = Depends(require_setup_token)):
    token = runtime_settings.get_secret("telegram_bot_token")
    if not token:
        raise HTTPException(400, "Save a valid Telegram bot token first")
    result = await setup_validation.capture_telegram_owner(
        token, timeout_seconds=max(5, min(body.timeout_seconds, 300)))
    if not result.get("ok"):
        raise HTTPException(400, result.get("error") or "No Telegram owner message was received")
    owner_id = str(result["user_id"])
    os.environ["TELEGRAM_ALLOWED_USER_IDS"] = owner_id
    settings = runtime_settings.load_settings()
    settings.telegram_owner_id = owner_id
    runtime_settings.save_settings(settings)
    return {"saved": True, "owner_id": owner_id, "status": _status()}


@router.post("/google/connect")
def start_google_connect(body: GoogleConnect, _: None = Depends(require_setup_token)):
    if body.source not in google_oauth.GOOGLE_SCOPES:
        raise HTTPException(400, "Unknown Google source")
    owner = runtime_settings.load_settings().owner
    try:
        result = google_oauth.start_connect(body.source, owner)
    except Exception as error:
        raise HTTPException(502, f"Could not start Google authorization ({type(error).__name__})") from None
    # The setup page may run inside a desktop webview where window.open is
    # blocked. Open the user's default browser from the local service instead.
    if result.get("url") and os.getenv("ORIN_SETUP_OPEN_BROWSER", "1") != "0":
        threading.Thread(target=webbrowser.open, args=(result["url"],), daemon=True).start()
    return result


@router.get("/google/status")
def google_connect_status(state: str, _: None = Depends(require_setup_token)):
    return google_oauth.connect_status(state)


@router.post("/google/grant")
def set_google_grant(body: GoogleGrant, _: None = Depends(require_setup_token)):
    capability = GOOGLE_WRITE_CAPABILITIES.get(body.source)
    if capability is None:
        raise HTTPException(400, "Source does not support prepared actions")
    owner = runtime_settings.load_settings().owner
    policy = _policy()
    if body.enabled:
        policy.grant(owner, capability, "write")
    else:
        policy.revoke(owner, capability, "write")
    return {"granted": body.enabled, "capability": capability, "status": _status()}


@router.post("/google/disconnect")
async def disconnect_google(source: str, _: None = Depends(require_setup_token)):
    if source not in google_oauth.GOOGLE_SCOPES:
        raise HTTPException(400, "Unknown Google source")
    owner = runtime_settings.load_settings().owner
    try:
        await google_oauth.disconnect(owner, source)
    except Exception as error:
        raise HTTPException(502, f"Could not disconnect Google ({type(error).__name__})") from None
    return {"disconnected": True, "status": _status()}


@router.post("/complete")
async def complete_setup(request: Request, _: None = Depends(require_setup_token)):
    settings = runtime_settings.load_settings()
    settings.setup_completed = True
    runtime_settings.save_settings(settings)
    runtime_settings.apply_settings_environment()
    callback = getattr(request.app.state, "on_setup_complete", None)
    if callback is not None:
        try:
            result = callback()
            if inspect.isawaitable(result):
                await result
        except Exception as error:
            return {"completed": True, "telegram_error": type(error).__name__, "status": _status()}
    return {"completed": True, "status": _status()}
