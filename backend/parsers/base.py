"""Base parser architecture with rate limiting, retries, exponential backoff and source-specific implementations."""
import abc
import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from backend.app.config import settings
from backend.parsers import url_guard

logger = logging.getLogger("pulsenews.parsers.base")

DEFAULT_USER_AGENT = (
    "PulseNewsBot/1.0 (+http://pulsenews.local; news-aggregator-bot; Python-httpx)"
)

# Global tracker for per-domain rate limiting across parser instances
_DOMAIN_LAST_REQUEST: Dict[str, float] = {}


class BaseParser(abc.ABC):
    """Abstract base class for all news parsers."""

    source_type: str = "base"
    name: str = "Base Parser"

    def __init__(
        self,
        rate_limit_delay: float = 0.5,
        user_agent: Optional[str] = None,
        max_retries: int = 3,
        backoff_factor: float = 0.5,
        timeout: int = 10,
    ):
        self.rate_limit_delay = rate_limit_delay
        self.user_agent = user_agent or DEFAULT_USER_AGENT
        self.max_retries = max_retries
        self.backoff_factor = backoff_factor
        self.timeout = timeout

    def _wait_for_rate_limit(self, url: str) -> None:
        """Enforces a polite per-domain delay between requests."""
        if not url:
            return
        domain = urlparse(url).netloc.lower()
        now = time.time()
        last_time = _DOMAIN_LAST_REQUEST.get(domain, 0.0)
        elapsed = now - last_time
        if elapsed < self.rate_limit_delay:
            time.sleep(self.rate_limit_delay - elapsed)
        _DOMAIN_LAST_REQUEST[domain] = time.time()

    def fetch(
        self,
        url: str,
        timeout: Optional[int] = None,
        retries: Optional[int] = None,
    ) -> Optional[httpx.Response]:
        """Fetches a URL with rate limiting, custom User-Agent, and retry with exponential backoff."""
        timeout_sec = timeout or self.timeout
        retry_count = retries if retries is not None else self.max_retries
        headers = {
            "User-Agent": self.user_agent,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
        }

        for attempt in range(retry_count + 1):
            try:
                self._wait_for_rate_limit(url)
                with httpx.Client(
                    timeout=timeout_sec,
                    follow_redirects=False,
                    headers=headers,
                ) as client:
                    resp = url_guard.safe_http_get(client, url)

                    # Transient server errors (500, 502, 503, 504, 429): retry with backoff
                    if resp.status_code in (429, 500, 502, 503, 504):
                        if attempt < retry_count:
                            sleep_time = self.backoff_factor * (2 ** attempt)
                            logger.warning(
                                "[%s] HTTP %s for %s; retrying in %.2fs (attempt %d/%d)",
                                self.__class__.__name__,
                                resp.status_code,
                                url,
                                sleep_time,
                                attempt + 1,
                                retry_count,
                            )
                            time.sleep(sleep_time)
                            continue
                        logger.warning(
                            "[%s] HTTP %s for %s; retries exhausted",
                            self.__class__.__name__,
                            resp.status_code,
                            url,
                        )
                        return None

                    if resp.status_code != 200:
                        logger.warning(
                            "[%s] HTTP %s for %s",
                            self.__class__.__name__,
                            resp.status_code,
                            url,
                        )
                        return None

                    return resp

            except (httpx.TimeoutException, httpx.NetworkError, httpx.RequestError) as exc:
                if attempt < retry_count:
                    sleep_time = self.backoff_factor * (2 ** attempt)
                    logger.warning(
                        "[%s] Network error %s for %s; retrying in %.2fs (attempt %d/%d)",
                        self.__class__.__name__,
                        exc,
                        url,
                        sleep_time,
                        attempt + 1,
                        retry_count,
                    )
                    time.sleep(sleep_time)
                else:
                    logger.warning(
                        "[%s] Failed to fetch %s after %d retries: %s",
                        self.__class__.__name__,
                        url,
                        retry_count,
                        exc,
                    )
                    return None
            except Exception as exc:
                logger.error(
                    "[%s] Unexpected exception fetching %s: %s",
                    self.__class__.__name__,
                    url,
                    exc,
                )
                return None

        return None

    def standardize_item(
        self,
        draft: Dict[str, Any],
        source_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Normalizes and validates fields for downstream ML processing and DB persistence.

        Extracts: title, snippet (лид), content (текст), source_url, source_id,
        published_at (дата), image_url, language.
        """
        title = (draft.get("title") or "").strip()
        content = (draft.get("content") or "").strip()
        snippet = (draft.get("snippet") or content or title).strip()[:500]
        url = (draft.get("original_url") or draft.get("source_url") or "").strip()
        image_url = draft.get("image_url")
        pub_at = draft.get("published_at") or datetime.utcnow()
        lang = (draft.get("language") or draft.get("language_code") or "ru").strip().lower()

        return {
            "title": title[:500],
            "snippet": snippet,
            "content": content[: settings.MAX_TEXT_LENGTH] if content else None,
            "source_url": url,
            "original_url": url,
            "source_id": source_id or draft.get("source_id"),
            "published_at": pub_at,
            "image_url": image_url,
            "language": lang,
            "external_message_id": draft.get("external_message_id"),
        }

    @abc.abstractmethod
    def parse(self, target: str, **kwargs) -> List[Dict[str, Any]]:
        """Parses the given URL or target and returns a list of standardized news dicts."""
        raise NotImplementedError


class RSSParser(BaseParser):
    """Parser implementation for RSS 2.0, Atom 1.0, and RDF XML feeds."""

    source_type: str = "rss"
    name: str = "RSS/Atom Feed Parser"

    def parse(self, target: str, **kwargs) -> List[Dict[str, Any]]:
        from backend.parsers.web_parser import _parse_feed, enrich_draft_if_needed

        source_id = kwargs.get("source_id")
        limit = kwargs.get("limit")
        resp = self.fetch(target)
        if not resp:
            return []

        drafts = _parse_feed(resp.text)
        if limit and limit > 0:
            drafts = drafts[:limit]

        standardized = []
        for draft in drafts:
            # Auto-enrich stubs from RSS
            draft = enrich_draft_if_needed(draft)
            item = self.standardize_item(draft, source_id=source_id)
            if item["title"] and item["source_url"]:
                standardized.append(item)
        return standardized


class HTMLParser(BaseParser):
    """Parser implementation for HTML single articles and news portal index pages."""

    source_type: str = "html"
    name: str = "HTML Web Parser"

    def parse(self, target: str, **kwargs) -> List[Dict[str, Any]]:
        from bs4 import BeautifulSoup
        from backend.parsers.web_parser import (
            _parse_html_listing,
            _parse_html_single_article,
            is_likely_article,
        )

        source_id = kwargs.get("source_id")
        limit = kwargs.get("limit")
        resp = self.fetch(target)
        if not resp:
            return []

        soup = BeautifulSoup(resp.text, "html.parser")
        if is_likely_article(target, soup):
            drafts = _parse_html_single_article(soup, target)
        else:
            drafts = _parse_html_listing(soup, target)

        if limit and limit > 0:
            drafts = drafts[:limit]

        standardized = []
        for draft in drafts:
            item = self.standardize_item(draft, source_id=source_id)
            if item["title"] and item["source_url"]:
                standardized.append(item)
        return standardized


class APIParser(BaseParser):
    """Parser implementation for REST/JSON API news feeds."""

    source_type: str = "api"
    name: str = "REST API Parser"

    def parse(self, target: str, **kwargs) -> List[Dict[str, Any]]:
        source_id = kwargs.get("source_id")
        resp = self.fetch(target)
        if not resp:
            return []

        standardized: List[Dict[str, Any]] = []
        try:
            data = resp.json()
            items_raw = []
            if isinstance(data, list):
                items_raw = data
            elif isinstance(data, dict):
                for key in ("items", "articles", "news", "posts", "data", "results"):
                    if key in data and isinstance(data[key], list):
                        items_raw = data[key]
                        break
                if not items_raw and "title" in data:
                    items_raw = [data]

            for entry in items_raw:
                if not isinstance(entry, dict):
                    continue
                title = entry.get("title") or entry.get("headline") or ""
                url = entry.get("url") or entry.get("link") or entry.get("source_url") or target
                content = entry.get("content") or entry.get("text") or entry.get("body") or entry.get("description") or ""
                snippet = entry.get("snippet") or entry.get("lead") or entry.get("description") or content[:300]
                image_url = entry.get("image_url") or entry.get("image") or entry.get("thumbnail")
                date_str = entry.get("published_at") or entry.get("pubDate") or entry.get("created_at")

                if not title:
                    continue

                draft = {
                    "title": title,
                    "content": content,
                    "snippet": snippet,
                    "original_url": url,
                    "image_url": image_url,
                    "published_at": date_str or datetime.utcnow(),
                    "language": entry.get("language") or entry.get("lang") or "ru",
                }
                standardized.append(self.standardize_item(draft, source_id=source_id))

        except Exception as exc:
            logger.warning("[APIParser] Failed to parse JSON from %s: %s", target, exc)

        return standardized


class TelegramParser(BaseParser):
    """Parser implementation for Telegram public channels."""

    source_type: str = "telegram"
    name: str = "Telegram Channel Parser"

    def parse(self, target: str, **kwargs) -> List[Dict[str, Any]]:
        from backend.parsers.telegram_parser import parse_telegram_detailed

        source_id = kwargs.get("source_id")
        drafts, meta = parse_telegram_detailed(target, limit=kwargs.get("limit"))
        if meta.get("error"):
            logger.warning("[TelegramParser] Error parsing %s: %s", target, meta["error"])
            return []

        standardized = []
        for draft in drafts:
            item = self.standardize_item(draft, source_id=source_id)
            item.update(content=draft["content"], telegram_metadata=draft["telegram_metadata"], deleted=draft["deleted"])
            if item["title"] and item["source_url"]:
                standardized.append(item)
        return standardized


def get_parser_for_source(source_type: str, url: str = "") -> BaseParser:
    """Returns the dedicated parser implementation for the specified source type."""
    st = (source_type or "web").lower().strip()
    clean_u = (url or "").lower().strip()

    if st == "telegram" or urlparse(clean_u).hostname in {"t.me", "www.t.me", "telegram.me", "www.telegram.me"}:
        return TelegramParser()
    if st == "api" or clean_u.endswith(".json") or "/api/" in clean_u:
        return APIParser()
    if st in ("rss", "atom", "xml") or "rss" in clean_u or "feed" in clean_u or clean_u.endswith(".xml"):
        return RSSParser()
    return HTMLParser()
