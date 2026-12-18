"""Read broadcast channel posts via Telegram MTProto or the public web preview."""
import asyncio
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from bs4 import BeautifulSoup, Comment, NavigableString
from telethon import TelegramClient, errors as telegram_errors, types
from telethon.sessions import StringSession

from backend.app.config import settings
from backend.parsers import url_guard

logger = logging.getLogger("pulsenews.telegram_parser")

_AUTH_ERRORS = tuple(
    cls for name in (
        "AuthKeyError", "AuthKeyUnregisteredError", "AuthKeyInvalidError", "SessionRevokedError",
        "SessionExpiredError", "UnauthorizedError", "UserDeactivatedError", "UserDeactivatedBanError",
        "PhoneNumberBannedError",
    ) if (cls := getattr(telegram_errors, name, None))
)

_HOSTS = {"t.me", "telegram.me", "www.t.me", "www.telegram.me"}
_HANDLE = re.compile(r"[A-Za-z0-9_]{1,32}")
_MEDIA_TITLES = {
    "photo": "Фото", "video": "Видео", "animation": "Анимация", "audio": "Аудио",
    "voice": "Голосовое сообщение", "document": "Документ", "poll": "Опрос", "webpage": "Ссылка",
}
_HTML_ENTITIES = {
    "a": "text_link", "b": "bold", "strong": "bold", "i": "italic", "em": "italic",
    "u": "underline", "s": "strikethrough", "code": "code", "pre": "pre", "blockquote": "blockquote",
}
_API_ENTITIES = {
    "Bold", "Italic", "Underline", "Strike", "Spoiler", "Code", "Pre", "Blockquote", "Url", "TextUrl",
    "Hashtag", "Mention",
}
_NESTED_PREVIEWS = {
    "tgme_widget_message_reply", "tgme_widget_message_forwarded_from", "tgme_widget_message_author",
    "tgme_widget_message_link_preview", "tgme_widget_message_footer",
}


def extract_channel_handle(raw_channel: str) -> str:
    clean = raw_channel.strip()
    if "://" in clean or "/" in clean:
        try:
            url = urlsplit(clean if "://" in clean else f"https://{clean}")
        except ValueError:
            return ""
        if url.scheme not in {"http", "https"} or url.hostname not in _HOSTS or url.username is not None:
            return ""
        parts = url.path.strip("/").split("/")
        if parts[0] == "s" and len(parts) > 1:
            parts = parts[1:]
        if not (len(parts) == 1 or (len(parts) == 2 and parts[1].isascii() and parts[1].isdigit())):
            return ""
        clean = parts[0]
    clean = clean.removeprefix("@")
    return clean.lower() if _HANDLE.fullmatch(clean) else ""


def telegram_message_id(value: str | None, handle: str) -> int | None:
    match = re.fullmatch(rf"(?:{re.escape(handle)}[/_])?([1-9][0-9]{{0,9}})", value or "", re.IGNORECASE)
    message_id = int(match[1]) if match else 0
    return message_id if 0 < message_id <= 2_147_483_647 else None


def _http_url(value: str | None) -> str | None:
    if not value or len(value) > 1000 or any(ch.isspace() for ch in value) or "\\" in value:
        return None
    try:
        url = urlsplit(value)
        if url.scheme in {"http", "https"} and url.hostname and url.username is None and url.port != 0:
            return value
    except ValueError:
        pass
    return None


def _utf16_length(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _make_draft(handle, message_id, text, date, entities, media, forward_origin=None):
    text = text[:settings.MAX_TEXT_LENGTH]
    if not text.strip() and not media:
        return None
    if media and text.strip():
        post_kind = "caption"
    elif media:
        post_kind = "media"
    else:
        post_kind = "text"
    first_line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    title = first_line[:120]
    if len(first_line) > 120:
        title = (title.rsplit(" ", 1)[0] or title) + "…"
    if not title:
        title = f"{_MEDIA_TITLES.get(media[0]['type'], 'Медиа')} из Telegram"
    if date and date.tzinfo is not None:
        date = date.astimezone(timezone.utc).replace(tzinfo=None)
    text_length = _utf16_length(text)
    return {
        "title": title,
        "content": text,
        "snippet": text.strip()[:500] or title,
        "image_url": next((item["url"] for item in media if item["type"] == "photo" and item.get("url")), None),
        "original_url": f"https://t.me/{handle}/{message_id}",
        "published_at": date or datetime.utcnow(),
        "external_message_id": f"{handle}/{message_id}",
        "telegram_metadata": {
            "entities": [item for item in entities if 0 <= item["offset"] < item["offset"] + item["length"] <= text_length],
            "media": media,
            # Only a coarse origin type is stored; sender IDs, usernames and titles are never copied.
            "forward_origin": forward_origin,
            "post_kind": post_kind,
        },
        "deleted": False,
    }


def _post_nodes(message, selector):
    for node in message.select(selector):
        for parent in node.parents:
            if parent is message:
                yield node
                break
            classes = set(parent.get("class", []))
            if classes & _NESTED_PREVIEWS or "tgme_widget_message" in classes:
                break


def _preview_text(node):
    chunks, entities = [], []
    length = 0

    def visit(child):
        nonlocal length
        if isinstance(child, Comment) or child.name in {"script", "style"}:
            return
        if isinstance(child, NavigableString) or child.name == "br":
            text = str(child) if isinstance(child, NavigableString) else "\n"
            chunks.append(text)
            length += _utf16_length(text)
            return
        offset = length
        for nested in child.children:
            visit(nested)
        entity_type = _HTML_ENTITIES.get(child.name)
        if "tg-spoiler" in child.get("class", []):
            entity_type = "spoiler"
        if entity_type and length > offset:
            url = _http_url(child.get("href")) if entity_type == "text_link" else None
            if entity_type != "text_link" or url:
                entities.append({"type": entity_type, "offset": offset, "length": length - offset, "url": url})

    if node is not None:
        visit(node)
    return "".join(chunks), entities


def _preview_media(message):
    media = []
    for node in _post_nodes(message, ".tgme_widget_message_photo_wrap, img.tgme_widget_message_photo"):
        match = re.search(r"url\(['\"]?([^'\")]+)['\"]?\)", node.get("style", ""))
        url = _http_url(node.get("src") or (match[1] if match else None))
        media.append({"type": "photo", "url": url})
    for selector, kind in (
        (".tgme_widget_message_video_wrap, video.tgme_widget_message_video", "video"),
        (".tgme_widget_message_voice", "voice"),
        (".tgme_widget_message_document_wrap", "document"),
        (".tgme_widget_message_poll", "poll"),
    ):
        if next(_post_nodes(message, selector), None) is not None:
            media.append({"type": kind, "url": None})
    return media


def _parse_preview(handle: str, limit: int):
    with httpx.Client(timeout=settings.DEFAULT_PARSE_TIMEOUT, follow_redirects=False) as client:
        response = url_guard.safe_http_get(client, f"https://t.me/s/{handle}")
    if getattr(response, "is_redirect", False):
        return [], {"error": f"Публичный предпросмотр @{handle} недоступен. Проверьте актуальный адрес канала.",
                    "status_code": response.status_code, "handle": handle}
    if response.status_code != 200:
        return [], {"error": f"Ошибка публичного предпросмотра Telegram: HTTP {response.status_code}",
                    "status_code": response.status_code, "handle": handle}

    soup = BeautifulSoup(response.text, "html.parser")
    title = soup.select_one(".tgme_channel_info_header_title")
    drafts = []
    messages = soup.select("div.tgme_widget_message[data-post]")
    if not title and not messages:
        return [], {"error": f"Страница @{handle} не содержит публичной ленты Telegram.",
                    "status_code": response.status_code, "handle": handle}
    for message in messages:
        channel, _, post = message["data-post"].partition("/")
        message_id = telegram_message_id(post, handle) if channel.lower() == handle else None
        if message_id is None:
            continue
        text, entities = _preview_text(next(_post_nodes(message, ".tgme_widget_message_text"), None))
        time_node = message.select_one("time[datetime]")
        try:
            date = datetime.fromisoformat(time_node["datetime"]) if time_node else None
        except ValueError:
            date = None
        media = _preview_media(message)
        origin = ({"type": "channel", "forwarded": True}
                  if next(_post_nodes(message, ".tgme_widget_message_forwarded_from"), None) is not None else None)
        draft = _make_draft(handle, message_id, text, date, entities, media, origin)
        if draft is not None:
            drafts.append(draft)
    drafts = drafts[-limit:]
    return drafts, {"handle": handle, "provider": "preview", "items_count": len(drafts),
                    "channel_title": title.get_text(strip=True) if title else handle, "status_code": 200}


def _api_media(media):
    if isinstance(media, types.MessageMediaPhoto) and isinstance(media.photo, types.Photo):
        return [{"type": "photo", "url": None}]
    if isinstance(media, types.MessageMediaDocument) and isinstance(media.document, types.Document):
        mime = media.document.mime_type or ""
        kind = mime.split("/", 1)[0] if mime.startswith(("audio/", "video/")) else "document"
        if any(isinstance(attr, types.DocumentAttributeAudio) and attr.voice for attr in media.document.attributes):
            kind = "voice"
        if any(isinstance(attr, types.DocumentAttributeAnimated) for attr in media.document.attributes):
            kind = "animation"
        return [{"type": kind, "url": None}]
    if isinstance(media, types.MessageMediaPoll):
        return [{"type": "poll", "url": None}]
    if isinstance(media, types.MessageMediaWebPage):
        return [{"type": "webpage", "url": _http_url(getattr(media.webpage, "url", None))}]
    return []


def _api_forward_origin(message):
    """Keep only a coarse origin category; never persist fwd_from IDs or display names."""
    forward = getattr(message, "fwd_from", None)
    if forward is None:
        return None
    from_id = getattr(forward, "from_id", None)
    if isinstance(from_id, types.PeerChannel) or getattr(forward, "channel_post", None):
        origin_type = "channel"
    elif isinstance(from_id, types.PeerChat):
        origin_type = "chat"
    elif isinstance(from_id, types.PeerUser):
        origin_type = "hidden_user"
    else:
        origin_type = "unknown"
    return {"type": origin_type, "forwarded": True}


def _api_post(handle, message):
    if not isinstance(message, types.Message) or not message.post:
        return None
    entities = []
    for entity in message.entities or []:
        name = type(entity).__name__.removeprefix("MessageEntity")
        if name not in _API_ENTITIES:
            continue  # Includes MentionName, which contains a Telegram user ID.
        url = _http_url(entity.url) if name == "TextUrl" else None
        if name != "TextUrl" or url:
            kind = {"Url": "url", "TextUrl": "text_link", "Strike": "strikethrough"}.get(name, name.lower())
            entities.append({"type": kind, "offset": entity.offset, "length": entity.length, "url": url})
    # Telegram puts captions in the same field as text posts. Never store fwd_from sender details;
    # _api_forward_origin returns only a coarse type without identifiers or names.
    return _make_draft(
        handle, message.id, message.message or "", message.date, entities, _api_media(message.media),
        _api_forward_origin(message),
    )


async def _parse_api(handle, limit, since_id, known_post_ids, gap_ids=None):
    client = TelegramClient(
        StringSession(settings.TELEGRAM_SESSION.get_secret_value()),
        settings.TELEGRAM_API_ID, settings.TELEGRAM_API_HASH.get_secret_value(),
        timeout=settings.DEFAULT_PARSE_TIMEOUT, request_retries=1, connection_retries=1,
        flood_sleep_threshold=0, receive_updates=False,
    )
    try:
        async with asyncio.timeout(max(30, settings.DEFAULT_PARSE_TIMEOUT * 4)):
            await client.connect()
            if not await client.is_user_authorized():
                return [], {"error": "Сессия Telegram не авторизована", "handle": handle, "auth_error": True}
            channel = await client.get_entity(f"@{handle}")
            if not isinstance(channel, types.Channel) or not channel.broadcast:
                return [], {"error": "Источник не является вещательным Telegram-каналом", "handle": handle}

            posts = await client.get_messages(channel, min_id=since_id, reverse=bool(since_id), limit=limit)
            drafts = [draft for post in posts if (draft := _api_post(handle, post)) is not None]
            filled_gap_ids = []
            if gap_ids:
                for offset in range(0, len(gap_ids), 100):
                    batch = list(gap_ids[offset:offset + 100])
                    found = await client.get_messages(channel, ids=batch)
                    if len(found) != len(batch):
                        raise ValueError("Incomplete Telegram gap lookup")
                    for message_id, post in zip(batch, found):
                        if post is not None and post.id != message_id:
                            raise ValueError("Mismatched Telegram message ID")
                        if post is None or isinstance(post, types.MessageEmpty):
                            continue
                        draft = _api_post(handle, post)
                        if draft is not None:
                            drafts.append(draft)
                            filled_gap_ids.append(message_id)
            # Only an explicit lookup of stored IDs can confirm deletion. Gaps in history prove nothing.
            present = {post.id for post in posts if isinstance(post, types.Message)}
            to_check = sorted(known_post_ids - present)
            deleted_ids = []
            for offset in range(0, len(to_check), 100):
                ids = to_check[offset:offset + 100]
                found = await client.get_messages(channel, ids=ids)
                if len(found) != len(ids):
                    raise ValueError("Incomplete Telegram lookup")
                for message_id, post in zip(ids, found):
                    if post is not None and post.id != message_id:
                        raise ValueError("Mismatched Telegram message ID")
                    if post is None or isinstance(post, types.MessageEmpty):
                        deleted_ids.append(message_id)

            return drafts, {"handle": handle, "provider": "mtproto", "channel_title": channel.title,
                            "items_count": len(drafts), "deleted_post_ids": deleted_ids,
                            "filled_gap_ids": filled_gap_ids}
    finally:
        await client.disconnect()


def parse_telegram_detailed(
    channel: str, *, use_api: bool = False, since_id: int = 0,
    known_post_ids: set[int] | None = None, limit: int | None = None,
    gap_ids: set[int] | list[int] | None = None,
) -> tuple[list[dict], dict]:
    handle = extract_channel_handle(channel)
    if not handle:
        return [], {"error": "Укажите имя или ссылку на публичный Telegram-канал"}
    limit = min(limit, settings.TELEGRAM_FETCH_LIMIT) if limit and limit > 0 else settings.TELEGRAM_FETCH_LIMIT
    auth = settings.TELEGRAM_API_ID, settings.TELEGRAM_API_HASH, settings.TELEGRAM_SESSION
    try:
        if use_api and any(auth):
            if not all(auth):
                return [], {"error": "Настройте TELEGRAM_API_ID, TELEGRAM_API_HASH и TELEGRAM_SESSION", "handle": handle}
            pending_gaps = sorted(gap_ids) if gap_ids else None
            return asyncio.run(_parse_api(handle, limit, since_id, known_post_ids or set(), pending_gaps))
        return _parse_preview(handle, limit)
    except telegram_errors.FloodWaitError as error:
        seconds = max(1, int(getattr(error, "seconds", 1) or 1))
        logger.warning("Telegram FloodWait for @%s: retry after %d seconds", handle, seconds)
        return [], {"error": "Telegram ограничил частоту запросов", "handle": handle,
                    "flood_wait": True, "retry_after": seconds}
    except _AUTH_ERRORS as error:
        logger.warning("Telegram authorization failed for @%s (%s)", handle, type(error).__name__)
        return [], {"error": "Ошибка авторизации Telegram", "handle": handle,
                    "auth_error": True, "error_code": type(error).__name__}
    except Exception as error:
        logger.warning("Telegram fetch failed for @%s (%s)", handle, type(error).__name__)
        return [], {"error": "Не удалось получить посты Telegram", "handle": handle}


def parse_telegram_channel(channel: str) -> list[dict]:
    drafts, _ = parse_telegram_detailed(channel)
    return drafts
