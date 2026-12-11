# PulseNews — Агрегатор новостей

[![PulseNews CI](https://github.com/PavelFroget/Pulse_News/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/PavelFroget/Pulse_News/actions/workflows/ci.yml)

Сервис автоматического сбора, классификации и персонализированной выдачи новостей из веб-источников и Telegram-каналов.

## Стек технологий

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy, SQLite, Pydantic v2, PyJWT
- **Frontend:** React 18, Vite, Tailwind CSS
- **ML / NLP:** Определение тегов, категории, региона, языка и даты публикации
- **Инфраструктура:** Docker, Docker Compose, Nginx

---

## Быстрый запуск

### Через Docker (рекомендуется)

```bat
start\start.bat
```
Либо напрямую:
```bash
docker compose up --build -d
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
uvicorn backend.main:app --reload --port 8000
```

**2. Фронтенд:**
```bash
cd frontend
npm install
npm run dev
```

---

## Демо-аккаунты

| Роль | Email | Пароль |
| :--- | :--- | :--- |
| Администратор | `admin@pulsenews.local` | `Admin123!` |
| Пользователь | `user@pulsenews.local` | `Demo123!` |
| Премиум | `premium@pulsenews.local` | `Demo123!` |

---

## Запуск тестов

```bash
pytest qa/backend
```

## Проверка авторизации и личных ресурсов

Из корня проекта запустите `python -m pytest qa/backend/test_auth.py qa/backend/test_auth_access.py`. Тесты используют временную SQLite и демо-аккаунты.

- Access действует до 15 минут, refresh — до 30 дней. При установке меньших положительных значений используются они. Более длинный срок в окружении нужно исправить перед запуском. Хранятся SHA-256-хеши refresh.
- `POST /api/auth/logout` завершает текущую сессию, `?all_devices=true` — все сессии владельца. Повторное предъявление действительного по подписи и сроку токена отозванной сессии записывает событие `auth.token.reuse_attempt`. При повторе заменённого refresh отзывается соответствующая сессия.
- Личные коллекции выбираются по текущему аккаунту. Явное обращение с чужим `user_id`, удаление чужого сохранённого фильтра и отзыв чужой сессии возвращают 403. Удаление закладки по `news_id` без указания владельца работает только с личной коллекцией; отсутствие своей записи возвращает 404.
- При `DEMO_MODE=false` нужен собственный секрет подписи не короче 32 байт. Сид создаёт демо-аккаунты только в деморежиме. При запуске вне деморежима ранее созданные активные демо-аккаунты с исходными паролями отключаются, их сессии отзываются. Для облачного развёртывания задайте GitHub secret `SECRET_KEY` и используйте отдельный администраторский аккаунт.

### Граничные запросы API

Автотесты используют временную SQLite. Из корня проекта запустите:

```sh
python -m pytest qa/backend/test_api_boundaries.py qa/backend/test_auth_access.py
```

Для `GET /api/news` параметр `limit` принимает значения от 1 до 50. Для следующей страницы передайте значение `next_cursor` в `cursor` или `page`. Неизвестный параметр, неверная дата, некорректный идентификатор и слишком длинная поисковая строка возвращают 422. Пустая выборка возвращает 200 и `items: []`.

Ошибки API содержат поле `detail`. Для 422 это список ошибок с полями `loc`, `type` и `msg`. При блокировке повторных попыток входа сервер возвращает 429 и заголовок `Retry-After` в секундах.
