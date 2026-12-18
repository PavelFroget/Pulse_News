"""Public Telegram channel parser.

Uses the public web preview (t.me/s/<channel>) without requiring Telegram API keys.
Can be completely enabled or disabled via settings.ENABLE_TELEGRAM_PARSING.
"""
import logging
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import httpx
from bs4 import BeautifulSoup

from backend.app.config import settings
from backend.parsers import url_guard

logger = logging.getLogger("pulsenews.telegram_parser")

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
}


def extract_channel_handle(raw_channel: str) -> str:
    """Normalizes channel representation to clean handle name."""
    clean = raw_channel.strip()
    clean = re.sub(r"^https?://", "", clean, flags=re.I)
    clean = re.sub(r"^t\.me/(s/)?", "", clean, flags=re.I)
    clean = clean.lstrip("@").rstrip("/")
    if "/" in clean:
        clean = clean.split("/")[0]
    return clean


def parse_telegram_detailed(channel: str) -> Tuple[List[Dict], Dict]:
    """Parses public Telegram channel preview and returns drafts with diagnostic details."""
    handle = extract_channel_handle(channel)
    if not handle:
        return [], {"error": "Не указан юзернейм или ссылка на Telegram-канал"}

    url = f"https://t.me/s/{handle}"
    logger.info("Fetching Telegram channel preview: %s", url)

    try:
        with httpx.Client(
            timeout=settings.DEFAULT_PARSE_TIMEOUT,
            follow_redirects=False,
            headers=DEFAULT_HEADERS,
        ) as client:
            response = url_guard.safe_http_get(client, url)
            if response.status_code == 429:
                logger.warning("Telegram rate limit (429) on %s", handle)
                return [], {
                    "error": "Telegram вернул 429 (Too Many Requests). Превышен лимит запросов.",
                    "status_code": 429,
                    "handle": handle,
                }
            if response.status_code == 404:
                return [], {
                    "error": f"Канал @{handle} не найден в Telegram (HTTP 404).",
                    "status_code": 404,
                    "handle": handle,
                }
            if response.status_code != 200:
                return [], {
                    "error": f"Ошибка ответа Telegram: HTTP {response.status_code}",
                    "status_code": response.status_code,
                    "handle": handle,
                }
            html = response.text
    except Exception as exc:
        logger.warning("Failed to connect to Telegram for @%s: %s", handle, exc)
        return [], {
            "error": f"Не удалось подключиться к t.me/s/{handle}: {exc}",
            "handle": handle,
        }

    soup = BeautifulSoup(html, "html.parser")

    # Extract channel info
    channel_title = ""
    title_node = soup.select_one(".tgme_channel_info_header_title")
    if title_node:
        channel_title = title_node.get_text(strip=True)

    channel_desc = ""
    desc_node = soup.select_one(".tgme_channel_info_description")
    if desc_node:
        channel_desc = desc_node.get_text(" ", strip=True)

    drafts: List[Dict] = []
    messages = soup.select("div.tgme_widget_message")

    for message in messages[:35]:
        text_node = message.select_one("div.tgme_widget_message_text")
        if not text_node:
            continue

        text = re.sub(r"\s+", " ", text_node.get_text(" ", strip=True)).strip()
        if len(text) < 30:
            continue

        post_id = message.get("data-post", "")
        post_num = post_id.split("/")[-1] if post_id else ""

        time_node = message.select_one("time")
        published = datetime.utcnow()
        if time_node and time_node.get("datetime"):
            try:
                published = datetime.fromisoformat(time_node["datetime"].replace("Z", "+00:00")).replace(tzinfo=None)
            except Exception:
                pass

        # Generate sensible title from first sentence / line
        lines = [line.strip() for line in text.split("\n") if line.strip()]
        first_line = lines[0] if lines else text
        if 15 <= len(first_line) <= 120:
            title = first_line
        else:
            title = text[:100].rsplit(" ", 1)[0] + "..." if len(text) > 100 else text

        post_url = f"https://t.me/{handle}/{post_num}" if post_num else f"https://t.me/{handle}"

        # Extract photo / image if available
        image_url = None
        photo_node = message.select_one(".tgme_widget_message_photo_wrap")
        if photo_node and photo_node.get("style"):
            m = re.search(r"background-image:\s*url\(['\"]?(https?://[^'\"]+)['\"]?\)", photo_node["style"])
            if m:
                image_url = m.group(1)
        if not image_url:
            img = message.select_one("img.tgme_widget_message_photo") or message.select_one("img")
            if img and img.get("src") and img["src"].startswith("http"):
                image_url = img["src"]

        drafts.append(
            {
                "title": title[:500],
                "content": text[: settings.MAX_TEXT_LENGTH],
                "snippet": text[:500],
                "image_url": image_url,
                "original_url": post_url,
                "published_at": published,
                "external_message_id": post_id or f"{handle}_{post_num}",
            }
        )

    return drafts, {
        "handle": handle,
        "channel_title": channel_title or handle,
        "channel_description": channel_desc,
        "items_count": len(drafts),
        "status_code": 200,
    }


def parse_telegram_channel(channel: str) -> List[Dict]:
    """Basic wrapper returning list of drafts."""
    drafts, _ = parse_telegram_detailed(channel)
    return drafts
