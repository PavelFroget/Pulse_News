# Тестовые аккаунты PulseNews

> ⚠️ **Только для локальной разработки, ручных проверок и автотестов.**
> Никогда не используйте эти учётные записи и пароли в production-окружении.
> Скрипт `scripts/seed_dev.py` отказывается работать при `ENV=production` (и `ENV=prod`) и завершается с кодом `2`.

## Учётные записи

| Роль | Email | Пароль по умолчанию | Назначение |
| :--- | :--- | :--- | :--- |
| `user` | `user@pulsenews.local` | `PnUser!7Kx9mQ2v` | Обычный пользователь: лента, закладки, история, профиль, смена пароля |
| `premium` | `premium@pulsenews.local` | `PnPremium!4Rt8wZ3n` | Premium-доступ: экспорт закладок CSV/JSON, повышенная квота ИИ-саммари |
| `admin` | `admin@pulsenews.local` | `PnAdmin!6Hs2yL9c` | Администратор: управление источниками, пользователями, справочниками, парсерами |

Пароли можно переопределить переменными окружения (они читаются в момент запуска seed-скрипта):

- `SEED_USER_PASSWORD`
- `SEED_PREMIUM_PASSWORD`
- `SEED_ADMIN_PASSWORD`

## Явное создание аккаунтов

Аккаунты **не создаются автоматически** при старте приложения: `SEED_ON_START=true` наполняет только каталоги, источники и новости (`seed_database`). Для создания трёх тестовых аккаунтов явно запустите идемпотентный скрипт:

```bash
# из корня репозитория, с активированным окружением backend
python scripts/seed_dev.py
```

Скрипт создаёт только отсутствующих пользователей и их стартовые данные (закладки, историю, сохранённый фильтр); для уже существующих трёх аккаунтов он восстанавливает пароль из переменной окружения/значения по умолчанию, роль и статус `active`. Повторный запуск безопасен и не создаёт дублей:

```text
Development/test accounts ready (...). Created: 0, already existed: 3.
```

### Docker Compose

```bash
docker compose exec backend python /app/scripts/seed_dev.py
```

Либо просто используйте `start\start.bat` — он поднимает контейнеры и затем вызывает этот скрипт.

### Production-защита

```bash
ENV=production python scripts/seed_dev.py
# Refusing to seed development accounts in production (ENV=production).
# exit code: 2
```

## Вход в интерфейсе

Откройте `/auth`, вручную введите email и пароль из таблицы выше и нажмите «Войти в аккаунт». Кнопок быстрого входа в интерфейсе больше нет.

## Как устроена сессия

- **Access token** хранится только в памяти фронтенда (модульная переменная), не в `localStorage`/`sessionStorage`.
- **Refresh token** передаётся только в `HttpOnly` cookie `refresh_token` с `SameSite=Lax` и `Path=/api/auth`; в production (`ENV=production` или `COOKIE_SECURE=true`) cookie получает флаг `Secure`. В теле ответа `/api/auth/login` и `/api/auth/refresh` refresh-токен не возвращается.
- **CSRF-защита** — double-submit: JS читает cookie `csrf_token` (`Path=/`) и отправляет заголовок `X-CSRF-Token` для `/api/auth/refresh` и `/api/auth/logout`.
- При перезагрузке страницы фронтенд вызывает `POST /api/auth/refresh` (cookie + CSRF) и затем `GET /api/auth/me`; refresh-токен при каждом обновлении ротируется.
- Выход (`POST /api/auth/logout`) отзывает текущую сессию (или все сессии при `?all_devices=true`) и очищает обе cookie.
- Все `/api/ml/*` требуют JWT и ограничены per-user лимитом (по умолчанию 60 запросов/мин, настраивается `ML_RATE_LIMIT_PER_MINUTE`/`ML_RATE_LIMIT_WINDOW_SECONDS`).
