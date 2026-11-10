"""Heuristic ML-service used in the MVP.

It performs language/region/category/tag detection, clickbait scoring and
extractive summarisation. The interfaces are intentionally model-agnostic: a
real sklearn/HuggingFace model can be plugged in later without changing the API.
"""
import re
from collections import Counter
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

MODEL_VERSION = "heuristic-mvp-1.0"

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
    "ИИ": ["ии", "искусственн", "нейросет", "chatgpt", "gpt", "модел", "машинн"],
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


def detect_language(text: str) -> str:
    text = text or ""
    if re.search(r"[\u4e00-\u9fff]", text):
        return "zh"
    cyrillic = len(re.findall(r"[а-яА-ЯёЁ]", text))
    latin = len(re.findall(r"[a-zA-Z]", text))
    if cyrillic + latin == 0:
        return "ru"
    if cyrillic / (cyrillic + latin) > 0.3:
        return "ru"
    return "en"


def detect_region(text: str) -> str:
    lower = (text or "").lower()
    scores: Dict[str, int] = {}
    for region, keywords in REGION_KEYWORDS:
        scores[region] = sum(lower.count(k) for k in keywords)
    best = max(scores, key=scores.get) if scores else "Мир"
    return best if scores.get(best, 0) > 0 else "Мир"


def detect_category(text: str) -> str:
    lower = (text or "").lower()
    scores = {category: sum(lower.count(k) for k in keys) for category, keys in CATEGORY_KEYWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "Общество"


def detect_tags(text: str, limit: int = 5) -> List[str]:
    lower = (text or "").lower()
    scored = []
    for tag, keywords in TAG_KEYWORDS.items():
        score = sum(lower.count(k) for k in keywords)
        if score:
            scored.append((score, tag))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [tag for _, tag in scored[:limit]]


def clickbait_score(title: str) -> float:
    title = title or ""
    score = 0.0
    lower = title.lower()
    score += min(0.35, lower.count("!") * 0.12)
    score += 0.15 if "?" in title else 0
    letters = [c for c in title if c.isalpha()]
    if letters and sum(1 for c in letters if c.isupper()) / len(letters) > 0.5:
        score += 0.25
    score += min(0.4, sum(0.12 for marker in CLICKBAIT_MARKERS if marker in lower))
    return round(min(1.0, score), 2)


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
        for fmt in (
            "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d.%m.%Y %H:%M:%S", "%d.%m.%Y",
        ):
            try:
                return datetime.strptime(raw[:19], fmt[:len(raw[:19])]).replace(tzinfo=None)
            except Exception:
                pass
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).replace(tzinfo=None)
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
    lower = (text or "").lower()
    return any(marker in lower for marker in EXPLICIT_MARKERS)


def _sentences(text: str) -> List[str]:
    cleaned = re.sub(r"\s+", " ", text or "").strip()
    if not cleaned:
        return []
    parts = re.split(r"(?<=[.!?])\s+", cleaned)
    return [p.strip() for p in parts if len(p.strip()) > 30]


def generate_summary(title: str, content: str) -> dict:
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


def analyze(title: str, content: str = "", raw_date: Optional[str] = None) -> dict:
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
    }


# Алиасы функций согласно DoD
extract_tags = detect_tags
parse_date = detect_date


class NewsAnalyzerML:
    """Сервис классификации и извлечения сущностей из новости (ML/NLP)."""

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


# Алиас класса согласно ТЗ/DoD
NewsClassifierService = NewsAnalyzerML
