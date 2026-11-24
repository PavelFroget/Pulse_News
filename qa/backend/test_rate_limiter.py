# -*- coding: utf-8 -*-
"""Тесты защиты от перебора паролей (LoginRateLimiter).

Проверяет:
1. Ограничение попыток входа по IP и email.
2. Блокировку (HTTP 429 Too Many Requests) и заголовок Retry-After после превышения лимита.
3. Сброс счётчика при успешной авторизации.
4. Корректную обработку прокси-заголовков X-Forwarded-For и X-Real-IP.
5. Изоляцию счётчиков между разными IP/пользователями.
6. Восстановление доступа после истечения времени блокировки.
"""
import time
from unittest.mock import MagicMock

try:
    from fastapi import HTTPException
    from starlette.requests import Request
except ImportError:
    from backend.app.rate_limiter import HTTPException, Request  # type: ignore

from backend.app.rate_limiter import LoginRateLimiter


def _make_mock_request(client_ip="127.0.0.1", headers=None):
    """Вспомогательная функция для создания Mock-запроса."""
    req = MagicMock(spec=Request)
    req.client = MagicMock()
    req.client.host = client_ip
    req.headers = headers or {}
    return req


def test_rate_limiter_allows_initial_attempts():
    """В пределах лимита попытки разрешены."""
    limiter = LoginRateLimiter(max_failed_attempts=3, lockout_seconds=10, window_seconds=10)
    req = _make_mock_request("192.168.1.100")

    # Должен успешно проходить проверку
    limiter.check_rate_limit(req, email="test@example.com")

    # 1-я и 2-я неудачи
    limiter.record_failure(req, email="test@example.com")
    limiter.record_failure(req, email="test@example.com")

    status = limiter.get_status(req, email="test@example.com")
    assert status["is_locked"] is False
    assert status["attempts_used"] == 2
    assert status["remaining_attempts"] == 1


def test_rate_limiter_blocks_after_threshold():
    """После max_failed_attempts попыток входа выбрасывается HTTPException 429."""
    limiter = LoginRateLimiter(max_failed_attempts=3, lockout_seconds=60, window_seconds=60)
    req = _make_mock_request("10.0.0.1")
    email = "target@example.com"

    # Регистрируем 3 ошибки
    for _ in range(3):
        limiter.record_failure(req, email=email)

    # 4-я попытка должна вызвать 429 Too Many Requests
    try:
        limiter.check_rate_limit(req, email=email)
        assert False, "Ожидалось исключение HTTPException(429)"
    except HTTPException as exc:
        assert exc.status_code == 429
        assert "Слишком много неудачных попыток" in exc.detail
        assert "Retry-After" in exc.headers
        assert int(exc.headers["Retry-After"]) > 0


def test_rate_limiter_blocks_by_email_across_different_ips():
    """Защита от распределённого перебора одного аккаунта с разных IP."""
    limiter = LoginRateLimiter(max_failed_attempts=3, lockout_seconds=60, window_seconds=60)
    target_email = "victim@example.com"

    req1 = _make_mock_request("1.1.1.1")
    req2 = _make_mock_request("2.2.2.2")
    req3 = _make_mock_request("3.3.3.3")

    limiter.record_failure(req1, email=target_email)
    limiter.record_failure(req2, email=target_email)
    limiter.record_failure(req3, email=target_email)

    # Теперь запрос даже с 4-го нового IP для этой же почты должен блокироваться
    req4 = _make_mock_request("4.4.4.4")
    try:
        limiter.check_rate_limit(req4, email=target_email)
        assert False, "Ожидалась блокировка по email"
    except HTTPException as exc:
        assert exc.status_code == 429


def test_rate_limiter_reset_on_success():
    """Успешный логин сбрасывает счётчик неудачных попыток."""
    limiter = LoginRateLimiter(max_failed_attempts=3, lockout_seconds=60, window_seconds=60)
    req = _make_mock_request("10.10.10.10")
    email = "user@example.com"

    # 2 неудачи
    limiter.record_failure(req, email=email)
    limiter.record_failure(req, email=email)
    assert limiter.get_status(req, email=email)["attempts_used"] == 2

    # Успешный вход
    limiter.record_success(req, email=email)

    # Счётчик сброшен
    status = limiter.get_status(req, email=email)
    assert status["attempts_used"] == 0
    assert status["remaining_attempts"] == 3
    assert status["is_locked"] is False


def test_rate_limiter_client_ip_proxy_headers():
    """Корректное извлечение реального IP из X-Forwarded-For и X-Real-IP."""
    limiter = LoginRateLimiter()

    # Заголовок X-Forwarded-For с цепочкой прокси
    req_xff = _make_mock_request("127.0.0.1", headers={"x-forwarded-for": "203.0.113.195, 198.51.100.1"})
    assert limiter._get_client_ip(req_xff) == "203.0.113.195"

    # Заголовок X-Real-IP
    req_xreal = _make_mock_request("127.0.0.1", headers={"x-real-ip": "198.51.100.42"})
    assert limiter._get_client_ip(req_xreal) == "198.51.100.42"

    # Без прокси - прямой IP
    req_direct = _make_mock_request("192.0.2.1")
    assert limiter._get_client_ip(req_direct) == "192.0.2.1"


def test_rate_limiter_expiration_after_lockout():
    """После истечения времени блокировки доступ возобновляется."""
    limiter = LoginRateLimiter(max_failed_attempts=2, lockout_seconds=0.1, window_seconds=0.1)
    req = _make_mock_request("172.16.0.5")
    email = "quick_expire@test.local"

    limiter.record_failure(req, email=email)
    limiter.record_failure(req, email=email)

    # Заблокирован
    try:
        limiter.check_rate_limit(req, email=email)
        assert False
    except HTTPException:
        pass

    # Ждём завершения блокировки
    time.sleep(0.15)

    # Проверка снова проходит успешно
    limiter.check_rate_limit(req, email=email)
    status = limiter.get_status(req, email=email)
    assert status["is_locked"] is False
