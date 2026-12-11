# PulseNews — агрегатор новостей

[![PulseNews CI](https://github.com/PavelFroget/Pulse_News/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/PavelFroget/Pulse_News/actions/workflows/ci.yml)

Сервис собирает новости с сайтов и публичных страниц Telegram, классифицирует их и формирует ленту с фильтрами, закладками и краткими пересказами.

- **Бэкенд:** Python 3.11+, FastAPI, SQLAlchemy, Pydantic, PyJWT. Локально — SQLite, на стенде — PostgreSQL 16.
- **Интерфейс:** React 18, Vite, Tailwind CSS. Для запуска без Docker нужен Node.js 22+ с npm.
- **Развёртывание:** Docker Compose и Nginx локально; OpenTofu, Yandex Serverless Containers, Container Registry и Lockbox на стенде. Для автодеплоя подготовлен workflow GitHub Actions.

## Запуск через Docker

Из корня репозитория, с запущенным Docker и Compose 2.24+:

```sh
docker compose up -d --build --wait
```

| Что открыть | Адрес |
| --- | --- |
| Интерфейс | <http://127.0.0.1:5173> |
| Swagger UI | <http://127.0.0.1:8000/api/docs> |
| Схема OpenAPI | <http://127.0.0.1:8000/api/openapi.json> |
| Проверка API и БД | <http://127.0.0.1:8000/api/health> |

При первом запуске бэкенд создаёт таблицы и заполняет справочники и учебные новости. Compose хранит SQLite в томе `pulsenews_news_data`. `docker compose down` останавливает сервисы без удаления данных. На Windows также доступны `start\start.bat` и `start\stop.bat`.

## Запуск без Docker

Из корня репозитория создайте окружение `python -m venv .venv` и активируйте его (`.\.venv\Scripts\Activate.ps1` в PowerShell или `source .venv/bin/activate` в Bash). Затем:

```sh
python -m pip install -r backend/requirements.txt
python -c "from backend.main import initialize; initialize()"
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

`initialize()` можно запускать повторно: он создаёт недостающие таблицы и применяет обновления схемы, в том числе [миграцию ключей дедупликации](backend/docs/dedup/README.md). Отдельного Alembic-проекта нет; при обычном старте API инициализация выполняется автоматически. SQLite по умолчанию — `backend/news_aggregator.db`.

В другом терминале из корня репозитория:

```sh
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --strictPort
```

Vite проксирует `/api` на `127.0.0.1:8000`. Для проверки сборки интерфейса выполните `npm run build` из `frontend/`.

## Настройки `.env`

Для локального запуска с настройками скопируйте [backend/.env.example](backend/.env.example) в `.env` **в корне репозитория**, не перезаписывая существующий файл. И Python, и Compose читают этот файл; Compose переопределяет `DATABASE_URL` и `PORT` своими локальными значениями. Переменные окружения имеют приоритет над `.env` при запуске Python без Docker.

| Настройка | Что делает |
| --- | --- |
| `DEMO_MODE`, `SEED_ON_START` | Локально включены: учебные данные и публичные [демо-аккаунты](backend/db/seed.py). На стенде `DEMO_MODE=false`: демо-учётки не создаются. |
| `SECRET_KEY` | С пустым значением демопроцесс генерирует временный ключ, поэтому перезапуск сбрасывает сессии. Вне деморежима нужен отдельный случайный ключ от 32 байт. |
| `DATABASE_URL`, `DB_PATH`, `REQUIRE_POSTGRES` | DSN, путь локальной SQLite и запрет на подмену PostgreSQL локальным файлом. На стенде DSN и JWT-ключ поступают из Lockbox. |
| `ENABLE_SCHEDULER`, `ENABLE_TELEGRAM_PARSING` | По умолчанию выключены; стенд работает с подготовленными данными, без фонового парсинга. Настройка источников и опционального доступа через API описана в [инструкции по Telegram](backend/docs/telegram/README.md). |
| `CORS_ORIGINS` | Origin через запятую; пусто — без межсайтового доступа. `*` предназначен для локального запуска. |
| `API_RATE_LIMIT_ENABLED`, `FEED_CACHE_TTL_SECONDS` | Лимит запросов с авторизацией: 60 в скользящую минуту на аккаунт, общий для всех сессий (429 и `Retry-After` при превышении); TTL кэша стандартной анонимной ленты. |
| `PAYMENT_MODE`, `PAYMENT_WEBHOOK_SECRET` | `test` включает локальную имитацию платежей без списаний, `disabled` отключает её. Секрет задайте только для проверки подписанных тестовых уведомлений. |
| `USE_PULSE_HEADER` | Включён в образе стенда: клиент передаёт токен в `X-PulseNews-Authorization`, поскольку `Authorization` зарезервирован Yandex Cloud. Локально используется `Authorization`. |
| `AD_REDIRECT_TARGETS`, `DEDUP_*` | Настройки [перехода по рекламным заглушкам](backend/docs/ads/README.md) и [дедупликации](backend/docs/dedup/README.md). |

Реальные ключи, файлы `.env`, сессии Telegram и облачные ключи не коммитьте. Интерфейс по умолчанию обращается к `/api` на своём origin; для локального Vite можно переопределить адрес через `VITE_API_URL` в `frontend/.env.local`. Переменные `VITE_*` попадают в публичную сборку и не подходят для секретов. См. [отчёт по аудиту секретов](info/audit-secrets.md).

## Основные API

- `GET /api/health` — готовность приложения и БД (503 при недоступной БД).
- `GET /api/news` — лента. `limit`: 1–50; для следующей страницы используйте `next_cursor` в `cursor` или `page`. Некорректные параметры дают 422; пустая выборка — 200 и `items: []`.
- `/api/auth` — регистрация, вход, обновление и завершение сессий. Access действует до 15 минут, refresh — до 30 дней. Неудачные попытки входа имеют отдельный лимит.
- `/api/users`, `/api/bookmarks` — личные настройки, история, фильтры и закладки по текущему аккаунту.
- `/api/ml`, `/api/news/{id}/summary` — анализ текста и краткий пересказ. Полный контракт — в Swagger.
- `/api/subscriptions` — тестовое оформление и управление подпиской; `GET /api/subscriptions/plans` — список тарифов.
- `GET /api/ads/click` — переход к настроенной рекламной заглушке.

## Тесты

Из корня в активированном Python-окружении:

```sh
python -m pip install -r qa/backend/requirements-qa.txt -r qa/backend/requirements-lint.txt
python -m ruff check backend deploy/yandex-cloud qa/load
python -m pytest -c qa/backend/pytest.ini qa/backend/test_*.py
python -m unittest discover -s deploy/yandex-cloud
```

В PowerShell вместо команды pytest с шаблоном передайте список файлов:

```powershell
$tests = @(Get-ChildItem qa/backend/test_*.py | Select-Object -ExpandProperty FullName)
python -m pytest -c qa/backend/pytest.ini @tests
```

Бэкенд-тесты используют временную SQLite, тесты CD — подставные ответы облака. [Нагрузочный сценарий и результаты](qa/load/README.md) описывают отдельный запуск с PostgreSQL.

## Стенд в Yandex Cloud

Стенд публикует **сайт и API по одному HTTPS-адресу**: `/` — лента, `/api/docs` — Swagger, `/api/health` — готовность API и БД. [Инструкция по эксплуатации](deploy/yandex-cloud/README.md) описывает выкладку, проверку, откат и паузу без удаления данных. [Workflow CD Yandex Cloud Staging](.github/workflows/cd-yandex-cloud.yml) запускается только при `YC_STAGING_DEPLOY_ENABLED=true` и совпадении ветки с `YC_STAGING_BRANCH`; по умолчанию автодеплой выключен.
