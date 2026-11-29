"""Telegram HTML rendering for task results and briefing output."""

from unittest.mock import AsyncMock

import pytest
from telegram.error import BadRequest

from orchestration.interfaces.telegram import bot
from orchestration.interfaces.telegram.format import format_telegram_html, split_telegram_text


def test_briefing_headings_links_and_escaping():
    sample = (
        "**Calendar**\n"
        "- Orin E2E test — safe to delete:\n"
        "https://www.google.com/calendar/event?eid=abc&x=1\n\n"
        "**Gmail**\n"
        "- First stream — Twitch <marketing@twitch.tv> —\n"
        "https://mail.google.com/mail/u/0/#inbox/123 (Sun, 29 Nov 2026)\n"
        "Read-only briefing: 22 items"
    )
    rendered = format_telegram_html(sample)
    assert "<b>Calendar</b>" in rendered and "<b>Gmail</b>" in rendered
    assert '<a href="https://www.google.com/calendar/event?eid=abc&amp;x=1">Orin E2E test — safe to delete</a>' in rendered
    assert "&lt;marketing@twitch.tv&gt;" in rendered
    assert "<marketing@twitch.tv>" not in rendered
    assert "https://mail.google.com/mail/u/0/#inbox/123" in rendered
    assert "(Sun, 29 Nov 2026)" in rendered


def test_plain_url_and_inline_url_are_linked():
    rendered = format_telegram_html(
        "See https://example.com/path and https://example.org/report\n"
        "https://example.net/standalone"
    )
    assert '<a href="https://example.com/path">open</a>' in rendered
    assert '<a href="https://example.org/report">open</a>' in rendered
    assert '<a href="https://example.net/standalone">Open link</a>' in rendered


def test_split_telegram_text_is_bounded_and_preserves_content():
    text = "\n".join(f"- item {index} " + "x" * 80 for index in range(100))
    chunks = split_telegram_text(text, limit=500)
    assert len(chunks) > 1
    assert all(0 < len(chunk) <= 500 for chunk in chunks)
    assert "item 0" in chunks[0]
    assert "item 99" in chunks[-1]


@pytest.mark.asyncio
async def test_safe_reply_sends_html_and_falls_back_to_plain(monkeypatch):
    message = AsyncMock()
    await bot.safe_reply(message, "**Hello**\nhttps://example.com")
    assert message.reply_text.await_args.kwargs["parse_mode"] == "HTML"
    assert "<b>Hello</b>" in message.reply_text.await_args.args[0]

    failing = AsyncMock(side_effect=[BadRequest("can't parse entities"), None])
    message = AsyncMock()
    message.reply_text = failing
    await bot.safe_reply(message, "**Hello**")
    assert failing.await_count == 2
    assert failing.await_args_list[1].args[0] == "**Hello**"
