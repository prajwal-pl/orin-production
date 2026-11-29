"""Safe Telegram HTML rendering for task results and conversational replies."""

import html
import re


_URL_LINE = re.compile(r"^(?P<url>https?://\S+)(?P<rest>\s+.*)?$")
_INLINE_URL = re.compile(r"(https?://[^\s<]+)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
DEFAULT_LIMIT = 3800


def _link(url: str, label: str = "open") -> str:
    return f'<a href="{url}">{label}</a>'


def format_telegram_html(text: str) -> str:
    """Turn Orin's plain/Markdown-ish result text into safe Telegram HTML.

    The input is escaped first, so external titles and email addresses cannot
    inject tags. Bare URL lines are folded into the preceding bullet, which keeps
    briefing output readable instead of showing long raw URLs.
    """
    lines = [html.escape(line, quote=False) for line in text.replace("\r\n", "\n").split("\n")]
    output: list[str] = []
    for line in lines:
        stripped = line.strip()
        match = _URL_LINE.match(stripped) if stripped else None
        if match and output and output[-1].lstrip().startswith("• "):
            url = match.group("url")
            rest = (match.group("rest") or "").strip()
            body = output[-1].lstrip()[2:].strip()
            if body.endswith(":"):
                body = body[:-1].rstrip()
                replacement = f"• {_link(url, body)}"
            else:
                body = body.rstrip("—- ").rstrip()
                replacement = f"• {body} — {_link(url)}"
            if rest:
                replacement += f" {rest}"
            output[-1] = replacement
            continue
        if match:
            rest = (match.group("rest") or "").strip()
            line = _link(match.group("url"), "Open link")
            if rest:
                line += f" {rest}"
        else:
            line = _INLINE_URL.sub(lambda item: _link(item.group(1)), line)
        line = _BOLD.sub(r"<b>\1</b>", line)
        if line.lstrip().startswith("- "):
            indent = line[: len(line) - len(line.lstrip())]
            line = f"{indent}• {line.lstrip()[2:]}"
        output.append(line)
    rendered = "\n".join(output).strip()
    return re.sub(r"\n{3,}", "\n\n", rendered)


def split_telegram_text(text: str, limit: int = DEFAULT_LIMIT) -> list[str]:
    """Split a reply into Telegram-safe chunks without breaking lines mid-word."""
    remaining = text.strip()
    if not remaining:
        return []
    chunks: list[str] = []
    while len(remaining) > limit:
        cut = remaining.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = remaining.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        chunks.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip("\n")
    if remaining:
        chunks.append(remaining)
    return chunks
