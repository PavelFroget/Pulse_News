# -*- coding: utf-8 -*-
"""Тесты ML-сервиса классификации новостей (backend/ml_models/service.py).

Проверяет:
- Определение языка (ru, en, zh)
- Определение региона по топонимам
- Извлечение тегов по ключевым лексическим шаблонам
- Определение и нормализацию даты публикации (ISO, числовые, текстовые русские/английские форматы, fallback)
- Оценку кликбейта и детекцию нежелательного контента
- Работу класса NewsAnalyzerML / NewsClassifierService и эндпоинта /api/ml/analyze
"""
from datetime import datetime, timedelta

from backend.ml_models.service import (
    NewsAnalyzerML,
    NewsClassifierService,
    clickbait_score,
    detect_date,
    detect_language,
    detect_region,
    detect_tags,
    extract_tags,
    is_explicit,
    parse_date,
)


def test_detect_language():
    assert detect_language("Российские разработчики запустили новую платформу") == "ru"
    assert detect_language("OpenAI announces breakthrough in artificial intelligence models") == "en"
    assert detect_language("中国北京举办国际科技创新论坛") == "zh"
    assert detect_language("") == "ru"


def test_detect_region():
    assert detect_region("В Москве завершилось благоустройство центральных улиц") == "Москва"
    assert detect_region("В Петербурге открылась выставка в Эрмитаже") == "Санкт-Петербург"
    assert detect_region("Госдума РФ приняла поправки в налоговое законодательство") == "Россия"
    assert detect_region("Белый дом в США выступил с официальным заявлением") == "США"
    assert detect_region("В Пекине состоялась встреча представителей технологических компаний") == "Китай"
    assert detect_region("Европейский союз и страны Европы обсуждают энергетический баланс") == "Европа"
    assert detect_region("Глубоководные исследования в Тихом океане открыли новые виды кораллов") == "Мир"


def test_detect_tags():
    ai_text = "Нейросети и искусственный интеллект совершили прорыв в генерации кода. Большие языковые модели трансформеры."
    tags = detect_tags(ai_text, limit=5)
    assert any(t in {"Нейросети", "ИИ"} for t in tags)

    space_text = "Ракета с новым спутником успешно стартовала на орбиту к Луне и Марсу, телескоп передал снимки."
    tags_space = detect_tags(space_text)
    assert "Космос" in tags_space

    finance_text = "Центральный банк изменил ключевую ставку, рубль и доллар отреагировали на кредиты и финансы."
    tags_fin = detect_tags(finance_text)
    assert any(t in {"Финансы", "Рынки", "Инвестиции"} for t in tags_fin)

    medicine_text = "Врачи и медицинские клиники протестировали новую вакцину для лечения пациентов."
    tags_med = detect_tags(medicine_text)
    assert "Медицина" in tags_med

    # Проверка алиаса extract_tags
    assert extract_tags(ai_text) == tags


def test_detect_tags_does_not_match_short_tokens_inside_words():
    texts_without_ai = [
        "Городские службы и общественные организации координируют работу",
        "В стране выросло число заявок на социальную ипотеку",
        "Компания увеличила инвестиции в производство",
        "Новая модель смартфона вышла в продажу",
        "В лаборатории создали искусственную кожу для пересадки",
    ]
    for text in texts_without_ai:
        assert "ИИ" not in detect_tags(text), text


def test_detect_tags_keeps_ai_detection_precise():
    ai_texts = [
        "ИИ-помощник внедрили в школы",
        "Искусственный интеллект ускорил разработку",
        "Искусственного интеллекта применяют в медицине",
        "Большая языковая модель ответила на вопросы",
        "Машинное обучение применяют в медицине",
        "Нейросеть распознала дефекты",
        "Компания представила ChatGPT",
    ]
    for text in ai_texts:
        assert "ИИ" in detect_tags(text), text


def test_detect_date_russian_text():
    text = "Сегодня 10 ноября 2026 года в 15:30 в Москве открылась конференция."
    parsed = detect_date(text)
    assert parsed.year == 2026
    assert parsed.month == 11
    assert parsed.day == 10
    assert parsed.hour == 15
    assert parsed.minute == 30

    text_month_only = "События произошли 25 мая."
    parsed_month = detect_date(text_month_only)
    assert parsed_month.day == 25
    assert parsed_month.month == 5
    assert parsed_month.year == datetime.utcnow().year


def test_detect_date_numeric_and_iso():
    text_iso = "Отчет опубликован 2026-08-14 в официальном бюллетене."
    parsed_iso = detect_date(text_iso)
    assert parsed_iso.year == 2026
    assert parsed_iso.month == 8
    assert parsed_iso.day == 14

    text_num = "Дата вступления закона в силу: 15.04.2025 в 10:00."
    parsed_num = detect_date(text_num)
    assert parsed_num.year == 2025
    assert parsed_num.month == 4
    assert parsed_num.day == 15
    assert parsed_num.hour == 10


def test_detect_date_english_text():
    text_en = "Published on 18 October 2025 at 14:00 by tech desk."
    parsed_en = detect_date(text_en)
    assert parsed_en.year == 2025
    assert parsed_en.month == 10
    assert parsed_en.day == 18
    assert parsed_en.hour == 14

    text_en2 = "Event scheduled for November 12, 2026."
    parsed_en2 = detect_date(text_en2)
    assert parsed_en2.year == 2026
    assert parsed_en2.month == 11
    assert parsed_en2.day == 12


def test_detect_date_raw_metadata():
    raw_iso = "2026-03-20T08:30:00Z"
    parsed = detect_date("Какой-то текст новости", raw_date=raw_iso)
    assert parsed.year == 2026
    assert parsed.month == 3
    assert parsed.day == 20
    assert parsed.hour == 8
    assert parsed.minute == 30


def test_detect_date_fallback():
    before = datetime.utcnow() - timedelta(seconds=2)
    parsed = detect_date("Обычная статья без дат и временных указателей.")
    after = datetime.utcnow() + timedelta(seconds=2)
    assert before <= parsed <= after


def test_clickbait_and_explicit():
    clickbait_title = "ШОК!!! ВЫ НЕ ПОВЕРИТЕ ЧТО ПРОИЗОШЛО С КУРСОМ ВАЛЮТ СРОЧНО!!!"
    calm_title = "Министерство финансов опубликовало плановый отчет"
    assert clickbait_score(clickbait_title) > 0.4
    assert clickbait_score(calm_title) < 0.2

    assert is_explicit("Новость содержит 18+ контент и насилие") is True
    assert is_explicit("Новость об открытии новой библиотеки") is False


def test_class_interface_and_aliases():
    assert NewsClassifierService is NewsAnalyzerML
    assert parse_date is detect_date
    assert extract_tags is detect_tags

    analysis = NewsAnalyzerML.analyze(
        title="10 ноября 2026: Прорыв в сфере ИИ в Москве",
        content="Искусственный интеллект и нейросети ускорили разработку в 10 раз.",
    )
    assert analysis["language"] == "ru"
    assert analysis["region"] == "Москва"
    assert any(t in {"ИИ", "Нейросети"} for t in analysis["tags"])
    assert analysis["published_at"].year == 2026
    assert analysis["published_at"].month == 11
    assert analysis["published_at"].day == 10


def test_api_ml_analyze_does_not_tag_common_words_as_ai(client, user_headers):
    response = client.post(
        "/api/ml/analyze",
        headers=user_headers,
        json={
            "title": "Городские службы и общественные организации координируют работу",
            "content": "Компания увеличила инвестиции в производство.",
        },
    )
    assert response.status_code == 200
    assert "ИИ" not in response.json()["tags"]


def test_api_ml_analyze_endpoint(client, user_headers):
    payload = {
        "title": "ШОК: Новая нейросеть представлена в Москве 15 мая 2026 года в 12:00!",
        "content": "Искусственный интеллект продемонстрировал рекордные результаты в обработке больших данных.",
    }
    response = client.post("/api/ml/analyze", json=payload, headers=user_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["language"] == "ru"
    assert data["region"] == "Москва"
    assert isinstance(data["tags"], list)
    assert any(t in {"ИИ", "Нейросети"} for t in data["tags"])
    assert data["clickbait_score"] > 0.2
    assert "2026-05-15" in data["published_at"]
