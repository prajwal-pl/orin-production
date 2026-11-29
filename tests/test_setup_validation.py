"""Credential-free checks for first-run validation helpers."""

import httpx
import pytest

from orchestration.interfaces import setup_validation as validation


def mock(handler):
    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_openrouter_key_accepts_and_counts_models():
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.path == "/api/v1/key":
            assert request.headers["authorization"] == "Bearer sk-or-v1-secret"
            return httpx.Response(200, json={"data": {"label": "test", "is_free_tier": True}})
        assert request.url.path == "/api/v1/models"
        return httpx.Response(200, json={"data": [{"id": "a"}, {"id": "b"}, {"id": "c"}]})

    result = await validation.validate_openrouter("sk-or-v1-secret", transport=mock(handler))

    assert result == {"ok": True, "models": 3, "error": None}
    assert "sk-or-v1-secret" not in str(result)
    assert len(seen) == 2


@pytest.mark.asyncio
async def test_openrouter_rejects_bad_key_without_echoing_it():
    def handler(request):
        return httpx.Response(401, json={"error": {"message": "No auth credentials found"}})

    result = await validation.validate_openrouter("sk-or-v1-bad", transport=mock(handler))

    assert result["ok"] is False
    assert result["models"] is None
    assert "401" in result["error"]
    assert "sk-or-v1-bad" not in result["error"]


@pytest.mark.asyncio
async def test_openrouter_requires_a_key_without_network():
    def handler(request):  # pragma: no cover - must never run
        raise AssertionError("no request expected")

    result = await validation.validate_openrouter("   ", transport=mock(handler))

    assert result["ok"] is False
    assert result["error"]


@pytest.mark.asyncio
async def test_openrouter_model_count_is_best_effort():
    def handler(request):
        if request.url.path == "/api/v1/key":
            return httpx.Response(200, json={"data": {}})
        return httpx.Response(503, text="upstream unavailable")

    result = await validation.validate_openrouter("sk-or-v1-secret", transport=mock(handler))

    assert result == {"ok": True, "models": None, "error": None}


@pytest.mark.asyncio
async def test_openrouter_reports_timeouts_without_leaking_the_key():
    def handler(request):
        raise httpx.ReadTimeout("timed out for sk-or-v1-secret")

    result = await validation.validate_openrouter("sk-or-v1-secret", transport=mock(handler))

    assert result["ok"] is False
    assert "timed out" in result["error"].lower()
    assert "sk-or-v1-secret" not in result["error"]


@pytest.mark.asyncio
async def test_openrouter_truncates_long_error_bodies():
    def handler(request):
        return httpx.Response(502, text="<html>" + "x" * 5000 + "</html>")

    result = await validation.validate_openrouter("sk-or-v1-secret", transport=mock(handler))

    assert result["ok"] is False
    assert len(result["error"]) < 300
    assert result["error"].startswith("HTTP 502")


@pytest.mark.asyncio
async def test_ollama_lists_models_and_finds_requested_tag():
    def handler(request):
        assert str(request.url) == "http://127.0.0.1:11434/api/tags"
        return httpx.Response(
            200, json={"models": [{"name": "llama3:latest"}, {"name": "qwen2.5:7b"}]}
        )

    result = await validation.validate_ollama(
        "http://127.0.0.1:11434", "llama3", transport=mock(handler)
    )

    assert result == {"ok": True, "models": 2, "error": None}


@pytest.mark.asyncio
async def test_ollama_reports_missing_model():
    def handler(request):
        return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b"}]})

    result = await validation.validate_ollama(
        "http://127.0.0.1:11434", "llama3:8b", transport=mock(handler)
    )

    assert result["ok"] is False
    assert result["models"] == 1
    assert "llama3:8b" in result["error"]
    assert "1 model(s)" in result["error"]


@pytest.mark.asyncio
async def test_ollama_normalizes_bare_host_and_trailing_slash():
    def handler(request):
        assert str(request.url) == "http://box:11434/api/tags"
        return httpx.Response(200, json={"models": []})

    result = await validation.validate_ollama("box:11434/", transport=mock(handler))

    assert result == {"ok": True, "models": 0, "error": None}


@pytest.mark.asyncio
async def test_ollama_reports_unreachable_server():
    def handler(request):
        raise httpx.ConnectError("All connection attempts failed")

    result = await validation.validate_ollama("http://127.0.0.1:11434", transport=mock(handler))

    assert result["ok"] is False
    assert result["models"] is None
    assert "ConnectError" in result["error"]


@pytest.mark.asyncio
async def test_ollama_handles_non_json_and_error_status():
    def handler(request):
        return httpx.Response(404, text="404 page not found")

    result = await validation.validate_ollama("http://127.0.0.1:11434", transport=mock(handler))

    assert result["ok"] is False
    assert result["error"].startswith("HTTP 404")
    assert "404 page not found" in result["error"]


def test_ollama_presence_check_is_pure():
    ok, count, error = validation.validate_ollama_models(
        [{"name": "tinyllama:latest"}], "tinyllama"
    )
    assert (ok, count, error) == (True, 1, None)
    assert validation.validate_ollama_models("junk", None) == (True, 0, None)
    rejected, _, message = validation.validate_ollama_models([], "anything")
    assert rejected is False and "anything" in message


@pytest.mark.asyncio
async def test_telegram_token_reports_bot_username():
    def handler(request):
        assert request.url.path == "/bot12345:abc/getMe"
        return httpx.Response(200, json={"ok": True, "result": {"username": "orin_demo_bot"}})

    result = await validation.validate_telegram_token("12345:abc", transport=mock(handler))

    assert result == {"ok": True, "username": "orin_demo_bot", "error": None}


@pytest.mark.asyncio
async def test_telegram_token_rejection_hides_the_token():
    def handler(request):
        return httpx.Response(
            401, json={"ok": False, "error_code": 401, "description": "Unauthorized"}
        )

    result = await validation.validate_telegram_token("12345:abc", transport=mock(handler))

    assert result["ok"] is False
    assert result["username"] is None
    assert "401" in result["error"]
    assert "12345:abc" not in result["error"]


@pytest.mark.asyncio
async def test_telegram_token_requires_a_value_without_network():
    def handler(request):  # pragma: no cover - must never run
        raise AssertionError("no request expected")

    result = await validation.validate_telegram_token("", transport=mock(handler))

    assert result["ok"] is False
    assert result["error"]


@pytest.mark.asyncio
async def test_telegram_token_reports_transport_failure():
    def handler(request):
        raise httpx.ConnectError("failed for https://api.telegram.org/bot987:xyz/getMe")

    result = await validation.validate_telegram_token("987:xyz", transport=mock(handler))

    assert result["ok"] is False
    assert "987:xyz" not in result["error"]


@pytest.mark.asyncio
async def test_capture_owner_discards_backlog_before_polling():
    calls = []

    def handler(request):
        calls.append(dict(request.url.params))
        return httpx.Response(
            200,
            json={
                "ok": True,
                "result": [
                    {
                        "update_id": 500,
                        "message": {
                            "chat": {"type": "private", "id": 7},
                            "from": {"id": 7, "is_bot": False, "username": "old"},
                        },
                    }
                ],
            },
        )

    result = await validation.capture_telegram_owner(
        "12345:abc", timeout_seconds=0, transport=mock(handler), poll_interval=0
    )

    assert calls == [{"offset": "-1", "limit": "1", "timeout": "0"}]
    assert result["ok"] is False
    assert result["user_id"] is None
    assert "timeout" in result["error"].lower()


@pytest.mark.asyncio
async def test_capture_owner_returns_first_private_human_message():
    calls = []

    def handler(request):
        calls.append(dict(request.url.params))
        if len(calls) == 1:
            return httpx.Response(200, json={"ok": True, "result": []})
        if len(calls) == 2:
            return httpx.Response(
                200,
                json={
                    "ok": True,
                    "result": [
                        {
                            "update_id": 10,
                            "message": {
                                "chat": {"type": "group", "id": -100},
                                "from": {"id": 99, "is_bot": False, "username": "groupie"},
                            },
                        },
                        {
                            "update_id": 11,
                            "message": {
                                "chat": {"type": "private", "id": -5},
                                "from": {"id": -5, "is_bot": True, "username": "helper_bot"},
                            },
                        },
                    ],
                },
            )
        return httpx.Response(
            200,
            json={
                "ok": True,
                "result": [
                    {
                        "update_id": 12,
                        "message": {
                            "chat": {"type": "private", "id": 424242},
                            "from": {"id": 424242, "is_bot": False, "username": "alice"},
                            "text": "hi",
                        },
                    }
                ],
            },
        )

    result = await validation.capture_telegram_owner(
        "12345:abc", timeout_seconds=5, transport=mock(handler), poll_interval=0
    )

    assert result == {"ok": True, "user_id": 424242, "username": "alice", "error": None}
    assert calls[0]["offset"] == "-1"
    assert calls[1]["offset"] == "0"
    assert calls[2]["offset"] == "12"
    assert "12345:abc" not in str(result)


@pytest.mark.asyncio
async def test_capture_owner_accepts_missing_username():
    def handler(request):
        if dict(request.url.params).get("offset") == "-1":
            return httpx.Response(200, json={"ok": True, "result": []})
        return httpx.Response(
            200,
            json={
                "ok": True,
                "result": [
                    {
                        "update_id": 1,
                        "message": {
                            "chat": {"type": "private", "id": 8},
                            "from": {"id": 8, "is_bot": False},
                        },
                    }
                ],
            },
        )

    result = await validation.capture_telegram_owner(
        "12345:abc", timeout_seconds=5, transport=mock(handler), poll_interval=0
    )

    assert result == {"ok": True, "user_id": 8, "username": None, "error": None}


@pytest.mark.asyncio
async def test_capture_owner_explains_webhook_conflict():
    def handler(request):
        return httpx.Response(
            409,
            json={
                "ok": False,
                "error_code": 409,
                "description": "Conflict: can't use getUpdates method while webhook is active",
            },
        )

    result = await validation.capture_telegram_owner(
        "12345:abc", timeout_seconds=5, transport=mock(handler), poll_interval=0
    )

    assert result["ok"] is False
    assert "webhook" in result["error"].lower()
    assert "12345:abc" not in result["error"]


@pytest.mark.asyncio
async def test_capture_owner_explains_webhook_conflict_after_backlog_discard():
    calls = []

    def handler(request):
        calls.append(dict(request.url.params))
        if len(calls) == 1:
            return httpx.Response(200, json={"ok": True, "result": []})
        return httpx.Response(409, json={"ok": False, "error_code": 409, "description": "Conflict"})

    result = await validation.capture_telegram_owner(
        "12345:abc", timeout_seconds=5, transport=mock(handler), poll_interval=0
    )

    assert result["ok"] is False
    assert "webhook" in result["error"].lower()


@pytest.mark.asyncio
async def test_capture_owner_reports_invalid_token():
    def handler(request):
        return httpx.Response(
            401, json={"ok": False, "error_code": 401, "description": "Unauthorized"}
        )

    result = await validation.capture_telegram_owner(
        "12345:abc", timeout_seconds=5, transport=mock(handler), poll_interval=0
    )

    assert result["ok"] is False
    assert "401" in result["error"]
    assert "12345:abc" not in result["error"]


@pytest.mark.asyncio
async def test_capture_owner_requires_a_token_without_network():
    def handler(request):  # pragma: no cover - must never run
        raise AssertionError("no request expected")

    result = await validation.capture_telegram_owner("  ", transport=mock(handler))

    assert result["ok"] is False
    assert result["user_id"] is None
    assert result["error"]


@pytest.mark.asyncio
async def test_capture_owner_survives_transport_errors():
    def handler(request):
        raise httpx.ConnectError("boom for bot12345:abc")

    result = await validation.capture_telegram_owner(
        "12345:abc", timeout_seconds=5, transport=mock(handler), poll_interval=0
    )

    assert result["ok"] is False
    assert "12345:abc" not in result["error"]
