# PulseNews — агрегатор новостей

[![PulseNews CI](https://github.com/PavelFroget/Pulse_News/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/PavelFroget/Pulse_News/actions/workflows/ci.yml)

Сервис собирает новости с сайтов и публичных страниц Telegram, классифицирует их и формирует ленту с фильтрами, закладками и краткими пересказами.

## Подвал (#12)

Контакты и копирайт в `frontend/src/components/footerInfo.js` сохранены из исходного проекта и требуют подтверждения перед публикацией. Навигация задана в `Footer.jsx`. Пункты экспорта и отключения рекламы открывают сравнение тарифов. Остальные юридические тексты не согласованы с аналитиком.

## Стек технологий

- Backend: Python 3.11+ (в Docker-образе 3.12), FastAPI, SQLAlchemy 2, Pydantic Settings, SQLite (локально) / PostgreSQL (стенд), JWT, APScheduler, Telethon.
- Frontend: Node.js 20+ (в Docker-образе 20/22), React 18, Vite 5, React Router, Tailwind CSS.
- Развёртывание: Docker Compose (опционально), start-скрипты для Windows.

## Требования к окружению

- Python 3.11 или новее (`python --version`).
- Node.js 20 или новее и npm (`node --version`, `npm --version`) — для запуска интерфейса без Docker.
- Docker Desktop с Compose 2.24+ — только для запуска через Docker.
- Свободные локальные порты `8000` (API) и `5173` (интерфейс).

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

Проверка после запуска (в третьем терминале из корня):

```sh
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:5173/api/health
```

Ожидается `200` и JSON с `"db":"up"`. После этого откройте <http://127.0.0.1:5173> — интерфейс доступен, Swagger UI — на <http://127.0.0.1:8000/api/docs>. В деморежиме доступны тестовые аккаунты `user@pulsenews.local` / `Demo123!`, `premium@pulsenews.local` / `Demo123!`, `admin@pulsenews.local` / `Admin123!`.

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

## Отказоустойчивость БД и ML

- При недоступной БД `/api/health` возвращает `503 {"db":"down"}`, остальные API — `503 {"detail":"База данных временно недоступна"}` без 500 и стектрейса; после возврата БД соединение восстанавливается автоматически.
- При недоступности ML Circuit Breaker переводит сервис в режим fallback: `/api/ml/analyze` и `/api/ml/summary` возвращают `200` с `status=fallback` и `is_fallback=true`, остальные API продолжают работать. После `recovery_timeout` и успешного вызова breaker автоматически закрывается.
- Алерты пишутся логгером `pulsenews.alerts` в формате `ALERT <event> {json}`: `database.unavailable`, `database.recovered`, `ml.degraded`, `ml.recovered`. В логи и алерты не попадают payload запросов, тексты исключений, ПДн и секреты.
- Воспроизведение сценариев отказа и чек-лист — в [комплекте QA #74](qa/backend/[Testing + BE + ML] Проверить обработку отказов БД и ML-сервиса и восстановление работы/README.md).

## Безопасность

Настройки по умолчанию безопасны: CORS закрыт, демо-режим запрещён при `REQUIRE_POSTGRES=true`, управление парсерами доступно только администратору, а исходящие URL парсера проверяются на SSRF. Подробности и история исправлений — в [отчёте по безопасности](info/security-audit-30.md).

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

Ошибки API содержат поле `detail`. Для 422 это список ошибок с полями `loc`, `type` и `msg`. При блокировке повторных попыток входа сервер возвращает 429 и заголовок `Retry-After` в секундах.


## Рекламные места (#14)

В `frontend/src/components/Layout.jsx` для всех страниц заданы три позиции. Верхняя (970 × 90) и нижняя (728 × 90) сужаются по ширине экрана. Боковая (300 × 250) при ширине окна меньше 1600 px переходит под контент. Для Premium и администраторов места скрыты.

Форматы заданы в `frontend/src/components/AdSlot.jsx`. Для подключения рекламы передайте адаптивный компонент внутрь соответствующего блока, например `<AdSlot position="top"><Campaign /></AdSlot>`. Без содержимого видна некликабельная заглушка.
