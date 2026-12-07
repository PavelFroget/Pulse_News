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