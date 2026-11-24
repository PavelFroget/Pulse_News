# -*- coding: utf-8 -*-
"""Тесты защиты ML-сервиса от падений (Circuit Breaker & Fallbacks).

Проверяет:
1. Состояния MLCircuitBreaker (CLOSED, OPEN, HALF-OPEN).
2. Автоматический переход в OPEN при достижении порога ошибок.
3. Возврат fallback-результатов без падения всего сервиса.
4. Самовосстановление (HALF-OPEN -> CLOSED) после таймаута и успешного вызова.
5. Устойчивость детекторов к аномальным входным данным и исключениям.
"""
import time
from typing import List, Optional

from backend.ml_models.service import (
    MLCircuitBreaker,
    NewsClassifierService,
    _fallback_analyze,
    _fallback_summary,
    _sanitize_text,
    clickbait_score,
    detect_category,
    detect_date,
    detect_language,
    detect_region,
    detect_tags,
    is_explicit,
)


def test_circuit_breaker_initial_state():
    """Проверка начального состояния Circuit Breaker (CLOSED)."""
    cb = MLCircuitBreaker(failure_threshold=3, recovery_timeout=2)
    assert cb.state == "CLOSED"
    assert cb.is_call_allowed() is True
    assert cb.failure_count == 0


def test_circuit_breaker_trips_to_open():
    """При превышении failure_threshold Breaker переходит в состояние OPEN."""
    cb = MLCircuitBreaker(failure_threshold=3, recovery_timeout=2)
    
    cb.record_failure("error 1")
    assert cb.state == "CLOSED"
    assert cb.is_call_allowed() is True

    cb.record_failure("error 2")
    assert cb.state == "CLOSED"
    assert cb.is_call_allowed() is True

    # 3-я ошибка достигает порога -> переход в OPEN
    cb.record_failure("error 3")
    assert cb.state == "OPEN"
    assert cb.is_call_allowed() is False
    assert cb.last_error == "error 3"


def test_circuit_breaker_half_open_and_recovery():
    """После истечения таймаута Breaker переходит в HALF-OPEN и возвращается в CLOSED при успехе."""
    cb = MLCircuitBreaker(failure_threshold=2, recovery_timeout=0.1)
    
    cb.record_failure("err1")
    cb.record_failure("err2")
    assert cb.state == "OPEN"
    assert cb.is_call_allowed() is False

    # Ждём завершения таймаута
    time.sleep(0.15)
    
    # Теперь состояние HALF-OPEN, вызов разрешён для проверки
    assert cb.is_call_allowed() is True
    assert cb.state == "HALF-OPEN"

    # Успешный вызов возвращает Breaker в CLOSED
    cb.record_success()
    assert cb.state == "CLOSED"
    assert cb.failure_count == 0


def test_circuit_breaker_half_open_failure_reopens():
    """Если вызов в HALF-OPEN завершился неудачей, Breaker немедленно возвращается в OPEN."""
    cb = MLCircuitBreaker(failure_threshold=2, recovery_timeout=0.1)
    cb.record_failure("err1")
    cb.record_failure("err2")
    assert cb.state == "OPEN"

    time.sleep(0.15)
    assert cb.is_call_allowed() is True
    assert cb.state == "HALF-OPEN"

    # Ошибка во время проверки -> немедленно OPEN
    cb.record_failure("err3")
    assert cb.state == "OPEN"
    assert cb.is_call_allowed() is False


def test_circuit_breaker_manual_reset():
    """Ручной сброс возвращает Breaker в исходное рабочее состояние."""
    cb = MLCircuitBreaker(failure_threshold=2, recovery_timeout=10)
    cb.record_failure("err1")
    cb.record_failure("err2")
    assert cb.state == "OPEN"

    cb.reset()
    assert cb.state == "CLOSED"
    assert cb.failure_count == 0
    assert cb.is_call_allowed() is True


def test_ml_sanitize_text():
    """Проверка санитизации и ограничения длины входного текста."""
    # Пустой ввод
    assert _sanitize_text("") == ""
    assert _sanitize_text(None) == ""

    # Нормальный текст
    assert _sanitize_text("Привет мир!") == "Привет мир!"

    # Слишком длинный текст обрезается до max_length
    huge_text = "А" * 100000
    sanitized = _sanitize_text(huge_text, max_length=500)
    assert len(sanitized) == 500


def test_fallback_helpers():
    """Проверка структуры и данных fallback-ответов."""
    fallback_sum = _fallback_summary("Тестовый заголовок", "Тестовое содержание.")
    assert "summary" in fallback_sum
    assert "status" in fallback_sum
    assert fallback_sum["status"] == "fallback"
    assert "fallback" in fallback_sum["model_version"]

    fallback_an = _fallback_analyze("Тестовая новость про технологии и ИИ в Москве.")
    assert "category" in fallback_an
    assert "tags" in fallback_an
    assert "region" in fallback_an
    assert "language" in fallback_an
    assert "is_fallback" in fallback_an
    assert fallback_an["is_fallback"] is True


def test_detector_exception_shielding():
    """Все детекторы защищены от неожиданных типов данных и исключений."""
    assert detect_language(None) == "ru"
    assert detect_region(None) == "Мир"
    assert detect_category(None) == "Общество"
    assert detect_tags(None) == []
    assert clickbait_score(None) == 0.0
    assert is_explicit(None) is False
    assert detect_date(None) is not None


def test_service_resilience_when_breaker_open():
    """NewsClassifierService отдаёт fallback при открытом Breaker без падения."""
    service = NewsClassifierService()
    # Искусственно переводим Breaker в OPEN
    service.breaker.trip("Simulated outage")
    
    # summarize не падает, а возвращает fallback
    res_sum = service.summarize("Любой заголовок", "Любой текст новости")
    assert res_sum["status"] == "fallback"
    assert "fallback" in res_sum["model_version"]

    # classify не падает, а возвращает fallback
    res_class = service.classify("Любой заголовок", "Любой текст новости")
    assert "category" in res_class
    assert res_class.get("is_fallback") is True

    # Возвращаем в нормальное состояние
    service.breaker.reset()
