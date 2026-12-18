# Комплект QA для [задачи #70](https://github.com/PavelFroget/Pulse_News/issues/70)

Проверка производительности ключевых API PulseNews под согласованной нагрузкой.

## Состав

- [Описание задачи](Описание_задачи.md)
- [Отчёт тестирования](Отчет_тестирования.md) — профиль нагрузки, метрики RPS/latency/ошибок/ресурсов, проверка квоты и ограничения.
- `metrics-local-2026-12-18.json` — сырые результаты локального прогона `qa/load/benchmark.py`: все фазы, маршруты, процентили, статусы, проверка лимита 60 запросов/мин.
- `server-resources-local-2026-12-18.json` — сырые замеры CPU/памяти процесса сервера (117 точек, интервал 2 с).
- `qa/load/benchmark.py`, `qa/load/README.md` — нагрузочный сценарий и инструкция.

## Как воспроизвести локально

Из корня репозитория в окружении с зависимостями `backend/requirements.txt` (нужен `httpx`) запустите API на чистой SQLite:

```powershell
Remove-Item .\pulsenews-load-local.db -ErrorAction SilentlyContinue
$env:DATABASE_URL = 'sqlite:///./pulsenews-load-local.db'
$env:SECRET_KEY = 'load-test-secret-key-0123456789abcdef0123456789abcdef'
$env:DEMO_MODE = 'true'
$env:SEED_ON_START = 'true'
$env:ENABLE_SCHEDULER = 'false'
$env:FEED_CACHE_TTL_SECONDS = '10'
$env:API_RATE_LIMIT_ENABLED = 'true'
$env:DB_TIMEOUT = '5'
$env:POOL_SIZE = '8'
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Во втором терминале:

```powershell
python qa/load/benchmark.py --url http://127.0.0.1:8000 --rps 20 --peak-rps 60 --steady 120 --peak 20 --recovery 90 --output load-results-local.json
```

Ненулевой exit code означает ошибки, потерянные запросы, фактический RPS ниже 98% цели или p95 кэшированной ленты выше 500 мс. Для стенда с PostgreSQL и двумя репликами используйте `qa/load/compose.yml` по инструкции в `qa/load/README.md`.
