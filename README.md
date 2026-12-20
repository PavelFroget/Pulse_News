# PulseNews — агрегатор новостей

[![PulseNews CI](https://github.com/PavelFroget/Pulse_News/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/PavelFroget/Pulse_News/actions/workflows/ci.yml)

Сервис собирает новости с сайтов и публичных страниц Telegram, классифицирует их и формирует ленту с фильтрами, закладками и краткими пересказами.

## Подвал (#12)

Контакты и копирайт в `frontend/src/components/footerInfo.js` сохранены из исходного проекта и требуют подтверждения перед публикацией. Навигация задана в `Footer.jsx`. Пункты экспорта и отключения рекламы открывают сравнение тарифов. Остальные юридические тексты не согласованы с аналитиком.

## Стек технологий

- Backend: Python 3.11+ (в Docker-образе 3.12), FastAPI, SQLAlchemy 2, Pydantic Settings, SQLite (локально) / PostgreSQL (стенд), JWT, APScheduler, Telethon.
- Frontend: Node.js 20+ (в Docker-образе 20/22), React 18, Vite 5, React Router, Tailwind CSS.
- Развёртывание: Docker Compose (опционально), Yandex Cloud (стенд), start-скрипты для Windows.

## Требования к окружению

- Python 3.11 или новее (`python --version`).
- Node.js 20 или новее и npm (`node --version`, `npm --version`) — для запуска интерфейса без Docker.
- Docker Desktop с Compose 2.24+ — только для запуска через Docker.
- Свободные локальные порты `8000` (API) и `5173` (интерфейс).

## Запуск через Docker

Docker Compose требует явно заданный `SECRET_KEY` (минимум 32 байта/символа). Для локального запуска можно сгенерировать его, например:

```bat
set SECRET_KEY=<случайная строка минимум 32 символа>
start\start.bat
```

`start\start.bat` сам сгенерирует временный `SECRET_KEY`, если он не задан, соберёт контейнеры и создаст тестовые аккаунты. Либо напрямую из корня репозитория, с запущенным Docker и Compose 2.24+:

```bash
# Linux/macOS: export SECRET_KEY="$(openssl rand -hex 32)"
export SECRET_KEY="<случайная строка минимум 32 символа>"
docker compose up -d --build --wait
docker compose exec backend python /app/scripts/seed_dev.py
```

| Что открыть | Адрес |
| --- | --- |
| Интерфейс | <http://127.0.0.1:5173> |
| Swagger UI | <http://127.0.0.1:8000/api/docs> |
| Схема OpenAPI | <http://127.0.0.1:8000/api/openapi.json> |
| Проверка API и БД | <http://127.0.0.1:8000/api/health> |

При первом запуске бэкенд создаёт таблицы и заполняет справочники и учебные новости; тестовые аккаунты автоматически не создаются — их явно создаёт `scripts/seed_dev.py`. Compose хранит SQLite в томе `pulsenews_news_data`. `docker compose down` останавливает сервисы без удаления данных. На Windows также доступны `start\start.bat` и `start\stop.bat`.

## Запуск без Docker

Из корня репозитория создайте окружение `python -m venv .venv` и активируйте его (`.\.venv\Scripts\Activate.ps1` в PowerShell или `source .venv/bin/activate` в Bash). Затем:

```sh
python -m pip install -r backend/requirements.txt
python -c "from backend.main import initialize; initialize()"
python scripts/seed_dev.py
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

`initialize()` можно запускать повторно: он создаёт недостающие таблицы и применяет обновления схемы, в том числе [миграцию ключей дедупликации](backend/docs/dedup/README.md). Отдельного Alembic-проекта нет; при обычном старте API инициализация выполняется автоматически. SQLite по умолчанию — `backend/news_aggregator.db`.

В другом терминале из корня репозитория:

```sh
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --strictPort
```

Проверка после запуска (в третьем терминале из корня):

```sh
curl http://127.0.0.1:8000/api/health
curl http://127.0.0.1:5173/api/health
```

Ожидается `200` и JSON с `"db":"up"`. После этого откройте <http://127.0.0.1:5173> — интерфейс доступен, Swagger UI — на <http://127.0.0.1:8000/api/docs>. Vite проксирует `/api` на `127.0.0.1:8000`. Для проверки сборки интерфейса выполните `npm run build` из `frontend/`.

## Тестовые аккаунты

Тестовые аккаунты создаются только явным идемпотентным скриптом `scripts/seed_dev.py` (локально или `docker compose exec backend python /app/scripts/seed_dev.py`). `SEED_ON_START=true` наполняет только каталоги, источники и новости; пользователи автоматически не создаются. Повторный запуск скрипта не создаёт дублей и приводит три тестовых аккаунта к паролю из `SEED_*_PASSWORD` (или значению по умолчанию), нужной роли и статусу `active`. В production (`ENV=production`) скрипт отказывается работать.

| Роль | Email | Пароль по умолчанию |
| :--- | :--- | :--- |
| Администратор | `admin@pulsenews.local` | `PnAdmin!6Hs2yL9c` |
| Пользователь | `user@pulsenews.local` | `PnUser!7Kx9mQ2v` |
| Премиум | `premium@pulsenews.local` | `PnPremium!4Rt8wZ3n` |

Подробнее: [TEST_ACCOUNTS.md](TEST_ACCOUNTS.md) (назначение ролей, переопределение паролей через `SEED_*_PASSWORD`, production-предупреждение).

## Пересчёт тегов новостей

После изменения правил тегирования существующие новости можно пересчитать тем же ML-сервисом:

```sh
python scripts/retag_news.py --dry-run
python scripts/retag_news.py
```

Скрипт обновляет только связи новостей с тегами, идемпотентен и использует ту же БД, что и backend (`DATABASE_URL` или `.env`). Для docker-стенда: `docker compose exec backend python /app/scripts/retag_news.py --dry-run`, затем без `--dry-run`.

---

## Аутентификация и безопасность

- **Access token** (JWT) хранится только в памяти фронтенда и передаётся в заголовке `Authorization: Bearer <token>`. В `localStorage`/`sessionStorage` токены не сохраняются.
- **Refresh token** хранится в `HttpOnly` cookie `refresh_token` (`SameSite=Lax`, `Path=/api/auth`; флаг `Secure` включается при `ENV=production` или `COOKIE_SECURE=true`). В теле ответа `/api/auth/login`, `/api/auth/register` и `/api/auth/refresh` refresh-токен не возвращается.
- **CSRF**: double-submit cookie `csrf_token` (`Path=/`, доступна JS) + заголовок `X-CSRF-Token`, обязательный для `POST /api/auth/refresh` и `POST /api/auth/logout` (при несовпадении — `403`).
- **Ротация и отзыв**: каждый `/api/auth/refresh` ротирует refresh-токен и csrf-cookie; повторное использование старого refresh-токена отклоняется и отзывает сессию. `POST /api/auth/logout` отзывает текущую сессию (`?all_devices=true` — все) и очищает cookie.
- **Восстановление сессии**: после перезагрузки страницы фронтенд вызывает `/api/auth/refresh` (cookie + CSRF), затем `/api/auth/me`.
- **`/api/ml/*`**: все эндпоинты требуют JWT и ограничены per-user rate limit (по умолчанию 60 запросов/мин; `ML_RATE_LIMIT_ENABLED`, `ML_RATE_LIMIT_PER_MINUTE`, `ML_RATE_LIMIT_WINDOW_SECONDS`). При превышении возвращается `429` с `Retry-After`, успешные ответы содержат `X-RateLimit-Limit` и `X-RateLimit-Remaining`. В Swagger/OpenAPI эндпоинты помечены как защищённые.
- **Сброс пароля**: `/api/auth/password-reset/request` возвращает только общее сообщение и не раскрывает reset-токен в ответе.

Переменные окружения описаны в `backend/.env.example`.

## Настройки `.env`

Для локального запуска с настройками скопируйте [backend/.env.example](backend/.env.example) в `.env` **в корне репозитория**, не перезаписывая существующий файл. И Python, и Compose читают этот файл; Compose переопределяет `DATABASE_URL` и `PORT` своими локальными значениями. Переменные окружения имеют приоритет над `.env` при запуске Python без Docker.

| Настройка | Что делает |
| --- | --- |
| `ENV`, `SEED_ON_START` | `ENV=production` включает production-проверки (в том числе Secure-cookie). `SEED_ON_START=true` наполняет справочники, источники и учебные новости; тестовые аккаунты создаются только `scripts/seed_dev.py`. |
| `SECRET_KEY` | В development с пустым значением генерируется временный ключ, поэтому перезапуск сбрасывает сессии. В production и при `REQUIRE_POSTGRES=true` нужен отдельный приватный ключ не короче 32 байт. |
| `DATABASE_URL`, `DB_PATH`, `REQUIRE_POSTGRES` | DSN, путь локальной SQLite и запрет на подмену PostgreSQL локальным файлом. На стенде DSN и JWT-ключ поступают из Lockbox. |
| `ENABLE_SCHEDULER`, `ENABLE_TELEGRAM_PARSING` | По умолчанию выключены; стенд работает с подготовленными данными, без фонового парсинга. Настройка источников и опционального доступа через API описана в [инструкции по Telegram](backend/docs/telegram/README.md). |
| `CORS_ORIGINS` | Origin через запятую; пусто — без межсайтового доступа (безопасное значение по умолчанию). `*` предназначен только для локальной разработки. |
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

Настройки по умолчанию безопасны: CORS закрыт, в production и при `REQUIRE_POSTGRES=true` обязателен приватный `SECRET_KEY` и PostgreSQL DSN, управление парсерами доступно только администратору, а исходящие URL парсера проверяются на SSRF. Подробности и история исправлений — в [отчёте по безопасности](info/security-audit-30.md).

## Основные API

- `GET /api/health` — готовность приложения и БД (503 при недоступной БД).
- `GET /api/news` — лента. `limit`: 1–50; для следующей страницы используйте `next_cursor` в `cursor` или `page`. Некорректные параметры дают 422; пустая выборка — 200 и `items: []`.
- `/api/auth` — регистрация, вход, обновление и завершение сессий. Access действует до 15 минут, refresh — до 30 дней. Неудачные попытки входа имеют отдельный лимит.
- `/api/users`, `/api/bookmarks` — личные настройки, история, фильтры и закладки по текущему аккаунту.
- `/api/ml`, `/api/news/{id}/summary` — анализ текста и краткий пересказ. Полный контракт — в Swagger.
- `/api/subscriptions` — тестовое оформление и управление подпиской; `GET /api/subscriptions/plans` — список тарифов.
- `GET /api/ads/click` — переход к настроенной рекламной заглушке.

## Тесты

Backend (топичные тесты и регрессии) из корня в активированном Python-окружении:

```sh
python -m pip install -r qa/backend/requirements-qa.txt -r qa/backend/requirements-lint.txt
python -m ruff check backend deploy/yandex-cloud qa/load
python -m pytest qa/backend/test_*.py -v -o addopts=
python -m unittest discover -s deploy/yandex-cloud
```

В PowerShell вместо команды pytest с шаблоном передайте список файлов:

```powershell
$tests = @(Get-ChildItem qa/backend/test_*.py | Select-Object -ExpandProperty FullName)
python -m pytest -c qa/backend/pytest.ini @tests
```

Frontend (unit-проверка cookie/memory auth и идемпотентности) и сборка:

```bash
cd frontend
npm ci
npm test
npm run build
```

E2E (Playwright; требует установленных `frontend` и `qa/e2e` зависимостей и браузера):

```bash
cd qa/e2e
npm ci
npx playwright test
```

Для E2E с `admin.config.js` backend запускается на временной SQLite после `python scripts/seed_dev.py`. Ошибки API содержат поле `detail`. Для 422 это список ошибок с полями `loc`, `type` и `msg`. При блокировке повторных попыток входа сервер возвращает 429 и заголовок `Retry-After` в секундах.

## Рекламные места (#14)

В `frontend/src/components/Layout.jsx` для всех страниц заданы три позиции. Верхняя (970 × 90) и нижняя (728 × 90) сужаются по ширине экрана. Боковая (300 × 250) при ширине окна меньше 1600 px переходит под контент. Для Premium и администраторов места скрыты.

Форматы заданы в `frontend/src/components/AdSlot.jsx`. Для подключения рекламы передайте адаптивный компонент внутрь соответствующего блока, например `<AdSlot position="top"><Campaign /></AdSlot>`. Без содержимого видна некликабельная заглушка.
