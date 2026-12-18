# PulseNews — Агрегатор новостей

Сервис автоматического сбора, классификации и персонализированной выдачи новостей из веб-источников и Telegram-каналов.

## Стек технологий

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy, SQLite, Pydantic v2, PyJWT
- **Frontend:** React 18, Vite, Tailwind CSS
- **ML / NLP:** Определение тегов, категории, региона, языка и даты публикации
- **Инфраструктура:** Docker, Docker Compose, Nginx

---

## Быстрый запуск

### Через Docker (рекомендуется)

Docker Compose требует явно заданный `SECRET_KEY` (минимум 32 символа). Для локального запуска можно сгенерировать его, например:

```bat
set SECRET_KEY=<случайная строка минимум 32 символа>
start\start.bat
```

`start\start.bat` сам сгенерирует временный `SECRET_KEY`, если он не задан, соберёт контейнеры и создаст тестовые аккаунты. Либо напрямую:

```bash
# Linux/macOS: export SECRET_KEY="$(openssl rand -hex 32)"
export SECRET_KEY="<случайная строка минимум 32 символа>"
docker compose up --build -d
docker compose exec backend python /app/scripts/seed_dev.py
```

| Сервис | Адрес |
| :--- | :--- |
| Приложение (Frontend) | http://localhost:5173 |
| Документация API (Swagger) | http://localhost:8000/api/docs |
| Проверка статуса (Health) | http://localhost:8000/api/health |

Остановка контейнеров:
```bat
start\stop.bat
```

### Локальный запуск (без Docker)

**1. Бэкенд:**
```bash
pip install -r backend/requirements.txt
python scripts/seed_dev.py
uvicorn backend.main:app --reload --port 8000
```

**2. Фронтенд:**
```bash
cd frontend
npm ci
npm run dev
```

---

## Тестовые аккаунты

Тестовые аккаунты создаются только явным идемпотентным скриптом `scripts/seed_dev.py` (локально или `docker compose exec backend python /app/scripts/seed_dev.py`). `SEED_ON_START=true` наполняет только каталоги, источники и новости; пользователи автоматически не создаются. Повторный запуск скрипта не создаёт дублей и приводит три тестовых аккаунта к паролю из `SEED_*_PASSWORD` (или значению по умолчанию), нужной роли и статусу `active`. В production (`ENV=production`) скрипт отказывается работать.

| Роль | Email | Пароль по умолчанию |
| :--- | :--- | :--- |
| Администратор | `admin@pulsenews.local` | `PnAdmin!6Hs2yL9c` |
| Пользователь | `user@pulsenews.local` | `PnUser!7Kx9mQ2v` |
| Премиум | `premium@pulsenews.local` | `PnPremium!4Rt8wZ3n` |

Подробнее: [TEST_ACCOUNTS.md](TEST_ACCOUNTS.md) (назначение ролей, переопределение паролей через `SEED_*_PASSWORD`, production-предупреждение).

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

---

## Запуск тестов

Backend (топичные тесты и регрессии):

```bash
python -m pytest qa/backend/test_*.py -v -o addopts=
```

Frontend (unit-проверка cookie/memory auth) и сборка:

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

Для E2E с `admin.config.js` backend запускается на временной SQLite после `python scripts/seed_dev.py`.
