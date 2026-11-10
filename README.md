# PulseNews — агрегатор новостей (MVP)

Сервис для автоматического сбора, классификации и персонализированной выдачи новостного контента из веб-источников и Telegram-каналов.

Проект реализован как полноценный MVP: backend на FastAPI, frontend на React + Vite + Tailwind CSS, база SQLite, запуск всего стека в Docker одной командой.

## Быстрый старт

```bat
start\start.bat
```

Скрипт проверит Docker, соберёт контейнеры, дождётся готовности и откроет браузер.

| Сервис | Адрес |
| :--- | :--- |
| Приложение | http://localhost:5173 |
| Swagger / API docs | http://localhost:8000/api/docs |
| Health-check | http://localhost:8000/api/health |

Остановка:

```bat
start\stop.bat
```

Полная очистка вместе с базой данных:

```bat
start\stop.bat clean
```

## Демо-аккаунты

| Роль | Email | Пароль |
| :--- | :--- | :--- |
| Пользователь | `user@pulsenews.local` | `Demo123!` |
| Premium | `premium@pulsenews.local` | `Demo123!` |
| Администратор | `admin@pulsenews.local` | `Admin123!` |

## Что реализовано

- **Лента новостей**: вкладки «Все», «Рекомендации», «Популярное», «Свежее», фильтры по категориям, тегам, регионам, языкам и источникам, поиск, пагинация, дедупликация кластеров.
- **Страница новости**: полный текст, метаданные, просмотры, похожие материалы, сюжет, ИИ-саммари, шаринг, закладки, переход к первоисточнику.
- **Авторизация**: регистрация, вход, JWT access/refresh, отзыв сессий, смена и восстановление пароля, согласия.
- **Личный кабинет**: интересы (теги, категории), скрытые источники, история, активные сессии, смена пароля.
- **Закладки**: добавление/удаление, список, экспорт CSV/JSON для Premium/Admin.
- **Админ-панель**: статистика, CRUD источников, запуск парсеров, управление пользователями и ролями.
- **ML-сервис**: определение языка, региона, категории, тегов, кликбейта, 18+, извлечение саммари.
- **Парсеры**: RSS/HTML (httpx + BeautifulSoup4), публичные Telegram-каналы, планировщик APScheduler.
- **Тесты**: 36 backend-тестов (pytest) и 6 E2E-сценариев (Playwright).

## Структура проекта

```text
News_project/
├── backend/          # FastAPI, SQLAlchemy, ML-сервис, парсеры
├── frontend/         # React 18 + Vite + Tailwind CSS
├── qa/               # pytest, Playwright, тест-спецификации
├── start/            # start.bat / stop.bat для Docker
├── info/             # аналитика, архитектура, API, отчёты
├── docker-compose.yml
└── README.md
```

Подробнее: [сводка проекта](info/Сводка_проекта.md), [структура проекта](info/Структура_проекта.md), [руководство по запуску](info/Руководство_по_запуску.md), [описание MVP](info/MVP_реализация.md).

## Технологический стек

- **Backend**: Python 3.12, FastAPI, SQLAlchemy 2, SQLite, Pydantic 2, PyJWT, APScheduler.
- **Парсинг**: httpx, BeautifulSoup4, XML/RSS, публичный Telegram web-preview.
- **Frontend**: React 18, React Router 6, Vite 5, Tailwind CSS 3.
- **Инфраструктура**: Docker, Docker Compose, nginx (reverse proxy на `/api`).
- **Тестирование**: pytest + FastAPI TestClient, Playwright (Edge/Chrome).

## Скриншоты

| Главная | Новость | Админка |
| :---: | :---: | :---: |
| ![Главная](info/screenshots/home.png) | ![Новость](info/screenshots/news-detail.png) | ![Админка](info/screenshots/admin.png) |

## Дизайн для Figma

- [SVG-набор для Figma](design/figma/README.md) — 14 фреймов: desktop, mobile, design system, states, share modal и карта прототипа.
- [Скачать SVG-архив](design/figma/PulseNews_Figma_SVG.zip) — все 14 фреймов одним файлом для импорта.
- [Превью всех фреймов](design/figma/preview.html) — HTML-витрина набора перед импортом в Figma.
- [Карта переходов](design/figma/prototype_flow.md) — 10 сценариев для Figma Prototype.
- [Реестр дизайн-задач](info/Задачи_дизайн_Figma.md) — 19 задач с критериями приёмки.
- [Redlines и handoff](design/figma/handoff.md) — размеры, отступы и состояния для разработки.

## Локальная разработка

```bat
python -m pip install -r backend\requirements.txt
python -m uvicorn backend.main:app --reload --port 8000
```

```bat
cd frontend
npm install
npm run dev
```

Vite проксирует `/api` на `http://localhost:8000`.

## Тесты

```bat
python -m pytest qa\backend -q
cd qa\e2e && npm install && npm test
```

Подробные результаты: [отчёт о тестировании](info/Отчет_тестирования.md).

## Ограничения MVP

- SQLite вместо промышленной СУБД; для production рекомендуется PostgreSQL.
- ML-модуль использует эвристики, а не обученные трансформеры.
- Telegram-парсер работает с публичными каналами через web-preview; приватные каналы требуют Bot API/Telethon и согласия владельца.
- Платёжный шлюз для Premium не подключён: тарифы переключаются администратором.
- Push-уведомления — пост-MVP.

План развития: [План дальнейшего развития](info/План_дальнейшего_развития.md).

Визуальный отчёт о готовности: [MVP_отчет.html](info/MVP_отчет.html).