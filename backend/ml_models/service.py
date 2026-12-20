"""Heuristic ML-service used in the MVP.

It performs language/region/category/tag detection, clickbait scoring and
extractive summarisation. The interfaces are intentionally model-agnostic: a
real sklearn/HuggingFace model can be plugged in later without changing the API.
"""
import hashlib
import logging
import re
import threading
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.app.alerts import emit_alert

logger = logging.getLogger("pulsenews.ml")

MODEL_VERSION = "heuristic-mvp-1.0"
MAX_TEXT_LEN = 150_000


class MLCircuitBreaker:
    """Circuit Breaker protecting against ML service crashes and CPU/memory exhaustion."""

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: float = 30.0,
        recovery_timeout_seconds: Optional[float] = None,
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = (
            recovery_timeout_seconds if recovery_timeout_seconds is not None else recovery_timeout
        )
        self.failure_count = 0
        self.last_failure_time = 0.0
        self.last_error = ""
        self.state = "CLOSED"  # CLOSED (healthy), OPEN (tripped), HALF-OPEN (testing)
        self.lock = threading.Lock()
        self.total_calls = 0
        self.fallback_calls = 0

    def can_execute(self) -> bool:
        with self.lock:
            now = time.time()
            if self.state == "OPEN":
                if now - self.last_failure_time > self.recovery_timeout:
                    self.state = "HALF-OPEN"
                    logger.info("ML Circuit Breaker is HALF-OPEN: probing service recovery")
                    return True
                return False
            return True

    is_call_allowed = can_execute

    def record_success(self) -> None:
        with self.lock:
            self.total_calls += 1
            recovered = self.state != "CLOSED"
            if recovered:
                logger.info("ML Circuit Breaker recovered to CLOSED (healthy)")
                emit_alert("ml.recovered", count=self.failure_count)
            self.state = "CLOSED"
            self.failure_count = 0
            self.last_error = ""

    def record_failure(self, error: Any = "unknown error") -> None:
        with self.lock:
            self.total_calls += 1
            self.fallback_calls += 1
            self.failure_count += 1
            self.last_failure_time = time.time()
            self.last_error = str(error)
            # Log only the error class for exceptions to avoid leaking input text/PII.
            reason = type(error).__name__ if isinstance(error, BaseException) else "failure"
            logger.warning(
                "ML execution failed (#%d): %s",
                self.failure_count,
                reason,
            )
            if self.failure_count >= self.failure_threshold:
                if self.state != "OPEN":
                    logger.error(
                        "ML Circuit Breaker tripped to OPEN: %d consecutive failures. Fallback enabled for %.1fs.",
                        self.failure_count,
                        self.recovery_timeout,
                    )
                    emit_alert(
                        "ml.degraded", reason="circuit_open",
                        failures=self.failure_count, recovery_timeout_s=self.recovery_timeout,
                    )
                self.state = "OPEN"

    def trip(self, reason: str = "manual trip") -> None:
        """Manually trip the circuit breaker into OPEN state."""
        with self.lock:
            self.state = "OPEN"
            self.last_failure_time = time.time()
            self.last_error = reason
            logger.warning("ML Circuit Breaker manually tripped to OPEN")
            emit_alert("ml.degraded", reason="manual_trip")

    def reset(self) -> None:
        with self.lock:
            self.state = "CLOSED"
            self.failure_count = 0
            self.last_failure_time = 0.0
            self.last_error = ""

    def get_status(self) -> dict:
        with self.lock:
            return {
                "state": self.state,
                "healthy": self.state != "OPEN",
                "failure_count": self.failure_count,
                "total_calls": self.total_calls,
                "fallback_calls": self.fallback_calls,
                "recovery_timeout": self.recovery_timeout,
            }


ml_circuit_breaker = MLCircuitBreaker()


def _sanitize_text(val: Any, max_len: int = MAX_TEXT_LEN, max_length: Optional[int] = None) -> str:
    """Safely sanitizes and bounds arbitrary text input to prevent memory/ReDoS spikes."""
    if val is None:
        return ""
    if not isinstance(val, str):
        val = str(val)
    limit = max_length if max_length is not None else max_len
    if len(val) > limit:
        return val[:limit]
    return val

CATEGORY_KEYWORDS: Dict[str, List[str]] = {
    "Технологии": [
        "технолог", "ии", "искусственн", "нейросет", "алгоритм", "процессор", "чип",
        "смартфон", "приложени", "облак", "данн", "робот", "квант", "интернет",
        "кибербез", "платформ", "разработ", "софт", "компьютер", "гаджет", "стартап",
    ],
    "Экономика": [
        "эконом", "рынок", "инвест", "финанс", "банк", "рубл", "доллар", "прибыл",
        "выручк", "бюджет", "налог", "ставк", "кредит", "бизнес", "компан", "акци",
        "экспорт", "импорт", "торгов", "цен", "инфляц", "ввп",
    ],
    "Наука": [
        "наук", "исследован", "учен", "открыт", "эксперимент", "космос", "марс",
        "луна", "телескоп", "биолог", "физик", "хими", "ген", "клетк", "вакцин",
        "медицин", "климат", "археолог", "экспедиц",
    ],
    "Политика": [
        "политик", "президент", "правительств", "парламент", "депутат", "выбор",
        "министр", "санкц", "саммит", "переговор", "госдум", "совет", "закон",
        "международ", "дипломат", "конфликт",
    ],
    "Спорт": [
        "спорт", "футбол", "хокке", "матч", "чемпионат", "олимпи", "тренер",
        "игрок", "клуб", "турнир", "побед", "счет", "гол", "теннис", "баскетбол",
        "легкоатлет", "бокс",
    ],
    "Культура": [
        "культур", "кино", "фильм", "театр", "музык", "концерт", "выставк",
        "музей", "книг", "литератур", "артист", "режиссер", "актер", "фестивал",
        "премьер", "альбом",
    ],
    "Общество": [
        "общество", "город", "люд", "жител", "школ", "образован", "транспорт",
        "дорог", "медицин", "больниц", "семь", "дет", "соц", "работ", "мигран",
        "экологи", "погод", "чп", "происшеств",
    ],
}

TAG_KEYWORDS: Dict[str, List[str]] = {
    "ИИ": [
        "ии", "искусственн интеллект", "нейросет", "chatgpt", "gpt", "llm",
        "машинн обучен", "языков модел",
    ],
    "Нейросети": ["нейросет", "нейронн", "трансформер", "llm"],
    "Стартапы": ["стартап", "венчур", "основател", "раунд", "инвестор"],
    "Кибербезопасность": ["кибербез", "хакер", "утечк", "взлом", "вирус", "шифрован", "ddo"],
    "Гаджеты": ["смартфон", "ноутбук", "гаджет", "наушник", "планшет", "камер"],
    "Космос": ["космос", "ракет", "спутник", "марс", "луна", "орбит", "телескоп"],
    "Финансы": ["финанс", "банк", "кредит", "ставк", "рубл", "доллар", "валют"],
    "Рынки": ["рынок", "бирж", "акци", "индекс", "торг", "котиров"],
    "Инвестиции": ["инвест", "капитал", "фонд", "портфел", "доходност"],
    "Энергетика": ["энерг", "нефт", "газ", "электростанц", "солнечн", "ветров", "аэс"],
    "Промышленность": ["завод", "производств", "промышлен", "конвейер", "металл", "машин"],
    "Медицина": ["медицин", "врач", "больниц", "вакцин", "лечен", "пациент", "клиник"],
    "Климат": ["климат", "эколог", "выброс", "потеплен", "погод", "углерод"],
    "Выборы": ["выбор", "голосован", "кандидат", "избирател", "референдум"],
    "Международные отношения": ["международ", "саммит", "санкц", "дипломат", "переговор", "стран"],
    "Футбол": ["футбол", "гол", "матч", "клуб", "чемпионат", "лига"],
    "Хоккей": ["хокке", "шайб", "кхл", "нхл"],
    "Олимпиада": ["олимпи", "медал", "игр", "спортсмен"],
    "Кино": ["кино", "фильм", "режиссер", "актер", "премьер", "сериал"],
    "Музыка": ["музык", "концерт", "альбом", "песн", "групп", "исполнител"],
    "Литература": ["книг", "литератур", "писател", "роман", "издательств"],
    "Образование": ["школ", "университет", "студент", "образован", "курс", "экзамен"],
    "Транспорт": ["транспорт", "дорог", "метро", "автобус", "поезд", "самолет", "аэропорт"],
    "Города": ["город", "мэр", "благоустройств", "район", "жител", "инфраструктур"],
}

REGION_KEYWORDS: List[Tuple[str, List[str]]] = [
    ("Москва", ["москв", "мэр москв", "московск"]),
    ("Санкт-Петербург", ["петербург", "петергоф", "невск"]),
    ("Россия", ["росси", "рф", "российск", "госдум", "кремл"]),
    ("США", ["сша", "америк", "вашингтон", "белый дом", "трамп", "байден"]),
    ("Китай", ["китай", "пекин", "шанхай", "си цзиньпин"]),
    ("Европа", ["европ", "ес", "брюссел", "герман", "франц", "итали", "испан"]),
    ("Азия", ["япон", "коре", "инди", "вьетнам", "индонези"]),
    ("Ближний Восток", ["израил", "иран", "турци", "саудов", "оаэ", "катар"]),
    ("СНГ", ["казахстан", "беларус", "узбекистан", "армени", "азербайджан"]),
]

EXPLICIT_MARKERS = ["18+", "порн", "наркотик", "жесток", "кров", "суицид"]
CLICKBAIT_MARKERS = [
    "шок", "сенсац", "вы не поверите", "просто", "взорв", "скандал", "тайна",
    "все", "никогда", "срочно", "эксклюзив", "раскрыт",
]


@lru_cache(maxsize=None)
def _keyword_pattern(keyword: str) -> re.Pattern[str]:
    """Build a word-aware matcher for a keyword stem or a multi-word phrase.

    Stems match the beginning of a word (so Russian inflections still match),
    while one/two-letter tokens such as "ии", "ес" or "рф" must be whole words.
    Words inside multi-word phrases are matched independently as stems.
    """
    parts = keyword.split()
    rendered = []
    for part in parts:
        escaped = re.escape(part)
        if len(part) <= 2:
            rendered.append(rf"{escaped}(?!\w)")
        else:
            rendered.append(rf"{escaped}\w*")
    return re.compile(r"(?<!\w)" + r"\s+".join(rendered))


def detect_language(text: str) -> str:
    try:
        text = _sanitize_text(text)
        if not text:
            return "ru"
        if re.search(r"[\u4e00-\u9fff]", text):
            return "zh"
        cyrillic = len(re.findall(r"[а-яА-ЯёЁ]", text))
        latin = len(re.findall(r"[a-zA-Z]", text))
        if cyrillic + latin == 0:
            return "ru"
        if cyrillic / (cyrillic + latin) > 0.3:
            return "ru"
        return "en"
    except Exception as err:
        logger.warning("detect_language fallback due to error: %s", err)
        return "ru"


def detect_region(text: str) -> str:
    try:
        lower = _sanitize_text(text).lower()
        if not lower:
            return "Мир"
        scores: Dict[str, int] = {}
        for region, keywords in REGION_KEYWORDS:
            scores[region] = sum(lower.count(k) for k in keywords)
        best = max(scores, key=scores.get) if scores else "Мир"
        return best if scores.get(best, 0) > 0 else "Мир"
    except Exception as err:
        logger.warning("detect_region fallback due to error: %s", err)
        return "Мир"


def detect_category(text: str) -> str:
    try:
        lower = _sanitize_text(text).lower()
        if not lower:
            return "Общество"
        scores = {category: sum(lower.count(k) for k in keys) for category, keys in CATEGORY_KEYWORDS.items()}
        best = max(scores, key=scores.get)
        return best if scores[best] > 0 else "Общество"
    except Exception as err:
        logger.warning("detect_category fallback due to error: %s", err)
        return "Общество"


def detect_tags(text: str, limit: int = 5) -> List[str]:
    try:
        lower = _sanitize_text(text).lower()
        if not lower:
            return []
        scored = []
        for tag, keywords in TAG_KEYWORDS.items():
            score = sum(len(_keyword_pattern(keyword).findall(lower)) for keyword in keywords)
            if score:
                scored.append((score, tag))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [tag for _, tag in scored[:limit]]
    except Exception as err:
        logger.warning("detect_tags fallback due to error: %s", err)
        return []


def clickbait_score(title: str) -> float:
    try:
        title = _sanitize_text(title, max_len=1000)
        score = 0.0
        lower = title.lower()
        score += min(0.35, lower.count("!") * 0.12)
        score += 0.15 if "?" in title else 0
        letters = [c for c in title if c.isalpha()]
        if letters and sum(1 for c in letters if c.isupper()) / len(letters) > 0.5:
            score += 0.25
        score += min(0.4, sum(0.12 for marker in CLICKBAIT_MARKERS if marker in lower))
        return round(min(1.0, score), 2)
    except Exception as err:
        logger.warning("clickbait_score fallback due to error: %s", err)
        return 0.0


MONTHS_RU = {
    "январ": 1, "феврал": 2, "март": 3, "апрел": 4, "ма": 5, "июн": 6,
    "июл": 7, "август": 8, "сентябр": 9, "октябр": 10, "ноябр": 11, "декабр": 12,
}
MONTHS_EN = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


def detect_date(text: str = "", raw_date: Optional[str] = None) -> datetime:
    """Извлекает и нормализует дату публикации по метаданным raw_date или по тексту новости.
    Поддерживает форматы ISO 8601, числовые даты (ДД.ММ.ГГГГ), текстовые русские и английские даты,
    относительные маркеры (сегодня, вчера). При отсутствии даты возвращает текущее время UTC.
    """
    now = datetime.utcnow()

    # 1. Если передана строка метаданных raw_date
    if raw_date and str(raw_date).strip():
        raw = str(raw_date).strip()
        iso_candidate = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
        try:
            parsed = datetime.fromisoformat(iso_candidate)
            if parsed.tzinfo is not None:
                return parsed.astimezone(timezone.utc).replace(tzinfo=None)
            return parsed
        except Exception:
            pass
        for fmt in (
            "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y",
        ):
            try:
                return datetime.strptime(raw, fmt)
            except Exception:
                pass

    if not text:
        return now

    lower = text.lower()
    year = None
    month = None
    day = None

    # Проверка формата ISO: 2026-11-10
    m_iso = re.search(r"\b(20\d{2})-(\d{1,2})-(\d{1,2})\b", text)
    if m_iso:
        year, month, day = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))

    # Проверка европейского числового формата: 10.11.2026 или 10/11/2026
    if not day:
        m_num = re.search(r"\b(\d{1,2})[./](\d{1,2})[./](20\d{2})\b", text)
        if m_num:
            day, month, year = int(m_num.group(1)), int(m_num.group(2)), int(m_num.group(3))

    # Проверка текстового русского формата: "10 ноября 2026" или "10 ноября"
    if not day:
        m_ru = re.search(
            r"\b(\d{1,2})\s+(январ[яе]?|феврал[яе]?|март[ае]?|апрел[яе]?|ма[яе]|июн[яе]?|июл[яе]?|август[ае]?|сентябр[яе]?|октябр[яе]?|ноябр[яе]?|декабр[яе]?)(?:\s+(20\d{2}))?\b",
            lower,
        )
        if m_ru:
            day = int(m_ru.group(1))
            m_stem = m_ru.group(2)[:4]
            month = next((v for k, v in MONTHS_RU.items() if k.startswith(m_stem) or m_stem.startswith(k[:4])), None)
            year = int(m_ru.group(3)) if m_ru.group(3) else now.year

    # Проверка текстового английского формата: "10 November 2026" или "November 10, 2026"
    if not day:
        m_en = re.search(
            r"\b(\d{1,2})\s+(january|february|march|april|may|june|july|august|september|october|november|december)(?:\s+(20\d{2}))?\b",
            lower,
        )
        if m_en:
            day = int(m_en.group(1))
            m_stem = m_en.group(2)[:3]
            month = MONTHS_EN.get(m_stem, now.month)
            year = int(m_en.group(3)) if m_en.group(3) else now.year
        else:
            m_en2 = re.search(
                r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2})(?:,?\s+(20\d{2}))?\b",
                lower,
            )
            if m_en2:
                day = int(m_en2.group(2))
                m_stem = m_en2.group(1)[:3]
                month = MONTHS_EN.get(m_stem, now.month)
                year = int(m_en2.group(3)) if m_en2.group(3) else now.year

    # Проверка относительных маркеров: "вчера" / "сегодня"
    if not day:
        if "вчера" in lower or "yesterday" in lower:
            d = now - timedelta(days=1)
            year, month, day = d.year, d.month, d.day
        elif "сегодня" in lower or "today" in lower:
            year, month, day = now.year, now.month, now.day

    if not day or not month or not year:
        return now

    # Определение опционального времени: "14:30" или "в 14:30"
    hour = 0
    minute = 0
    m_time = re.search(r"\b(?:в\s+|at\s+)?([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?\b", lower)
    if m_time:
        hour = int(m_time.group(1))
        minute = int(m_time.group(2))

    try:
        return datetime(year, month, day, hour, minute)
    except ValueError:
        return now


def is_explicit(text: str) -> bool:
    try:
        lower = _sanitize_text(text).lower()
        return any(marker in lower for marker in EXPLICIT_MARKERS)
    except Exception as err:
        logger.warning("is_explicit fallback due to error: %s", err)
        return False


def _sentences(text: str) -> List[str]:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [p.strip() for p in parts if len(p.strip()) > 30]


def _fallback_summary(title: str, content: str = "") -> dict:
    first_sentence = ""
    if content:
        cleaned = re.sub(r"\s+", " ", content).strip()
        parts = re.split(r"(?<=[.!?])\s+", cleaned)
        if parts and len(parts[0]) > 20:
            first_sentence = parts[0][:300]
    summary_text = first_sentence or title or "Краткое содержание материала."
    return {
        "summary": summary_text,
        "key_points": [title] if title else ["Ключевые тезисы недоступны."],
        "model_version": f"{MODEL_VERSION}-fallback",
        "status": "fallback",
        "is_fallback": True,
    }


def _raw_generate_summary(title: str, content: str) -> dict:
    sentences = _sentences(content)
    if not sentences:
        sentences = [title]

    words = re.findall(r"[а-яА-ЯёЁa-zA-Z]{4,}", (title + " " + content).lower())
    frequencies = Counter(words)
    scored = []
    for index, sentence in enumerate(sentences[:25]):
        tokens = re.findall(r"[а-яА-ЯёЁa-zA-Z]{4,}", sentence.lower())
        value = sum(frequencies.get(token, 0) for token in tokens) / (len(tokens) + 3)
        value += 0.6 if index == 0 else 0
        scored.append((value, index, sentence))

    top = sorted(scored, key=lambda item: -item[0])[:3]
    top.sort(key=lambda item: item[1])
    summary = " ".join(sentence for _, _, sentence in top).strip()
    if len(summary) > 700:
        summary = summary[:697].rsplit(" ", 1)[0] + "..."

    key_points = []
    for _, _, sentence in top[:3]:
        point = sentence.strip()
        if len(point) > 160:
            point = point[:157].rsplit(" ", 1)[0] + "..."
        key_points.append(point)

    if not key_points:
        key_points = [title]

    return {
        "summary": summary or title,
        "key_points": key_points,
        "model_version": MODEL_VERSION,
    }


def generate_summary(title: str, content: str) -> dict:
    title = _sanitize_text(title, max_len=1000)
    content = _sanitize_text(content)
    if not ml_circuit_breaker.can_execute():
        logger.warning("ML circuit breaker is OPEN. Returning fallback summary.")
        return _fallback_summary(title, content)
    try:
        result = _raw_generate_summary(title, content)
        ml_circuit_breaker.record_success()
        return result
    except Exception as err:
        ml_circuit_breaker.record_failure(err)
        return _fallback_summary(title, content)


def _fallback_analyze(title: str, content: str = "", raw_date: Optional[str] = None) -> dict:
    words = len(re.findall(r"\w+", f"{title} {content or ''}"))
    return {
        "language": detect_language(title),
        "region": "Мир",
        "category": "Общество",
        "tags": ["Общество"],
        "clickbait_score": 0.0,
        "is_explicit": False,
        "estimated_read_time_min": max(1, round(words / 180)),
        "published_at": detect_date(title, raw_date),
        "simhash": "0x0000000000000000",
        "is_fallback": True,
        "status": "fallback",
    }


def _raw_analyze(title: str, content: str = "", raw_date: Optional[str] = None) -> dict:
    text = f"{title}. {content or ''}"
    words = len(re.findall(r"\w+", text))
    return {
        "language": detect_language(text),
        "region": detect_region(text),
        "category": detect_category(text),
        "tags": detect_tags(text),
        "clickbait_score": clickbait_score(title),
        "is_explicit": is_explicit(text),
        "estimated_read_time_min": max(1, round(words / 180)),
        "published_at": detect_date(text, raw_date),
        "simhash": f"0x{compute_simhash(text):016x}",
    }


def analyze(title: str, content: str = "", raw_date: Optional[str] = None) -> dict:
    title = _sanitize_text(title, max_len=1000)
    content = _sanitize_text(content)
    if not ml_circuit_breaker.can_execute():
        logger.warning("ML circuit breaker is OPEN. Returning fallback analysis.")
        return _fallback_analyze(title, content, raw_date)
    try:
        result = _raw_analyze(title, content, raw_date)
        ml_circuit_breaker.record_success()
        return result
    except Exception as err:
        ml_circuit_breaker.record_failure(err)
        return _fallback_analyze(title, content, raw_date)


# ==============================================================================
# ML News Deduplication & Semantic Similarity (SimHash, Shingles, Containment)
# ==============================================================================

STOP_WORDS: Set[str] = {
    "и", "в", "во", "не", "что", "он", "на", "я", "с", "со", "как", "а", "то", "все",
    "она", "так", "его", "но", "да", "ты", "к", "у", "же", "вы", "за", "бы", "по",
    "только", "ее", "мне", "было", "вот", "от", "меня", "еще", "нет", "о", "из",
    "ему", "теперь", "когда", "даже", "ну", "вдруг", "ли", "если", "уже", "или",
    "ни", "быть", "был", "него", "до", "вас", "нибудь", "опять", "уж", "вам",
    "ведь", "там", "потом", "себя", "ничего", "ей", "может", "они", "тут", "где",
    "есть", "надо", "ней", "для", "мы", "тебя", "их", "чем", "была", "сам", "чтоб",
    "без", "будто", "чего", "раз", "тоже", "себе", "под", "будет", "ж", "тогда",
    "кто", "этот", "того", "потому", "этого", "какой", "совсем", "ним", "здесь",
    "этом", "один", "почти", "мой", "тем", "чтобы", "нее", "сейчас", "были", "куда",
    "зачем", "всех", "никогда", "можно", "при", "наконец", "два", "об", "другой",
    "хоть", "после", "над", "больше", "тот", "через", "эти", "нас", "про", "всего",
    "них", "какая", "много", "разве", "три", "эту", "моя", "впрочем", "хорошо",
    "свою", "этой", "перед", "иногда", "лучше", "чуть", "том", "нельзя", "такой",
    "им", "более", "всегда", "конечно", "всю", "между",
    "the", "and", "in", "to", "of", "a", "is", "that", "for", "on", "with", "as",
    "at", "by", "from", "it", "an", "be", "this", "which", "or", "are", "not",
}


SYNONYMS: Dict[str, str] = {
    "цб": "банк",
    "центробанк": "банк",
    "рф": "росс",
    "подня": "повы",
    "подн": "повы",
    "снизи": "опус",
    "увели": "повы",
}


def _stem(word: str) -> str:
    """Lightweight rule-based stemmer and entity normalizer for Russian/English tokens."""
    w = word.lower()
    s = w[:4] if len(w) >= 4 else w
    return SYNONYMS.get(w, SYNONYMS.get(s, s))


def _tokenize_text(text: str, remove_stopwords: bool = True) -> List[str]:
    """Tokenizes and stems words of length >= 2."""
    raw_tokens = re.findall(r"[а-яёa-z0-9]{2,}", _sanitize_text(text).lower())
    if remove_stopwords:
        tokens = [_stem(t) for t in raw_tokens if t not in STOP_WORDS]
    else:
        tokens = [_stem(t) for t in raw_tokens]
    return tokens


def _shingles(tokens: List[str], k: int = 2) -> Set[str]:
    """Generates k-shingle phrases from token sequence."""
    if len(tokens) < k:
        return set(tokens)
    return {" ".join(tokens[i : i + k]) for i in range(len(tokens) - k + 1)}


def compute_simhash(text: str, hash_bits: int = 64) -> int:
    """Computes Charikar's 64-bit SimHash fingerprint for text."""
    text = _sanitize_text(text)
    if not text:
        return 0
    tokens = _tokenize_text(text)
    if not tokens:
        return 0

    token_counts = Counter(tokens)
    features: List[Tuple[str, int]] = [(t, cnt) for t, cnt in token_counts.items()]

    shingles = _shingles(tokens, k=2)
    shingle_counts = Counter(shingles)
    for sh, cnt in shingle_counts.items():
        features.append((sh, cnt * 2))

    v = [0] * hash_bits
    for feat, weight in features:
        h = int(hashlib.md5(feat.encode("utf-8")).hexdigest()[:16], 16)
        for i in range(hash_bits):
            if (h >> i) & 1:
                v[i] += weight
            else:
                v[i] -= weight

    fingerprint = 0
    for i in range(hash_bits):
        if v[i] > 0:
            fingerprint |= 1 << i
    return fingerprint


def simhash_hamming_distance(hash1: int, hash2: int) -> int:
    """Computes bit-level Hamming distance between two 64-bit SimHash fingerprints."""
    return bin((hash1 ^ hash2) & 0xFFFFFFFFFFFFFFFF).count("1")


def simhash_similarity(hash1: int, hash2: int, hash_bits: int = 64) -> float:
    """Computes normalized similarity [0.0, 1.0] from SimHash fingerprints.
    Note: For 64-bit SimHash, random uncorrelated texts have an expected Hamming distance
    of 32 bits. We scale distance linearly over [0, 32] so uncorrelated text yields 0.0.
    """
    if hash1 == 0 and hash2 == 0:
        return 1.0
    if hash1 == 0 or hash2 == 0:
        return 0.0
    dist = simhash_hamming_distance(hash1, hash2)
    if dist >= 32:
        return 0.0
    return max(0.0, min(1.0, 1.0 - (dist / 32.0)))


def calculate_news_similarity(
    title1: str,
    content1: str,
    title2: str,
    content2: str,
) -> Dict[str, Any]:
    """Calculates comprehensive semantic and lexical similarity metrics between two articles.

    Combines:
    - Title token overlap & Jaccard similarity (with entity normalization)
    - Content SimHash 64-bit fingerprint similarity (calibrated)
    - Content 2-shingle containment overlap
    """
    tok_t1 = _tokenize_text(title1)
    tok_t2 = _tokenize_text(title2)
    s_t1, s_t2 = set(tok_t1), set(tok_t2)

    if s_t1 and s_t2:
        t_inter = len(s_t1 & s_t2)
        t_union = len(s_t1 | s_t2)
        t_min = min(len(s_t1), len(s_t2))
        t_jaccard = t_inter / t_union if t_union > 0 else 0.0
        t_overlap = t_inter / t_min if t_min > 0 else 0.0
        title_score = 0.4 * t_jaccard + 0.6 * t_overlap
    else:
        title_score = 0.0

    text1 = f"{title1}. {content1 or ''}"
    text2 = f"{title2}. {content2 or ''}"

    sh1 = compute_simhash(text1)
    sh2 = compute_simhash(text2)
    simhash_score = simhash_similarity(sh1, sh2)
    dist = simhash_hamming_distance(sh1, sh2)

    tok_c1 = _tokenize_text(content1 or "")
    tok_c2 = _tokenize_text(content2 or "")
    s_c1, s_c2 = set(tok_c1), set(tok_c2)

    if s_c1 and s_c2:
        c_inter = len(s_c1 & s_c2)
        c_union = len(s_c1 | s_c2)
        c_min = min(len(s_c1), len(s_c2))
        c_jaccard = c_inter / c_union if c_union > 0 else 0.0
        c_overlap = c_inter / c_min if c_min > 0 else 0.0
        content_score = 0.4 * simhash_score + 0.3 * c_jaccard + 0.3 * c_overlap
    else:
        content_score = simhash_score

    # Composite score
    if content1 and content2:
        composite = 0.50 * title_score + 0.50 * content_score
    else:
        composite = 0.75 * title_score + 0.25 * content_score

    composite = round(max(0.0, min(1.0, composite)), 4)

    return {
        "similarity_score": composite,
        "title_similarity": round(title_score, 4),
        "content_similarity": round(content_score, 4),
        "simhash_similarity": round(simhash_score, 4),
        "simhash1": f"0x{sh1:016x}",
        "simhash2": f"0x{sh2:016x}",
        "hamming_distance": dist,
    }


def is_near_duplicate(
    title1: str,
    content1: str,
    title2: str,
    content2: str,
    threshold: float = 0.60,
) -> Tuple[bool, float, Dict[str, Any]]:
    """Checks whether two articles are near-duplicates using ML ensemble scoring.
    Protected by Circuit Breaker.
    """
    if not ml_circuit_breaker.can_execute():
        logger.warning("ML circuit breaker is OPEN. Returning fallback non-duplicate.")
        return False, 0.0, {"status": "fallback", "is_fallback": True}
    try:
        details = calculate_news_similarity(title1, content1, title2, content2)
        score = details["similarity_score"]
        ml_circuit_breaker.record_success()
        return score >= threshold, score, details
    except Exception as err:
        ml_circuit_breaker.record_failure(err)
        return False, 0.0, {"status": "fallback", "error": str(err), "is_fallback": True}


def find_duplicate_candidate(
    new_title: str,
    new_content: str,
    candidates: List[Dict[str, Any]],
    threshold: float = 0.60,
) -> Optional[Tuple[Dict[str, Any], float, Dict[str, Any]]]:
    """Finds the best matching near-duplicate among existing candidate news articles."""
    best_candidate = None
    best_score = 0.0
    best_details: Dict[str, Any] = {}

    for cand in candidates:
        cand_title = cand.get("title") or ""
        cand_content = cand.get("content") or ""
        is_dup, score, details = is_near_duplicate(
            new_title,
            new_content,
            cand_title,
            cand_content,
            threshold=threshold,
        )
        if is_dup and score > best_score:
            best_score = score
            best_candidate = cand
            best_details = details

    if best_candidate and best_score >= threshold:
        return best_candidate, best_score, best_details
    return None


# Алиасы функций согласно DoD
extract_tags = detect_tags
parse_date = detect_date
calculate_similarity = calculate_news_similarity
is_duplicate = is_near_duplicate
find_duplicate = find_duplicate_candidate


class NewsAnalyzerML:
    """Сервис классификации и извлечения сущностей из новости (ML/NLP)."""

    breaker = ml_circuit_breaker

    @classmethod
    def summarize(cls, title: str, content: str = "") -> dict:
        return generate_summary(title, content)

    @classmethod
    def classify(cls, title: str, content: str = "", raw_date: Optional[str] = None) -> dict:
        return analyze(title, content, raw_date)

    @staticmethod
    def detect_language(text: str) -> str:
        return detect_language(text)

    @staticmethod
    def detect_region(text: str) -> str:
        return detect_region(text)

    @staticmethod
    def detect_category(text: str) -> str:
        return detect_category(text)

    @staticmethod
    def detect_tags(text: str, limit: int = 5) -> List[str]:
        return detect_tags(text, limit)

    @staticmethod
    def extract_tags(text: str, limit: int = 5) -> List[str]:
        return detect_tags(text, limit)

    @staticmethod
    def detect_date(text: str = "", raw_date: Optional[str] = None) -> datetime:
        return detect_date(text, raw_date)

    @staticmethod
    def parse_date(text: str = "", raw_date: Optional[str] = None) -> datetime:
        return detect_date(text, raw_date)

    @staticmethod
    def clickbait_score(title: str) -> float:
        return clickbait_score(title)

    @staticmethod
    def is_explicit(text: str) -> bool:
        return is_explicit(text)

    @staticmethod
    def generate_summary(title: str, content: str) -> dict:
        return generate_summary(title, content)

    @classmethod
    def analyze(cls, title: str, content: str = "", raw_date: Optional[str] = None) -> dict:
        return analyze(title, content, raw_date)

    @staticmethod
    def compute_simhash(text: str) -> int:
        return compute_simhash(text)

    @staticmethod
    def calculate_similarity(
        title1: str, content1: str, title2: str, content2: str
    ) -> Dict[str, Any]:
        return calculate_news_similarity(title1, content1, title2, content2)

    @staticmethod
    def is_duplicate(
        title1: str, content1: str, title2: str, content2: str, threshold: float = 0.60
    ) -> Tuple[bool, float, Dict[str, Any]]:
        return is_near_duplicate(title1, content1, title2, content2, threshold)

    @staticmethod
    def find_duplicate(
        title: str, content: str, candidates: List[Dict[str, Any]], threshold: float = 0.60
    ) -> Optional[Tuple[Dict[str, Any], float, Dict[str, Any]]]:
        return find_duplicate_candidate(title, content, candidates, threshold)


# Алиас класса согласно ТЗ/DoD
NewsClassifierService = NewsAnalyzerML
