# Комплект QA для [задачи #27](https://github.com/PavelFroget/Pulse_News/issues/27)

- `test_retry_operations.py` — 7 проверок API и состояния БД, включая повторную доставку тестового платёжного вебхука.
- `test_retry_browser.py` — 6 проверок в Chromium: двойной клик, потеря ответа после сохранения данных и перезагрузка страницы.
- `conftest.py` — фикстура отдельного тестового пользователя поверх общей временной SQLite из `qa/backend/conftest.py`.
- [Отчёт](Отчет_тестирования.md) — покрытие, выявленные проблемы и оставшиеся проверки.
- [Описание задачи](Описание_задачи.md) — User Story, критерии приёмки и краткий итог прогона.

## Запуск API-проверок

PowerShell, из корня репозитория, в Python-окружении с зависимостями проекта:

```powershell
python -m pip install -r qa/backend/requirements-qa.txt
$env:REQUIRE_POSTGRES = 'false'
$env:USE_PULSE_HEADER = 'false'
$env:PAYMENT_MODE = 'test'
$env:ENABLE_TELEGRAM_PARSING = 'false'
$qaDirs = 'norecursedirs=.* [[]Testing]* Auto&testcases node_modules .venv frontend'
python -m pytest -o $qaDirs -rx -k 'test_retry_operations or test_idempotency or test_subscription'
```

Папка #27 запускается отдельно от штатного CI. Команда подключает её к сбору тестов и оставляет старые папки `[Testing]` исключёнными. Путь с `[]` не передаётся позиционным аргументом: pytest может прочитать скобки как параметризацию. `test_idempotency` и `test_subscription` — существующие тесты, которые переиспользуются для #27.

## Запуск вместе с браузерными проверками

Из того же окружения и каталога:

```powershell
python -m pip install 'playwright==1.64.1'
python -m playwright install chromium --only-shell
$env:VITE_API_URL = '/api'
$env:VITE_AUTH_HEADER = 'Authorization'
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
python -m pytest -o $qaDirs -rx -k 'test_retry_operations or test_retry_browser or test_idempotency or test_subscription'
```

Браузерные тесты сами поднимают сборку фронтенда и API на свободном порту `127.0.0.1`. Для имитации потери ответа запрос сначала выполняется на локальном API, а затем Playwright прерывает доставку ответа браузеру. Платежи идут через локальный имитатор, загрузка материала для парсинга подменена тестовыми данными.

Известные дефекты отмечены `xfail(strict=True)`: `XFAIL` означает воспроизведённый дефект. После исправления снять отметку в соответствующем тесте. Для вывода фактических падений при повторном прогоне добавить `--runxfail`.
