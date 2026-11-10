"""Public Telegram channel parser.

MVP uses the public web preview (t.me/s/<channel>) and does not require
Telegram API credentials. For private channels a bot-admin/API integration can
be plugged in via TELEGRAM_API_ID / TELEGRAM_API_HASH (post-MVP).
"""
import re
from datetime import datetime
from typing import Dict, List

import httpx
from bs4 import BeautifulSoup

from backend.app.config import settings


def parse_telegram_channel(channel: str) -> List[Dict]:
    handle = channel.strip().rstrip("/").split("/")[-1]
    url = f"https://t.me/s/{handle}"
    try:
        with httpx.Client(
            timeout=settings.DEFAULT_PARSE_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (compatible; PulseNewsBot/1.0)"},
        ) as client:
            response = client.get(url)
            if response.status_code != 200:
                return []
            html = response.text
    except Exception:
        return []

    soup = BeautifulSoup(html, "html.parser")
    drafts: List[Dict] = []
    for message in soup.select("div.tgme_widget_message")[:30]:
        text_node = message.select_one("div.tgme_widget_message_text")
        if not text_node:
            continue
        text = re.sub(r"\s+", " ", text_node.get_text(" ", strip=True)).strip()
        if len(text) < 40:
            continue

        post_id = message.get("data-post", "")
        time_node = message.select_one("time")
        published = datetime.utcnow()
        if time_node and time_node.get("datetime"):
            try:
                published = datetime.fromisoformat(time_node["datetime"].replace("Z", "+00:00")).replace(tzinfo=None)
            except ValueError:
                pass

        first_line = text.split("\n")[0][:120]
        title = first_line if 10 <= len(first_line) <= 120 else text[:100].rsplit(" ", 1)[0] + "..."

        drafts.append(
            {
                "title": title,
                "content": text[: settings.MAX_TEXT_LENGTH],
                "snippet": text[:280],
                "original_url": f"https://t.me/{handle}/{post_id.split('/')[-1]}" if post_id else f"https://t.me/{handle}",
                "published_at": published,
                "external_message_id": post_id,
            }
        )
    return drafts