# Комплект QA для [задачи #68](https://github.com/PavelFroget/Pulse_News/issues/68)

- `test_data_integrity.py` — 11 проверок API и БД: регистрация и вход, смена роли, история, закладки, настройки, фильтры, повтор покупки Premium.
- `test_data_integrity_browser.py` — 2 сценария Chromium: сверка закладок, истории, интересов и Premium с API после перезагрузки и нового входа.
- `conftest.py` — фабрика синтетических аккаунтов. База SQLite создаётся общей фикстурой `qa/backend/conftest.py`.
- [Отчёт](Отчет_тестирования.md) и [описание задачи](Описание_задачи.md).

## Запуск

PowerShell из корня репозитория в отдельном Python-окружении:

```powershell
python -m pip install -r qa/backend/requirements-qa.txt
$env:REQUIRE_POSTGRES = 'false'
$env:USE_PULSE_HEADER = 'false'
$env:PAYMENT_MODE = 'test'
$env:ENABLE_TELEGRAM_PARSING = 'false'
$qaDirs = 'norecursedirs=.* [[]Testing]* Auto&testcases node_modules .venv frontend'
python -m pytest -o $qaDirs -rx -k 'test_data_integrity and not test_data_integrity_browser'
```

Для полного прогона с Chromium и связанными проверками отката и повторных запросов:

```powershell
python -m pip install 'playwright==1.64.1'
python -m playwright install chromium --only-shell
$env:VITE_API_URL = '/api'
$env:VITE_AUTH_HEADER = 'Authorization'
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
python -m pytest -o $qaDirs -rx -k 'test_data_integrity or test_database_resilience or test_saved_filter_replay_with_the_same_key_keeps_one_record'
```

Браузерные тесты запускают сборку фронтенда и реальный API на свободном локальном порту. Новый контекст Chromium имитирует второе устройство без общей сессии и локального хранилища. Платёж выполняется имитатором. Папка задачи не входит в штатный сбор CI; указанная настройка добавляет её и оставляет старые папки `[Testing]` исключёнными.

`XFAIL` означает воспроизведённый известный дефект. Для просмотра фактических падений используй `--runxfail`; после исправления соответствующую отметку следует снять.
