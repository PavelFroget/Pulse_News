"""Web/RSS parser (BeautifulSoup4 + httpx)."""
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Dict, List, Optional
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

import httpx
from bs4 import BeautifulSoup

from backend.app.config import settings

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "yclid", "from", "ref",
}


def normalize_url(url: str) -> str:
    try:
        parsed = urlparse(url.strip())
        query = [(k, v) for k, v in parse_qsl(parsed.query) if k.lower() not in TRACKING_PARAMS]
        return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", urlencode(query), ""))
    except Exception:
        return url


def clean_text(value: Optional[str]) -> str:
    if not value:
        return ""
    text = re.sub(r"<[^>]+>", " ", value)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&quot;", '"')
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&#39;", "'")
    )
    return re.sub(r"\s+", " ", text).strip()


def _parse_date(value: Optional[str]) -> datetime:
    if not value:
        return datetime.utcnow()
    try:
        parsed = parsedate_to_datetime(value)
        return parsed.replace(tzinfo=None)
    except Exception:
        pass
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(value.strip(), fmt).replace(tzinfo=None)
        except Exception:
            continue
    return datetime.utcnow()


def _fetch(url: str) -> Optional[httpx.Response]:
    try:
        with httpx.Client(
            timeout=settings.DEFAULT_PARSE_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": "PulseNewsBot/1.0 (+https://pulsenews.local/legal)"},
        ) as client:
            response = client.get(url)
            if response.status_code != 200:
                return None
            if len(response.content) > 2 * 1024 * 1024:
                return None
            return response
    except Exception:
        return None


def _parse_feed(xml_text: str) -> List[Dict]:
    drafts: List[Dict] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return drafts

    # RSS 2.0
    for item in root.findall(".//item"):
        title = clean_text(item.findtext("title"))
        link = normalize_url(item.findtext("link") or "")
        description = clean_text(item.findtext("description"))
        encoded = item.find("{http://purl.org/rss/1.0/modules/content/}encoded")
        content = clean_text(encoded.text if encoded is not None else description)
        if not title or not link:
            continue
        drafts.append(
            {
                "title": title[:500],
                "content": (content or description)[: settings.MAX_TEXT_LENGTH],
                "snippet": (description or content)[:280],
                "original_url": link,
                "published_at": _parse_date(item.findtext("pubDate") or item.findtext("{http://purl.org/dc/elements/1.1/}date")),
            }
        )

    # Atom
    if not drafts:
        ns = {"a": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//a:entry", ns):
            title = clean_text(entry.findtext("a:title", namespaces=ns))
            link_el = entry.find("a:link", ns)
            link = normalize_url(link_el.get("href", "") if link_el is not None else "")
            summary = clean_text(entry.findtext("a:summary", namespaces=ns))
            content = clean_text(entry.findtext("a:content", namespaces=ns)) or summary
            if not title or not link:
                continue
            drafts.append(
                {
                    "title": title[:500],
                    "content": content[: settings.MAX_TEXT_LENGTH],
                    "snippet": summary[:280],
                    "original_url": link,
                    "published_at": _parse_date(entry.findtext("a:updated", namespaces=ns)),
                }
            )
    return drafts


def _parse_html(html: str, base_url: str) -> List[Dict]:
    soup = BeautifulSoup(html, "html.parser")
    title = ""
    og_title = soup.find("meta", property="og:title")
    if og_title and og_title.get("content"):
        title = clean_text(og_title["content"])
    if not title and soup.title:
        title = clean_text(soup.title.string)
    if not title and soup.h1:
        title = clean_text(soup.h1.get_text())

    content = ""
    node = soup.find("article") or soup.find("main") or soup.find("div", class_=re.compile("article|post|content", re.I))
    if node:
        paragraphs = [clean_text(p.get_text()) for p in node.find_all("p")]
        content = " ".join(p for p in paragraphs if len(p) > 30)

    og_url = soup.find("meta", property="og:url")
    canonical = soup.find("link", rel="canonical")
    url = normalize_url(
        (og_url.get("content") if og_url else None)
        or (canonical.get("href") if canonical else None)
        or base_url
    )

    date_value = None
    meta_date = soup.find("meta", property="article:published_time")
    if meta_date:
        date_value = meta_date.get("content")
    if not date_value:
        time_tag = soup.find("time")
        if time_tag:
            date_value = time_tag.get("datetime") or time_tag.get_text()

    if not title or not url:
        return []
    return [
        {
            "title": title[:500],
            "content": content[: settings.MAX_TEXT_LENGTH],
            "snippet": (content or title)[:280],
            "original_url": url,
            "published_at": _parse_date(date_value),
        }
    ]


def parse_web_source(url: str, source_type: str = "web") -> List[Dict]:
    response = _fetch(url)
    if response is None:
        return []
    text = response.text
    if source_type in {"rss", "web"} and ("<rss" in text[:500] or "<feed" in text[:500]):
        drafts = _parse_feed(text)
        if drafts:
            return drafts
    return _parse_html(text, url)