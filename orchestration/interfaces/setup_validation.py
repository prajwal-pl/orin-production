"""First-run credential validation for OpenRouter, Ollama, and Telegram.

These helpers back the setup flow. They only read provider state: no grants are
created, no messages are sent, and no configuration is written. Every result is
a plain dict so the callers can render it directly.

Secrets never leave the process: API keys and bot tokens are scrubbed from any
provider or transport error text that is returned, and nothing is logged here.

Each coroutine takes an optional ``transport`` keyword (an
``httpx.AsyncBaseTransport``). Production callers omit it; tests pass an
``httpx.MockTransport`` so the suite never touches the network.
"""

import asyncio
import json
import time
from typing import Any

import httpx

from orchestration.core.context import redact_text


OPENROUTER_KEY_URL = "https://openrouter.ai/api/v1/key"
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
TELEGRAM_API_URL = "https://api.telegram.org"
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"

REQUEST_TIMEOUT_SECONDS = 10.0
OWNER_POLL_INTERVAL_SECONDS = 2.0
OWNER_LONG_POLL_SECONDS = 0
OWNER_POLL_LIMIT = 100
_ERROR_DETAIL_LIMIT = 200

__all__ = [
    "capture_telegram_owner",
    "validate_ollama",
    "validate_openrouter",
    "validate_telegram_token",
]


def _scrub(text: str, *secrets: str) -> str:
    """Remove known secrets and credential-shaped text from provider output."""
    cleaned = redact_text(str(text))
    for secret in secrets:
        if secret:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned.strip()


def _detail_from_payload(payload: Any) -> str:
    """Extract a human-readable provider message from a JSON error body."""
    if not isinstance(payload, dict):
        return ""
    for key in ("error", "description", "message", "detail"):
        value = payload.get(key)
        if isinstance(value, dict):
            value = value.get("message") or value.get("detail") or value.get("code")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


def _response_error(response: httpx.Response, *secrets: str) -> str:
    """A bounded, redacted provider error string with the HTTP status."""
    detail = ""
    try:
        detail = _detail_from_payload(response.json())
    except ValueError:
        detail = ""
    if not detail:
        detail = _scrub(response.text, *secrets)
        if len(detail) > _ERROR_DETAIL_LIMIT:
            detail = detail[:_ERROR_DETAIL_LIMIT] + "..."
    message = f"HTTP {response.status_code}"
    if detail:
        message = f"{message}: {detail}"
    return _scrub(message, *secrets)


def _transport_error(error: Exception, *secrets: str) -> str:
    """Describe a transport failure without leaking the request URL or token."""
    if isinstance(error, httpx.TimeoutException):
        return "The request timed out."
    detail = _scrub(str(error), *secrets)[:_ERROR_DETAIL_LIMIT]
    name = type(error).__name__
    return f"{name}: {detail}" if detail else name


def _json_object(response: httpx.Response) -> dict:
    try:
        payload = response.json()
    except ValueError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _client(transport: httpx.AsyncBaseTransport | None, timeout: float) -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=timeout, follow_redirects=False, transport=transport)


async def _count_openrouter_models(
    transport: httpx.AsyncBaseTransport | None, api_key: str
) -> int | None:
    """Best-effort count of the catalogue the key can reach.

    ``/api/v1/key`` reports key limits but not the catalogue, so the public
    model list is read separately. A failure here does not fail validation.
    """
    try:
        async with _client(transport, REQUEST_TIMEOUT_SECONDS) as client:
            response = await client.get(
                OPENROUTER_MODELS_URL,
                headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
            )
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None
    data = _json_object(response).get("data")
    if not isinstance(data, list):
        return None
    return len(data)


async def validate_openrouter(
    api_key: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> dict:
    """Check an OpenRouter API key with ``GET /api/v1/key``.

    Returns ``{"ok": bool, "models": int | None, "error": str | None}`` where
    ``models`` is the size of the reachable catalogue when it could be read.
    """
    key = (api_key or "").strip()
    result: dict[str, Any] = {"ok": False, "models": None, "error": None}
    if not key:
        result["error"] = "An OpenRouter API key is required."
        return result
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    try:
        async with _client(transport, REQUEST_TIMEOUT_SECONDS) as client:
            response = await client.get(OPENROUTER_KEY_URL, headers=headers)
    except httpx.HTTPError as error:
        result["error"] = _transport_error(error, key)
        return result
    if response.status_code != 200:
        result["error"] = _response_error(response, key)
        return result
    result["ok"] = True
    result["models"] = await _count_openrouter_models(transport, key)
    return result


def _normalize_ollama_base(base_url: str | None) -> str:
    base = (base_url or "").strip() or DEFAULT_OLLAMA_BASE_URL
    if "://" not in base:
        base = f"http://{base}"
    return base.rstrip("/")


def _ollama_names(models: Any) -> list[str]:
    names: list[str] = []
    if not isinstance(models, list):
        return names
    for item in models:
        if isinstance(item, dict):
            name = item.get("name") or item.get("model")
            if isinstance(name, str) and name.strip():
                names.append(name.strip())
    return names


def _normalize_ollama_model(name: str) -> str:
    wanted = name.strip()
    return wanted if ":" in wanted else f"{wanted}:latest"


def validate_ollama_models(
    models: Any, model: str | None
) -> tuple[bool, int, str | None]:
    """Pure check of a ``/api/tags`` model list against an optional tag.

    Returns ``(ok, count, error)`` so presence can be reasoned about without
    HTTP.
    """
    names = _ollama_names(models)
    if model and model.strip():
        wanted = _normalize_ollama_model(model)
        present = any(_normalize_ollama_model(name) == wanted for name in names)
        if not present:
            return False, len(names), (
                f"Model '{model.strip()}' is not installed in Ollama "
                f"({len(names)} model(s) available)."
            )
    return True, len(names), None


async def validate_ollama(
    base_url: str,
    model: str | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> dict:
    """Check a local Ollama server with ``GET {base}/api/tags``.

    When ``model`` is given the served tags are also checked. Returns
    ``{"ok": bool, "models": int | None, "error": str | None}``.
    """
    base = _normalize_ollama_base(base_url)
    result: dict[str, Any] = {"ok": False, "models": None, "error": None}
    try:
        async with _client(transport, REQUEST_TIMEOUT_SECONDS) as client:
            response = await client.get(f"{base}/api/tags", headers={"Accept": "application/json"})
    except httpx.HTTPError as error:
        result["error"] = _transport_error(error)
        return result
    if response.status_code != 200:
        result["error"] = _response_error(response)
        return result
    ok, count, error = validate_ollama_models(_json_object(response).get("models"), model)
    result.update(ok=ok, models=count, error=error)
    return result


def _telegram_url(token: str, method: str) -> str:
    return f"{TELEGRAM_API_URL}/bot{token}/{method}"


def _telegram_webhook_error(response: httpx.Response, token: str) -> str:
    detail = _detail_from_payload(_json_object(response))
    message = "Telegram is receiving updates through a webhook, so getUpdates is unavailable."
    if detail:
        message = f"{message} {_scrub(detail, token)}"
    return message


async def validate_telegram_token(
    token: str, *, transport: httpx.AsyncBaseTransport | None = None
) -> dict:
    """Check a Telegram bot token with ``getMe``.

    Returns ``{"ok": bool, "username": str | None, "error": str | None}``.
    """
    value = (token or "").strip()
    result: dict[str, Any] = {"ok": False, "username": None, "error": None}
    if not value:
        result["error"] = "A Telegram bot token is required."
        return result
    try:
        async with _client(transport, REQUEST_TIMEOUT_SECONDS) as client:
            response = await client.get(_telegram_url(value, "getMe"))
    except httpx.HTTPError as error:
        result["error"] = _transport_error(error, value)
        return result
    payload = _json_object(response)
    if response.status_code != 200 or not payload.get("ok"):
        result["error"] = _response_error(response, value)
        return result
    user = payload.get("result")
    if not isinstance(user, dict) or not user.get("username"):
        result["error"] = "Telegram accepted the token but returned no bot username."
        return result
    result["ok"] = True
    result["username"] = str(user["username"])
    return result


def _update_offset(updates: Any) -> int | None:
    """The next ``getUpdates`` offset after a batch, or ``None`` if empty."""
    if not isinstance(updates, list):
        return None
    ids = [
        update["update_id"]
        for update in updates
        if isinstance(update, dict) and isinstance(update.get("update_id"), int)
    ]
    return max(ids) + 1 if ids else None


def _private_sender(updates: Any) -> tuple[int, str | None] | None:
    """The first private-chat sender in a batch, ignoring bots."""
    if not isinstance(updates, list):
        return None
    for update in sorted(
        (item for item in updates if isinstance(item, dict)),
        key=lambda item: item.get("update_id") or 0,
    ):
        message = update.get("message") or update.get("edited_message")
        if not isinstance(message, dict):
            continue
        chat = message.get("chat") if isinstance(message.get("chat"), dict) else {}
        sender = message.get("from") if isinstance(message.get("from"), dict) else {}
        if chat.get("type") != "private" or sender.get("is_bot"):
            continue
        user_id = sender.get("id") or chat.get("id")
        if isinstance(user_id, int):
            username = sender.get("username")
            return user_id, str(username) if isinstance(username, str) else None
    return None


async def capture_telegram_owner(
    token: str,
    timeout_seconds: int = 60,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
    poll_interval: float = OWNER_POLL_INTERVAL_SECONDS,
) -> dict:
    """Wait for the first private-chat message and report its sender.

    The pending backlog is discarded first (``getUpdates`` with ``offset=-1``
    then confirming the newest update) so an old message cannot be mistaken for
    the owner. Polling then returns the first real user who messages the bot.

    Returns ``{"ok": bool, "user_id": int | None, "username": str | None,
    "error": str | None}``. A webhook (HTTP 409), an invalid token, and the
    timeout are reported as ``ok=False`` with an explanation.
    """
    value = (token or "").strip()
    result: dict[str, Any] = {"ok": False, "user_id": None, "username": None, "error": None}
    if not value:
        result["error"] = "A Telegram bot token is required."
        return result
    url = _telegram_url(value, "getUpdates")
    deadline = time.monotonic() + max(0.0, float(timeout_seconds))
    next_offset = 0
    try:
        async with _client(transport, REQUEST_TIMEOUT_SECONDS) as client:
            discard = await client.get(
                url, params={"offset": -1, "limit": 1, "timeout": OWNER_LONG_POLL_SECONDS}
            )
            if discard.status_code == 409:
                result["error"] = _telegram_webhook_error(discard, value)
                return result
            if discard.status_code != 200:
                result["error"] = _response_error(discard, value)
                return result
            discarded = _update_offset(_json_object(discard).get("result"))
            if discarded is not None:
                next_offset = discarded
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                poll = await client.get(
                    url,
                    params={
                        "offset": next_offset,
                        "limit": OWNER_POLL_LIMIT,
                        "timeout": OWNER_LONG_POLL_SECONDS,
                        "allowed_updates": json.dumps(["message"]),
                    },
                )
                if poll.status_code == 409:
                    result["error"] = _telegram_webhook_error(poll, value)
                    return result
                if poll.status_code != 200:
                    result["error"] = _response_error(poll, value)
                    return result
                updates = _json_object(poll).get("result")
                offset = _update_offset(updates)
                if offset is not None:
                    next_offset = offset
                sender = _private_sender(updates)
                if sender is not None:
                    result.update(ok=True, user_id=sender[0], username=sender[1])
                    return result
                await asyncio.sleep(min(max(poll_interval, 0.0), max(remaining, 0.0)))
    except httpx.HTTPError as error:
        result["error"] = _transport_error(error, value)
        return result
    result["error"] = (
        "No private message arrived before the timeout. Send a message to the bot "
        "and try again."
    )
    return result
