"""Web and RSS parser (BeautifulSoup4 + httpx).

Supports:
- RSS 2.0, Atom 1.0, and RDF / RSS 1.0 feeds
- Auto-discovery of RSS/Atom feeds from HTML pages (<link rel="alternate" ...>)
- Built-in feed resolution for well-known Russian and US / International news portals
- Smart HTML boilerplate & footer removal (social spam, promo blocks, sponsorships, ads)
- HTML news list extraction (extracting multiple articles from portal/section pages)
- Single article HTML parsing (metadata, clean body text with paragraphs, publication date, image)
"""
import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from backend.app.config import settings
from backend.app.net_guard import UnsafeUrl, ensure_public_url

logger = logging.getLogger("pulsenews.web_parser")

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "yclid", "from", "ref", "from_rss", "source",
}

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
}

# Known RSS feed endpoints for major news portals (Russian, US & International)
KNOWN_FEEDS: Dict[str, str] = {
    # --- Российские федеральные СМИ ---
    # rbc.ru is intentionally absent: rssexport.rbc.ru/full.rss hangs past the
    # timeout, while the root page gives a fast HTML news listing.
    "habr.com": "https://habr.com/ru/rss/all/all/",
    "tass.ru": "https://tass.ru/rss/v2.xml",
    "kommersant.ru": "https://www.kommersant.ru/RSS/news.xml",
    "www.kommersant.ru": "https://www.kommersant.ru/RSS/news.xml",
    "vedomosti.ru": "https://www.vedomosti.ru/rss/news",
    "www.vedomosti.ru": "https://www.vedomosti.ru/rss/news",
    "lenta.ru": "https://lenta.ru/rss/news",
    "ria.ru": "https://ria.ru/export/rss2/archive/index.xml",
    "interfax.ru": "https://www.interfax.ru/rss.asp",
    "iz.ru": "https://iz.ru/xml/rss/all.xml",
    "rg.ru": "https://rg.ru/xml/index.xml",
    "3dnews.ru": "https://3dnews.ru/news/rss/",
    "ixbt.com": "https://www.ixbt.com/export/news.rss",
    "nkj.ru": "https://www.nkj.ru/rss/",
    "sport-express.ru": "https://www.sport-express.ru/services/materials/news/se/",
    "www.sport-express.ru": "https://www.sport-express.ru/services/materials/news/se/",
    # --- Российские региональные СМИ (Shkulev Media / Городские порталы) ---
    "63.ru": "https://63.ru/rss/",
    "e1.ru": "https://e1.ru/rss/",
    "ngs.ru": "https://ngs.ru/rss/",
    "fontanka.ru": "https://www.fontanka.ru/fontanka.rss",
    "msk1.ru": "https://msk1.ru/rss/",
    # --- Американские и международные СМИ (US & World) ---
    "theverge.com": "https://www.theverge.com/rss/index.xml",
    "www.theverge.com": "https://www.theverge.com/rss/index.xml",
    "techcrunch.com": "https://techcrunch.com/feed/",
    "cnn.com": "http://rss.cnn.com/rss/cnn_topstories.rss",
    "edition.cnn.com": "http://rss.cnn.com/rss/cnn_topstories.rss",
    "nytimes.com": "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml",
    "www.nytimes.com": "https://rss.nytimes.com/services/xml/rss/nyt/HomePage.xml",
    "bbc.com": "https://feeds.bbci.co.uk/news/rss.xml",
    "www.bbc.com": "https://feeds.bbci.co.uk/news/rss.xml",
    "theguardian.com": "https://www.theguardian.com/world/rss",
    "www.theguardian.com": "https://www.theguardian.com/world/rss",
    "wired.com": "https://www.wired.com/feed/rss",
    "www.wired.com": "https://www.wired.com/feed/rss",
    "npr.org": "https://feeds.npr.org/1001/rss.xml",
    "arstechnica.com": "https://feeds.arstechnica.com/arstechnica/index",
    "foxnews.com": "http://feeds.foxnews.com/foxnews/latest",
    "wsj.com": "https://feeds.a.dj.com/rss/RSSWorldNews.xml",
    "reuters.com": "https://www.reutersagency.com/feed/",
    "forbes.com": "https://www.forbes.com/business/feed/",
}

LOOKALIKE_TRANS = str.maketrans({
    "c": "с", "C": "С", "a": "а", "A": "А", "e": "е", "E": "Е",
    "o": "о", "O": "О", "p": "р", "P": "Р", "x": "х", "X": "Х",
    "y": "у", "Y": "У", "k": "к", "K": "К", "T": "Т", "H": "Н",
    "B": "В", "M": "М",
})

BOILERPLATE_PATTERNS = [
    # 1. Telegram / VK / social channels & bots
    r"(самую\s+оперативную|больше\s+новостей|главные\s+новости|читайте\s+новости).*?(telegram|телеграм|тг|канал|соцсет|вконтакте|vk|max|чат-бот)",
    r"(подписывайтесь|подпишитесь|читайте|ищите)\s+на\s+(наш|канал|telegram|телеграм|тг|паблик|групп|соцсет|страниц)",
    r"(ищите|найд[её]те)\s+в\s+канале.*?(telegram|телеграм|max|vk)",
    r"(присылайте|отправляйте|сообщайте|предложить)\s+(свои|нам)?\s*(новости|истории|фото|видео|информацию)",
    r"(наш\s+бот|чат-бот|напишите\s+в\s+бот)",
    r"(следите\s+за\s+новостями|мы\s+в\s+соцсетях|мы\s+в\s+telegram)",
    r"(группы\s+во\s+«?вконтакте»?|в\s+«?одноклассниках»?)",

    # 2. Sponsorship, awards, partner blurbs
    r"проект\s+[«\"].*?[»\"]\s+проходит\s+при\s+поддержке",
    r"(генеральный|стратегический|официальный|информационный)\s+партн[её]р",
    r"был\s+поч[её]тным\s+гостем\s+(нашей\s+)?народной\s+премии",
    r"народная\s+премия\s+\d{4}",
    r"партн[её]р\s+проекта",
    r"на\s+правах\s+рекламы|реклама\s+erid",

    # 3. Copyright, disclaimers, editorial blurbs
    r"(все\s+права\s+защищены|любое\s+использование\s+материалов|при\s+цитировании\s+ссылка)",
    r"(сетевое\s+издание\s+зарегистрировано|свидетельство\s+о\s+регистрации\s+сми|учредитель\s+сми)",
    r"(мнение\s+редакции\s+может\s+не\s+совпадать|материал\s+содержит\s+рекламу)",
    r"(по\s+вопросам\s+рекламы|отдел\s+рекламы|коммерческий\s+отдел)",
    r"(в\s+случае\s+обнаружения\s+ошибки|выделите\s+текст\s+и\s+нажмите\s+ctrl\+enter)",
    r"(скачивайте\s+наше\s+приложение|мобильное\s+приложение|доступно\s+в\s+app\s+store|google\s+play)",
    r"^(читайте\s+также|см\.\s+также|смотрите\s+также|ранее\s+мы\s+писали|ранее\s+сообщалось|кстати):?$",

    # 4. English & International boilerplate
    r"(sign\s+up\s+for|subscribe\s+to)\s+(our|the)?\s*(newsletter|updates|briefing|daily)",
    r"(follow\s+us\s+on|find\s+us\s+on)\s+(twitter|x|facebook|instagram|telegram|threads|linkedin)",
    r"(download\s+our\s+app|available\s+on\s+app\s+store|google\s+play)",
    r"all\s+rights\s+reserved",
    r"^(read\s+more|see\s+also|related\s+stories|trending\s+now):?$",
    r"this\s+article\s+originally\s+appeared\s+on",
    r"(click\s+here\s+to|tap\s+here\s+to)\s+(read|subscribe|join)",
    r"send\s+(your)?\s*(news|tips|feedback|photos)\s+to",
    r"copyright\s+\d{4}",
    r"(posts\s+from\s+this\s+topic|email\s+digest|homepage\s+feed)",
    r"(this\s+is\s+the\s+title\s+for\s+the\s+native\s+ad|native\s+ad|sponsored\s+content|promoted\s+story)",
    r"^advertisement$",

    # 5. Photo & illustration credits / agency attributions
    r"^(фото|иллюстрация|источник\s+фото|автор\s+фото|кадр|видео|скриншот|инфографика)\s*:",
    r"^(photo|image|source|credit|courtesy|illustration)\s*:",
    r"(global\s+look\s+press|getty\s+images|shutterstock|depositphotos|интерпресс|унп)",
]

UNWANTED_SELECTORS = [
    "script", "style", "noscript", "iframe", "svg", "canvas", "button", "form",
    "input", "select", "textarea", "dialog", "figcaption", "aside", "nav", "footer", "header",
    ".sidebar", "#sidebar", ".aside", ".widget",
    ".social", ".share", ".socials", ".share-buttons", ".social-buttons",
    ".ad", ".ads", ".advert", ".advertising", ".banner", ".promo",
    ".comments", ".comment-list", "#comments", ".discussions",
    ".related", ".recommendations", ".more-news", ".similar",
    ".subscribe", ".newsletter", ".subscription", ".paywall", ".regwall",
    ".author-bio", ".author-box", ".author-card", ".article-meta",
    "[class*='socialButtons']", "[class*='share']", "[class*='subscribe']",
    "[class*='banner']", "[data-qa*='banner']", "[data-qa*='share']",
    "[class*='--ad']", "[class*='ad-']", "[class*='-ad-']", "[class*='native-ad']",
    "[class*='creativePlaceholder']", "[class*='author_']", "[class*='articleAuthors']",
    "[class*='copyright']", "[class*='footer']", "[class*='breadcrumb']",
    "[class*='caption']", ".caption-wrapper",
    "[class*='showcase']", "[class*='video-showcase']",
    "[class*='podcast']", "[class*='broadcast']",
]

CONTAINER_SELECTORS = [
    "div[itemprop='articleBody']",
    "section[itemprop='articleBody']",
    "article[itemprop='articleBody']",
    "div[class*='articleBody']",
    "div[class*='articleContent']",
    "div[class*='article__text']",
    "div[class*='article__body']",
    "div[class*='topic-body__content']",
    "div[class*='doc__body']",
    "div[class*='article-text']",
    "div[class*='c-entry-content']",
    "div[class*='entry-content']",
    "div[class*='story-body']",
    "section[name='articleBody']",
    "div[data-component='text-block']",
    "div[class*='post-content']",
    "article",
    "main",
    "div[class*='article']",
    "div[class*='post']",
    "div[class*='content']",
]


def is_boilerplate(text: str) -> bool:
    """Checks whether a paragraph is promo, social call, ad or footer boilerplate."""
    cleaned = text.strip()
    if len(cleaned) < 15:
        return True

    # 1. Direct match on standard text (handles English & proper Cyrillic)
    lower_text = cleaned.lower()
    for pat in BOILERPLATE_PATTERNS:
        if re.search(pat, lower_text, re.IGNORECASE):
            return True

    # 2. Lookalike transliteration (handles Latin chars mixed into Cyrillic words, e.g. "Cамую" -> "Самую")
    norm_cyrillic = cleaned.translate(LOOKALIKE_TRANS).lower()
    for pat in BOILERPLATE_PATTERNS:
        if re.search(pat, norm_cyrillic, re.IGNORECASE):
            return True

    return False


def normalize_url(url: str) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        query = [(k, v) for k, v in parse_qsl(parsed.query) if k.lower() not in TRACKING_PARAMS]
        return urlunparse((parsed.scheme, parsed.netloc, parsed.path, "", urlencode(query), ""))
    except Exception:
        return url.strip()


def clean_text(value: Optional[str]) -> str:
    """Strips HTML tags and normalizes inline whitespace (for single-line titles, snippets)."""
    if not value:
        return ""
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", value, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&quot;", '"')
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&#39;", "'")
        .replace("&mdash;", "—")
        .replace("&ndash;", "–")
        .replace("&laquo;", "«")
        .replace("&raquo;", "»")
    )
    return re.sub(r"\s+", " ", text).strip()


def clean_html_to_text(value: Optional[str]) -> str:
    """Converts HTML snippet into readable multi-paragraph plain text."""
    if not value:
        return ""
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", value, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r"(</p>|</div>|</h\d>|</li>|<br\s*/?>)", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = (
        text.replace("&nbsp;", " ")
        .replace("&quot;", '"')
        .replace("&amp;", "&")
        .replace("&lt;", "<")
        .replace("&gt;", ">")
        .replace("&#39;", "'")
        .replace("&mdash;", "—")
        .replace("&ndash;", "–")
        .replace("&laquo;", "«")
        .replace("&raquo;", "»")
    )
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.split("\n")]
    compacted = "\n".join(lines)
    compacted = re.sub(r"\n{3,}", "\n\n", compacted)
    return compacted.strip()


def _parse_date(value: Optional[str]) -> datetime:
    if not value:
        return datetime.utcnow()
    clean_val = value.strip()
    try:
        parsed = parsedate_to_datetime(clean_val)
        return parsed.replace(tzinfo=None)
    except Exception:
        pass

    for fmt in (
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d",
        "%d.%m.%Y %H:%M:%S",
        "%d.%m.%Y %H:%M",
        "%d.%m.%Y",
    ):
        try:
            return datetime.strptime(clean_val, fmt).replace(tzinfo=None)
        except Exception:
            continue
    return datetime.utcnow()


def _fetch(url: str, timeout: Optional[float] = None) -> Optional[httpx.Response]:
    timeout_sec = timeout or settings.DEFAULT_PARSE_TIMEOUT
    try:
        with httpx.Client(
            timeout=timeout_sec,
            follow_redirects=False,
            headers=DEFAULT_HEADERS,
            verify=True,
        ) as client:
            target = url
            for _ in range(6):
                ensure_public_url(target)
                response = client.get(target)
                if getattr(response, "is_redirect", False):
                    location = response.headers.get("location")
                    if not location:
                        logger.warning("Redirect without a target for URL: %s", target)
                        return None
                    target = str(response.url.join(location))
                    continue
                break
            else:
                logger.warning("Too many redirects for URL: %s", url)
                return None
            if response.status_code != 200:
                logger.warning("HTTP %s for URL: %s", response.status_code, url)
                return None
            if len(response.content) > 5 * 1024 * 1024:
                logger.warning("Response too large for URL: %s", url)
                return None
            return response
    except UnsafeUrl as exc:
        logger.warning("Blocked fetch of %s: %s", url, exc)
        return None
    except Exception as exc:
        logger.warning("Failed to fetch %s: %s", url, exc)
        return None


def _is_xml_feed(text: str, content_type: str = "") -> bool:
    if "xml" in content_type.lower():
        return True
    sample = text[:1500].lower()
    return bool(
        "<rss" in sample
        or "<feed" in sample
        or "<rdf:rdf" in sample
        or ("<?xml" in sample and ("<channel" in sample or "<entry" in sample or "<item" in sample))
    )


def _local_tag(el) -> str:
    return el.tag.split("}")[-1] if "}" in el.tag else el.tag


def _find_child_by_local(parent, local_name: str):
    for child in parent:
        if _local_tag(child) == local_name:
            return child
    return None


def _find_text_by_local(parent, local_name: str) -> Optional[str]:
    child = _find_child_by_local(parent, local_name)
    return child.text if child is not None else None


def _clean_article_soup(soup: BeautifulSoup) -> None:
    """Decomposes ads, banners, footers, social share widgets and nav elements."""
    for sel in UNWANTED_SELECTORS:
        for el in soup.select(sel):
            el.decompose()


def _parse_feed(xml_text: str) -> List[Dict]:
    drafts: List[Dict] = []
    try:
        clean_xml = xml_text.strip()
        idx_xml = clean_xml.find("<?xml")
        idx_rss = clean_xml.find("<rss")
        idx_feed = clean_xml.find("<feed")
        idx_rdf = clean_xml.find("<rdf:RDF")
        candidates = [i for i in (idx_xml, idx_rss, idx_feed, idx_rdf) if i != -1]
        if candidates:
            clean_xml = clean_xml[min(candidates):]

        root = ET.fromstring(clean_xml)
    except Exception as exc:
        logger.debug("ElementTree failed to parse feed: %s", exc)
        return drafts

    all_items = []
    all_entries = []
    for node in root.iter():
        tag = _local_tag(node)
        if tag == "item":
            all_items.append(node)
        elif tag == "entry":
            all_entries.append(node)

    # 1. Parse RSS items
    for item in all_items:
        title = clean_text(_find_text_by_local(item, "title"))
        link = normalize_url(_find_text_by_local(item, "link") or "")
        raw_desc = _find_text_by_local(item, "description") or ""
        raw_encoded = _find_text_by_local(item, "encoded") or ""
        date_val = _find_text_by_local(item, "pubDate") or _find_text_by_local(item, "date")

        if not title or not link:
            continue

        # Extract image if available
        image_url = None
        for child in item:
            lt = _local_tag(child)
            if lt == "enclosure":
                ctype = child.get("type", "")
                curl = child.get("url", "")
                if "image" in ctype or any(curl.lower().endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp")):
                    image_url = curl
                    break
            elif lt in ("content", "thumbnail") and ("image" in child.get("medium", "") or child.get("url")):
                curl = child.get("url")
                if curl and not any(curl.lower().endswith(ext) for ext in (".svg", ".ico")):
                    image_url = curl
                    break
        if not image_url and (raw_encoded or raw_desc):
            img_m = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', raw_encoded or raw_desc)
            if img_m:
                cand = img_m.group(1)
                if not any(cand.lower().endswith(ext) for ext in (".svg", ".ico", ".gif")):
                    image_url = cand

        # Clean content and split into paragraphs
        raw_body = clean_html_to_text(raw_encoded or raw_desc)
        feed_paras = [
            p.strip()
            for p in raw_body.split("\n\n")
            if len(p.strip()) >= 15 and not is_boilerplate(p.strip())
        ]
        content = "\n\n".join(feed_paras) if feed_paras else clean_text(raw_desc or raw_encoded)
        snippet = (feed_paras[0] if feed_paras else clean_text(raw_desc or raw_encoded))[:500]

        drafts.append(
            {
                "title": title[:500],
                "content": content[: settings.MAX_TEXT_LENGTH],
                "snippet": snippet,
                "image_url": image_url,
                "original_url": link,
                "published_at": _parse_date(date_val),
            }
        )

    # 2. Parse Atom entries
    if not drafts and all_entries:
        for entry in all_entries:
            title = clean_text(_find_text_by_local(entry, "title"))
            link = ""
            for child in entry:
                if _local_tag(child) == "link":
                    href = child.get("href") or child.text or ""
                    rel = child.get("rel", "alternate")
                    if href and rel in ("alternate", ""):
                        link = normalize_url(href)
                        break
                    if href and not link:
                        link = normalize_url(href)

            raw_summary = _find_text_by_local(entry, "summary") or ""
            raw_content = _find_text_by_local(entry, "content") or ""
            date_val = (
                _find_text_by_local(entry, "updated")
                or _find_text_by_local(entry, "published")
            )

            if not title or not link:
                continue

            # Extract image from Atom
            image_url = None
            for child in entry:
                lt = _local_tag(child)
                if lt == "link" and child.get("rel") == "enclosure" and "image" in child.get("type", ""):
                    image_url = child.get("href")
                    break
                elif lt in ("content", "thumbnail") and child.get("url"):
                    curl = child.get("url")
                    if curl and not any(curl.lower().endswith(ext) for ext in (".svg", ".ico")):
                        image_url = curl
                        break
            if not image_url and (raw_content or raw_summary):
                img_m = re.search(r'<img[^>]+src=["\'](https?://[^"\']+)["\']', raw_content or raw_summary)
                if img_m:
                    cand = img_m.group(1)
                    if not any(cand.lower().endswith(ext) for ext in (".svg", ".ico", ".gif")):
                        image_url = cand

            raw_body = clean_html_to_text(raw_content or raw_summary)
            feed_paras = [
                p.strip()
                for p in raw_body.split("\n\n")
                if len(p.strip()) >= 15 and not is_boilerplate(p.strip())
            ]
            content = "\n\n".join(feed_paras) if feed_paras else clean_text(raw_content or raw_summary)
            snippet = (feed_paras[0] if feed_paras else clean_text(raw_content or raw_summary))[:500]

            drafts.append(
                {
                    "title": title[:500],
                    "content": content[: settings.MAX_TEXT_LENGTH],
                    "snippet": snippet,
                    "image_url": image_url,
                    "original_url": link,
                    "published_at": _parse_date(date_val),
                }
            )

    return drafts


def _discover_feed_url(soup: BeautifulSoup, base_url: str) -> Optional[str]:
    """Finds <link rel="alternate" type="application/rss+xml" href="..."> in HTML."""
    feed_types = [
        "application/rss+xml",
        "application/atom+xml",
        "application/rdf+xml",
        "text/xml",
    ]
    for ft in feed_types:
        link = soup.find("link", rel="alternate", type=ft)
        if link and link.get("href"):
            return urljoin(base_url, link["href"].strip())

    rss_link = soup.find("link", href=re.compile(r"rss|feed", re.I))
    if rss_link and rss_link.get("href"):
        return urljoin(base_url, rss_link["href"].strip())

    return None


def _parse_html_listing(soup: BeautifulSoup, base_url: str) -> List[Dict]:
    """Extracts multiple news items from a portal / index / section page."""
    drafts: List[Dict] = []
    seen_links = set()

    candidates = soup.select(
        "article, .news-item, .post, .story, .feed-item, [data-vr-contentbox], "
        ".item, .card, div[class*='article'], div[class*='news-item'], div[class*='story']"
    )

    for node in candidates[:50]:
        title = ""
        link = ""

        heading = node.find(["h1", "h2", "h3", "h4"])
        if heading:
            a = heading.find("a")
            if a and a.get("href"):
                title = clean_text(heading.get_text())
                link = urljoin(base_url, a["href"])
        if not title or not link:
            a = node.find("a", href=True)
            if a:
                t = clean_text(a.get_text())
                if len(t) >= 20:
                    title = t
                    link = urljoin(base_url, a["href"])

        if not title or not link or len(title) < 15:
            continue

        normalized = normalize_url(link)
        if normalized in seen_links:
            continue
        seen_links.add(normalized)

        p = node.find("p")
        snippet = clean_text(p.get_text()) if p else title

        date_val = None
        time_tag = node.find("time")
        if time_tag:
            date_val = time_tag.get("datetime") or time_tag.get_text()

        item_img = None
        img_tag = node.find("img", src=True)
        if img_tag and img_tag["src"] and not img_tag["src"].startswith("data:"):
            cand = urljoin(base_url, img_tag["src"].strip())
            if not any(cand.lower().endswith(ext) for ext in (".svg", ".ico", ".gif")):
                item_img = cand

        drafts.append(
            {
                "title": title[:500],
                "content": snippet[: settings.MAX_TEXT_LENGTH],
                "snippet": snippet[:500],
                "image_url": item_img,
                "original_url": normalized,
                "published_at": _parse_date(date_val),
            }
        )

    return drafts


def _parse_html_single_article(soup: BeautifulSoup, base_url: str) -> List[Dict]:
    """Parses a single article page, cleanly separating text from footers, ads and social widgets."""
    # 1. Title extraction
    title = ""
    og_title = soup.find("meta", property="og:title") or soup.find("meta", attrs={"name": "twitter:title"})
    if og_title and og_title.get("content"):
        title = clean_text(og_title["content"])
    if not title and soup.title:
        title = clean_text(soup.title.string)
    if not title and soup.h1:
        title = clean_text(soup.h1.get_text())

    # 2. Canonical URL extraction
    og_url = soup.find("meta", property="og:url")
    canonical = soup.find("link", rel="canonical")
    url = normalize_url(
        (og_url.get("content") if og_url else None)
        or (canonical.get("href") if canonical else None)
        or base_url
    )

    # 3. Publication date extraction
    date_value = None
    meta_date = soup.find("meta", property="article:published_time") or soup.find(
        "meta", attrs={"name": "publication_date"}
    )
    if meta_date:
        date_value = meta_date.get("content")
    if not date_value:
        time_tag = soup.find("time")
        if time_tag:
            date_value = time_tag.get("datetime") or time_tag.get_text()

    if not title or not url or len(title) < 10:
        return []

    # 4. Image extraction (prioritize OpenGraph / Twitter Cards / VK)
    image_url = None
    og_img = (
        soup.find("meta", attrs={"property": "og:image"})
        or soup.find("meta", attrs={"name": "og:image"})
        or soup.find("meta", attrs={"property": "og:image:url"})
        or soup.find("meta", attrs={"name": "twitter:image"})
        or soup.find("meta", attrs={"name": "twitter:image:src"})
        or soup.find("meta", attrs={"name": "vk:image"})
        or soup.find("link", rel="image_src")
    )
    if og_img and og_img.get("content"):
        cand = urljoin(base_url, og_img["content"].strip())
        if not any(cand.lower().endswith(ext) for ext in (".svg", ".ico")) and "pixel" not in cand.lower():
            image_url = cand
    elif og_img and og_img.get("href"):
        cand = urljoin(base_url, og_img["href"].strip())
        if not any(cand.lower().endswith(ext) for ext in (".svg", ".ico")) and "pixel" not in cand.lower():
            image_url = cand

    # 5. Clean DOM: Remove ad, footer, social, recommendation, banner elements
    _clean_article_soup(soup)

    # 6. Locate article body container (find candidate with substantive paragraphs & text)
    candidates = []
    for selector in CONTAINER_SELECTORS:
        for el in soup.select(selector):
            if el.name not in ("meta", "link", "script", "style", "head", "header", "footer"):
                ps = [
                    p for p in el.find_all("p")
                    if len(clean_text(p.get_text())) >= 15 and not is_boilerplate(clean_text(p.get_text()))
                ]
                p_cnt = len(ps)
                text_len = len(el.get_text().strip())
                if p_cnt >= 2 or (p_cnt >= 1 and text_len >= 150):
                    score = p_cnt * 100 + min(text_len, 2000)
                    candidates.append((score, p_cnt, el))

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        container = candidates[0][2]
    else:
        container = soup.find("article") or soup.find("main") or soup.find("body") or soup

    # 7. Extract cleaned paragraphs
    clean_paragraphs: List[str] = []
    prev_p = None
    for p in container.find_all("p"):
        p_text = clean_text(p.get_text())
        if len(p_text) >= 15 and not is_boilerplate(p_text):
            if p_text != prev_p:
                clean_paragraphs.append(p_text)
                prev_p = p_text

    # Fallback if no <p> tags matched
    if not clean_paragraphs:
        raw_txt = clean_html_to_text(container.decode_contents() if hasattr(container, "decode_contents") else container.get_text())
        paras = raw_txt.split("\n\n")
        for pt in paras:
            pt_clean = pt.strip()
            if len(pt_clean) >= 20 and not is_boilerplate(pt_clean):
                clean_paragraphs.append(pt_clean)

    content = "\n\n".join(clean_paragraphs)
    snippet = (clean_paragraphs[0] if clean_paragraphs else title)[:500]

    # If still no image found from meta tags, inspect container for real images
    if not image_url and container:
        for img in container.find_all("img", src=True):
            src = img.get("src", "").strip()
            if src and not src.startswith("data:"):
                cand = urljoin(base_url, src)
                if not any(cand.lower().endswith(ext) for ext in (".svg", ".ico", ".gif")) and "pixel" not in cand.lower():
                    image_url = cand
                    break

    return [
        {
            "title": title[:500],
            "content": content[: settings.MAX_TEXT_LENGTH],
            "snippet": snippet,
            "image_url": image_url,
            "original_url": url,
            "published_at": _parse_date(date_value),
        }
    ]


def is_likely_article(url: str, soup: Optional[BeautifulSoup] = None) -> bool:
    """Checks whether the given URL / page is a specific news article rather than a feed or portal."""
    parsed = urlparse(url)
    path = parsed.path.strip("/")
    if not path or path.lower() in ("index.html", "index.htm", "ru", "ru/", "en", "en/", "feed", "rss", "news", "archive"):
        return False

    # Check URL patterns typical of individual articles
    if re.search(r"/\d{4}/\d{1,2}/\d{1,2}/\d{5,}/?", path):
        return True
    if re.search(r"\d{4}/\d{1,2}/", path):
        return True
    if re.search(r"(news|article|story|post|p|item|detail|read|incidents|culture|criminal|education|business|tech)/.+", path, re.I):
        return True
    if re.search(r"[0-9a-f]{8,}", path, re.I) or re.search(r"\d{6,}", path):
        return True
    if path.endswith((".html", ".htm", ".phtml")):
        return True

    if soup:
        og_type = soup.find("meta", property="og:type")
        if og_type and og_type.get("content") == "article":
            return True
        if soup.find("meta", property="article:published_time") or soup.find("meta", attrs={"name": "publication_date"}):
            return True

    return False


def parse_web_source(url: str, source_type: str = "web") -> List[Dict]:
    """Universal web/rss entry point."""
    drafts, _ = parse_web_source_detailed(url, source_type)
    return drafts


def parse_web_source_detailed(url: str, source_type: str = "web") -> Tuple[List[Dict], Dict]:
    """Universal parser returning drafts and detailed diagnostic info.

    Correctly distinguishes single articles from portal feeds.
    """
    clean_u = url.strip()
    parsed = urlparse(clean_u)
    parsed_netloc = parsed.netloc.lower()
    path = parsed.path.strip("/")
    is_root_domain = not path or path.lower() in ("index.html", "index.htm", "ru", "ru/", "en", "en/")

    # Fast path: known feeds for major domains ONLY when the root domain is provided
    if is_root_domain and parsed_netloc in KNOWN_FEEDS:
        feed_url = KNOWN_FEEDS[parsed_netloc]
        logger.info("Using known feed URL %s for root domain %s", feed_url, clean_u)
        feed_resp = _fetch(feed_url)
        if feed_resp and feed_resp.status_code == 200:
            drafts = _parse_feed(feed_resp.text)
            if drafts:
                return drafts, {
                    "detected_format": "known_rss_feed",
                    "feed_url": feed_url,
                    "status_code": feed_resp.status_code,
                    "items_count": len(drafts),
                }

    response = _fetch(clean_u)
    if response is None:
        return [], {"error": f"Не удалось подключиться к {clean_u}", "detected_format": "unknown"}

    text = response.text
    content_type = response.headers.get("content-type", "")

    # 1. Direct XML feed
    if _is_xml_feed(text, content_type):
        drafts = _parse_feed(text)
        if drafts:
            return drafts, {
                "detected_format": "rss_or_atom",
                "status_code": response.status_code,
                "items_count": len(drafts),
            }

    soup = BeautifulSoup(text, "html.parser")

    # 2. If URL looks like a specific article or has article metadata, parse as single article FIRST
    if is_likely_article(clean_u, soup):
        single_draft = _parse_html_single_article(soup, clean_u)
        if single_draft:
            return single_draft, {
                "detected_format": "html_single_article",
                "status_code": response.status_code,
                "items_count": 1,
            }

    # 3. HTML: Check for auto-discovery link (only for portal/index pages, not specific articles)
    if is_root_domain or not is_likely_article(clean_u):
        discovered_feed = _discover_feed_url(soup, clean_u)
        if discovered_feed and discovered_feed != clean_u:
            logger.info("Discovered RSS link: %s", discovered_feed)
            feed_resp = _fetch(discovered_feed)
            if feed_resp and feed_resp.status_code == 200:
                drafts = _parse_feed(feed_resp.text)
                if drafts:
                    return drafts, {
                        "detected_format": "auto_discovered_rss",
                        "feed_url": discovered_feed,
                        "status_code": feed_resp.status_code,
                        "items_count": len(drafts),
                    }

    # 4. Fallback for root domain if auto-discovery failed
    if is_root_domain and parsed_netloc in KNOWN_FEEDS:
        alt_feed = KNOWN_FEEDS[parsed_netloc]
        feed_resp = _fetch(alt_feed)
        if feed_resp and feed_resp.status_code == 200:
            drafts = _parse_feed(feed_resp.text)
            if drafts:
                return drafts, {
                    "detected_format": "known_rss_fallback",
                    "feed_url": alt_feed,
                    "status_code": feed_resp.status_code,
                    "items_count": len(drafts),
                }

    # 5. HTML news listing (multiple articles on a section/portal page)
    list_drafts = _parse_html_listing(soup, clean_u)
    if list_drafts:
        return list_drafts, {
            "detected_format": "html_listing",
            "status_code": response.status_code,
            "items_count": len(list_drafts),
        }

    # 6. Fallback: single article
    single_draft = _parse_html_single_article(soup, clean_u)
    return single_draft, {
        "detected_format": "html_single_article",
        "status_code": response.status_code,
        "items_count": len(single_draft),
    }


def enrich_draft_if_needed(draft: Dict) -> Dict:
    """If draft content is missing or too short (e.g. from an RSS feed like Lenta.ru or RBC with short <description>),
    fetches the full article page to extract the real body text, paragraphs, and image.
    """
    content = (draft.get("content") or "").strip()
    url = (draft.get("original_url") or "").strip()
    needs_enrich = False
    if len(content) < 350:
        needs_enrich = True
    elif len(content.split("\n\n")) < 2 and len(content) < 600:
        needs_enrich = True

    if not needs_enrich or not url or not url.startswith("http"):
        return draft

    try:
        art_resp = _fetch(url, timeout=settings.PARSER_ENRICH_TIMEOUT)
        if art_resp and art_resp.status_code == 200:
            art_soup = BeautifulSoup(art_resp.text, "html.parser")
            art_drafts = _parse_html_single_article(art_soup, url)
            if art_drafts and art_drafts[0].get("content"):
                full_c = art_drafts[0]["content"].strip()
                if len(full_c) > len(content):
                    draft["content"] = full_c
                    if not draft.get("snippet") or draft.get("snippet") == draft.get("title") or len(draft.get("snippet", "")) < 30:
                        draft["snippet"] = art_drafts[0].get("snippet")
                if not draft.get("image_url") and art_drafts[0].get("image_url"):
                    draft["image_url"] = art_drafts[0]["image_url"]
    except Exception as exc:
        logger.debug("Enrichment failed for %s: %s", url, exc)

    return draft
