# Комплект QA для [задачи #27](https://github.com/PavelFroget/Pulse_News/issues/27)

- `test_retry_operations.py` — 7 проверок API и состояния БД, включая повторную доставку тестового платёжного вебхука.
- `test_retry_browser.py` — 10 проверок в Chromium: двойной клик и повторный Enter, потеря ответа и повтор с тем же `Idempotency-Key` для регистрации и тега, изменение данных, оплата, формы учётных данных и закладка.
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

## Проверка FE-идемпотентности (#8)

После сборки frontend и установки Playwright из раздела выше:

```powershell
python -m pytest -o $qaDirs -rx -k 'test_registration_double_click_sends_one_request or test_registration_repeated_enter_sends_one_request or test_registration_retry_after_response_loss_recovers_the_account or test_tag_double_click_then_retry_after_response_loss or test_tag_repeated_enter_sends_one_request or test_tag_changed_form_data_gets_new_idempotency_key'
```

Ожидается `6 passed`. Маркер `QA27-FE-01` снят: регистрация с повтором после потерянного ответа теперь восстанавливает аккаунт.
