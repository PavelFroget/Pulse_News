# QA #65 — соответствие функциональным требованиям

- [Матрица, доказательства, риски и ограничения](Отчет_тестирования.md)
- [Описание для PR](Описание_задачи.md)

Локально, из корня репозитория, Python-окружением с зависимостями `qa/backend/requirements-qa.txt`:

```powershell
python -m pytest -q qa/backend/test_news_feed.py qa/backend/test_bookmarks.py qa/backend/test_ml_service.py qa/backend/test_telegram_parsing.py qa/backend/test_auth.py
python -m pytest --import-mode=importlib -o addopts='' -o norecursedirs= -q qa/backend -k test_source_content_reaches_feed
python -m pytest -o addopts='' -q qa/backend/test_auth_cookies.py qa/backend/test_load_guards.py qa/backend/test_admin.py::test_source_requires_consent qa/backend/test_security_regressions.py::test_ai_summary_quota_is_atomic qa/backend/test_security_regressions.py::test_history_limit_validation qa/backend/test_resilience_alerts.py::test_dedup_ml_failure_degrades_to_url_identity_without_blocking
```

Smoke интерфейса стенда по безопасным чтениям и демо-входам описан в `qa/backend/[Testing + BE] 71 - Финальный smoke релизной сборки/README.md`. Повторная матрица должна сохранять различие «проверено на стенде», «подтверждено локальными тестами» и «не проверено».
