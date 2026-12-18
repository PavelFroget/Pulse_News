# Комплект QA для [задачи #73](https://github.com/PavelFroget/Pulse_News/issues/73)

Проверка Telegram-парсинга, нормализации и публикации постов в ленту PulseNews.

- `test_telegram_publication.py` — сквозные проверки API-создания источника, нормализации и публикации материала в `/api/news`.
- Основные модульные и регрессионные проверки находятся в `qa/backend/test_telegram_parsing.py` (парсинг предпросмотра и API, сущности, медиа, обрезка 20 000 символов, `forward_origin` без ПДн, удаление, `raw_message_ref`, событие `telegram.post.created`, FloodWait/backoff, `suspended` после 5 ошибок авторизации, загрузка разрывов последовательности и закрытие через 24 часа).
- [Описание задачи](Описание_задачи.md)
- [Отчёт тестирования](Отчет_тестирования.md)

## Запуск

Из корня репозитория в окружении с зависимостями `backend/requirements.txt` и `qa/backend/requirements-qa.txt`:

```powershell
$env:PYTHONIOENCODING = 'utf-8'
python -m pytest -c qa/backend/pytest.ini qa/backend/test_telegram_parsing.py
Push-Location (Get-ChildItem qa/backend -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'test_telegram_publication.py') })
python -m pytest -c ..\pytest.ini test_telegram_publication.py
Pop-Location
```

Проверки не обращаются к настоящему Telegram: сетевой ответ предпросмотра и MTProto-ошибки подменяются mock-объектами, а база создаётся временная SQLite.

## Что исправлено в коде

- Добавлены поля `news.raw_message_ref`, `sources.auth_error_count`, `sources.retry_after_at`, `sources.gap_started_at`, `sources.pending_gap_ids`, `sources.gap_cutoff_id` и outbox-таблица `telegram_post_events` с безопасной миграцией существующих SQLite/PostgreSQL баз.
- Новый Telegram-пост сохраняет `raw_message_ref = telegram:<channel>/<post_id>` и публикует событие `telegram.post.created`; повторный парсинг идемпотентен.
- `forward_origin` сохраняется только как обезличенный тип (`type`, `forwarded`); комментарии и ответы не попадают в текст и метаданные.
- `FloodWaitError` переводит источник в ожидание с backoff (`retry_after_at`), 5 ошибок авторизации подряд переводят источник в `suspended`.
- Разрывы последовательности ID постов отслеживаются и закрываются запросом пропущенных ID; по истечении 24 часов фиксируется alert и разрыв закрывается.
- Источник Telegram, созданный парсером, получает `legal_consent_flag=true`, `status=active` и `access_method=preview|mtproto`.
