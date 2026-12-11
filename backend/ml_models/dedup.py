"""URL identity, sparse text vectors and clustering for ingestion."""
import hashlib
import math
import re
import unicodedata
from collections import Counter
from datetime import datetime, timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import snowballstemmer
from sqlalchemy.orm import Session

from backend.app.config import settings
from backend.db.models import News, NewsFingerprint

_TRACKING_KEYS = {"fbclid", "gclid", "yclid", "dclid", "msclkid", "mc_cid", "mc_eid"}
_STOP_WORDS = set((
    "а в во для до за и из или как к на над о об от по при с со у это что был была были будет "
    "a an and are as at be been by for from in is it of on that the to was were with"
).split())
_WORDS = re.compile(r"[^\W_]+")
_LINKS = re.compile(r"https?://\S+", re.IGNORECASE)

Vector = dict[str, int]
Fingerprint = dict[str, Vector]


def normalize_url(url: str) -> str:
    """Keep resource identity, removing fragments and known tracking parameters."""
    url = url.strip()
    if "\\" in url or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in url):
        return ""
    try:
        parts = urlsplit(url)
        scheme, host, port = parts.scheme.lower(), parts.hostname, parts.port
        if scheme not in {"http", "https"} or not host or parts.username is not None:
            return ""
        host = host.encode("idna").decode("ascii").lower()
    except (ValueError, UnicodeError):
        return ""

    netloc = f"[{host}]" if ":" in host else host
    if port is not None and port != (443 if scheme == "https" else 80):
        netloc += f":{port}"

    path = parts.path or "/"
    if netloc in {"t.me", "www.t.me", "telegram.me", "www.telegram.me"}:
        post = re.fullmatch(r"/(?:s/)?([A-Za-z0-9_]{1,32})/([1-9][0-9]*)/?", path)
        if post:
            scheme, netloc, path = "https", "t.me", f"/{post[1].lower()}/{post[2]}"
    params = [
        (key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in _TRACKING_KEYS and not key.lower().startswith("utm_")
    ]
    # Keep the order of repeated parameters: it can be meaningful for a source.
    return urlunsplit((scheme, netloc, path, urlencode(sorted(params, key=lambda part: part[0])), ""))


def content_hash(key: str, title: str, content: str) -> str:
    # Different URLs may carry the same text. Keep separate records so their origins
    # and deletion status remain trackable, even when the records share a cluster.
    return hashlib.sha256(f"{key}\n{title}\n{content}".encode()).hexdigest()


def url_key(url: str) -> str | None:
    normalized = normalize_url(url)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest() if normalized else None


def exact_duplicate(db: Session, url: str, key: str | None = None) -> News | None:
    key = key or url_key(url)
    if key:
        item = db.query(News).filter(News.original_url_key == key).first()
        if item is not None:
            return item
    # Rows written outside ingestion (for example, demo seed data) may not have a key yet.
    unindexed = db.query(News.id, News.original_url).filter(News.original_url_key.is_(None))
    for news_id, original_url in unindexed.yield_per(200):
        if original_url == url or (key is not None and url_key(original_url) == key):
            return db.get(News, news_id)
    return None


def vectorize(title: str, content: str) -> Fingerprint:
    russian = snowballstemmer.stemmer("russian")
    english = snowballstemmer.stemmer("english")

    def vector(text: str) -> Vector:
        text = unicodedata.normalize("NFKC", _LINKS.sub(" ", text)).casefold().replace("ё", "е")
        terms = Counter()
        for word in _WORDS.findall(text):
            if word in _STOP_WORDS or (len(word) < 2 and not word.isdecimal()):
                continue
            if re.fullmatch(r"[а-я]+", word):
                word = russian.stemWord(word)
            elif re.fullmatch(r"[a-z]+", word):
                word = english.stemWord(word)
            terms[word] += 1
        return {word: min(count, 3) for word, count in terms.items()}

    return {"title": vector(title[:500]), "body": vector(content[:8000])}


def _cosine(left: Vector, right: Vector) -> float:
    if not left or not right:
        return 0.0
    dot = sum(weight * right.get(word, 0) for word, weight in left.items())
    return dot / (math.sqrt(sum(x * x for x in left.values()) * sum(x * x for x in right.values())))


def _similarity(left: Fingerprint, right: Fingerprint) -> float:
    left_title, right_title = left["title"], right["title"]
    left_numbers = {word for word in left_title if word.isdecimal()}
    right_numbers = {word for word in right_title if word.isdecimal()}
    if left_numbers and right_numbers and left_numbers != right_numbers:
        return 0.0

    body_terms = min(len(left["body"]), len(right["body"]))
    if body_terms < 3 or not left_title or not right_title:
        return 0.0

    body = _cosine(left["body"], right["body"])
    title = _cosine(left_title, right_title)
    # A substantial matching body can be a reprint under a reworded headline.
    return max(0.28 * title + 0.72 * body, 0.92 * body if body_terms >= 6 else 0.0)


def near_duplicate(db: Session, fingerprint: Fingerprint, published_at: datetime) -> tuple[News, float] | None:
    if len(fingerprint["body"]) < 3:
        return None
    window = timedelta(hours=settings.DEDUP_WINDOW_HOURS)
    candidates = (
        db.query(News.id, News.title, News.content, NewsFingerprint.vector)
        .outerjoin(NewsFingerprint, NewsFingerprint.news_id == News.id)
        .filter(
            News.content_status == "active",
            News.canonical_news_id.is_(None),
            News.published_at.between(published_at - window, published_at + window),
        )
        .order_by(News.published_at.desc(), News.id.desc())
        .limit(settings.DEDUP_MAX_CANDIDATES)
    )
    best_id, best_score = None, 0.0
    for news_id, title, content, stored_vector in candidates:
        score = _similarity(fingerprint, stored_vector or vectorize(title, content or ""))
        if score >= settings.DEDUP_SIMILARITY_THRESHOLD and score > best_score:
            best_id, best_score = news_id, score
    match = db.get(News, best_id) if best_id is not None else None
    return (match, best_score) if match is not None else None


def cluster_news(canonical: News, duplicate: News) -> None:
    """Attach a variant to the representative already shown in the feed."""
    if canonical.cluster_id is None:
        canonical.cluster_id = -canonical.id  # Positive cluster IDs are used by existing demo data.
    duplicate.cluster_id = canonical.cluster_id
    duplicate.canonical_news_id = canonical.id
