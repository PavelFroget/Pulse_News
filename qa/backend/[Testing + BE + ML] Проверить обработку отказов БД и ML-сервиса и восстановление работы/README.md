# Комплект QA для [задачи #74](https://github.com/PavelFroget/Pulse_News/issues/74)

Проверка отказов БД и ML-сервиса, деградации, алертов и восстановления PulseNews.

## Состав

- `qa/backend/test_resilience_alerts.py` — 7 сценариев: отказ и восстановление БД с 503 без 500/стека, отсутствие PII/секретов в логах и алертах, однократность алерта на инцидент, деградация ML с fallback, работа ML при недоступной БД, fallback дедупликации без блокировки парсинга, восстановление ML под конкурентной нагрузкой, идемпотентный повтор операции.
- `qa/backend/test_database_resilience.py` — восстановление после пропадания файла БД, откат регистрации при обрыве соединения, таймауты пула и statement timeout, откат парсер-батча.
- `qa/backend/test_ml_circuit_breaker.py`, `qa/backend/test_ml_service.py` — состояния Circuit Breaker (CLOSED/OPEN/HALF-OPEN), автоматическое восстановление, fallback и защита детекторов.
- `qa/backend/test_idempotency.py` — повторные запросы с `Idempotency-Key` не создают дубли операций.
- [Описание задачи](Описание_задачи.md)
- [Отчёт тестирования](Отчет_тестирования.md)

## Запуск

Из корня репозитория в окружении с зависимостями `backend/requirements.txt` и `qa/backend/requirements-qa.txt`:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
python -m pytest -c qa/backend/pytest.ini qa/backend/test_resilience_alerts.py qa/backend/test_database_resilience.py qa/backend/test_ml_circuit_breaker.py qa/backend/test_ml_service.py qa/backend/test_idempotency.py -q
```

## Как воспроизвести сценарии отказа вручную

1. **Недоступная БД.** Остановите БД/переименуйте файл SQLite (локально `backend/news_aggregator.db`) или укажите `DATABASE_URL` на недоступный хост и перезапустите API. `GET /api/health` вернёт `503 {"db":"down"}`, остальные API — `503 {"detail":"База данных временно недоступна"}` без 500 и стектрейса. В логах появится `ALERT database.unavailable`, после возврата БД — `ALERT database.recovered`, сервис восстановится автоматически.
2. **Недоступный ML.** В работающем приложении доведите Circuit Breaker до `OPEN` (5 ошибок классификации/саммаризации подряд или `POST` с ошибкой в ML-бэкенде при интеграции модели). `GET /api/ml/status` покажет `state=OPEN`, `/api/ml/analyze` и `/api/ml/summary` вернут `200` с `status=fallback` и `is_fallback=true`, а лента, авторизация и остальные API продолжат работать. В логах — `ALERT ml.degraded`; после `recovery_timeout` и успешного вызова — `ALERT ml.recovered` и `state=CLOSED`.
3. **Дедупликация.** При сбое `vectorize`/поиска дублей материал сохраняется по URL-идентичности, в лог пишется `ALERT ml.degraded {"reason":"dedup_fallback"}`.
4. **Логи и алерты.** Алерты пишутся логгером `pulsenews.alerts` в формате `ALERT <event> {json}` только с разрешёнными скалярными полями (`reason`, `failures`, `route`, `status` и т.п.); тексты ошибок, пароли, email, токены и payload запросов не логируются.
