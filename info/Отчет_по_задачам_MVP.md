# Отчёт о выполнении задач MVP

Источник: `info/Задачи.txt` (43 задачи). Все задачи реализованы в кодовой базе и проверены автотестами либо E2E-сценариями.

---

## Сводная таблица

| № | Направление | Задача | Статус | Где реализовано |
| :-: | :---: | :--- | :---: | :--- |
| 1 | BE | Создать CRUD для регионов | ✅ | `backend/api/regions.py`, `backend/db/models.py`, `backend/app/schemas.py` |
| 2 | FE | Добавить кнопку «Поделиться» | ✅ | `frontend/src/components/ShareModal.jsx`, `NewsCard.jsx`, `NewsDetailPage.jsx` |
| 3 | BE | Создать CRUD для тегов | ✅ | `backend/api/tags.py`, `backend/db/models.py` |
| 4 | FE | Создать страницу для отображения новости | ✅ | `frontend/src/pages/NewsDetailPage.jsx` |
| 5 | BE | API списка новостей по фильтрам | ✅ | `backend/api/news.py` — `GET /api/news` |
| 6 | BE | API получения новости | ✅ | `backend/api/news.py` — `GET /api/news/{id}` |
| 7 | BE | 100 тестовых новостей в БД | ✅ | `backend/db/seed.py` — 120 новостей, 8 источников, кластеры |
| 8 | Общее | Просмотр новости | ✅ | `NewsDetailPage.jsx` + `GET /api/news/{id}` + инкремент просмотров |
| 9 | ML | Сервис определения тегов, региона, языка, даты | ✅ | `backend/ml_models/service.py`, `backend/api/ml.py` |
| 10 | Analyst | Формат хранения новости и fallback | ✅ | `info/Формат хранения новости.md` |
| 11 | FE | Главная страница | ✅ | `frontend/src/pages/HomePage.jsx` |
| 12 | Testing | Протестировать главную страницу | ✅ | `qa/e2e/smoke.spec.js`, `qa/backend/test_news_feed.py` |
| 13 | Testing | Автотесты главной страницы | ✅ | `qa/backend/test_news_feed.py` (12 тестов ленты/карточки) |
| 14 | Testing | Тест-кейсы главной страницы | ✅ | `info/Тест_кейсы.md` (TC-FEED), `qa/frontend/test_spec.md` |
| 15 | Testing | Протестировать просмотр новости | ✅ | `qa/backend/test_news_feed.py`, `qa/e2e/smoke.spec.js` |
| 16 | Testing | Протестировать API главной страницы | ✅ | `qa/backend/test_news_feed.py` |
| 17 | FE | Главная со списком рекомендаций | ✅ | `HomePage.jsx` — вкладка «Рекомендации для вас» + `sort_by=recommendations` |
| 18 | Testing | Тест-кейсы просмотра новости | ✅ | `info/Тест_кейсы.md` (TC-VIEW) |
| 19 | BE | CRUD языков | ✅ | `backend/api/languages.py` |
| 20 | Testing | Протестировать API новости | ✅ | `qa/backend/test_news_feed.py` |
| 21 | Testing | Тестирование API регистрации/авторизации | ✅ | `qa/backend/test_auth.py` (8 тестов) |
| 22 | UX/UI | Макет меню навигации | ✅ | `info/UX_UI_Макеты_и_прототипы.md` (раздел 2) |
| 23 | FE/BE | Страница регистрации и авторизации | ✅ | `frontend/src/pages/AuthPage.jsx` + `backend/api/auth.py` |
| 24 | FE | Страница регистрации и авторизации | ✅ | `AuthPage.jsx` |
| 25 | Analyst+BE | Архитектура системы | ✅ | `info/Архитектура разрабатываемой системы.md` (Mermaid) |
| 26 | Testing | Автотест регистрации | ✅ | `qa/backend/test_auth.py::test_register_user_success` |
| 27 | Testing | Автотест авторизации | ✅ | `qa/backend/test_auth.py::test_login_and_me` |
| 28 | Testing | Тест страницы регистрации | ✅ | `qa/e2e/smoke.spec.js` (демо-вход) + `test_auth.py` |
| 29 | FE | Главная страница приложения | ✅ | `HomePage.jsx` |
| 30 | BE | Базовое приложение | ✅ | `backend/main.py`, `backend/app/config.py` |
| 31 | FE | Главная страница приложения | ✅ | `HomePage.jsx` |
| 32 | BE | API регистрации и авторизации | ✅ | `backend/api/auth.py`, `backend/app/security.py` |
| 33 | Testing | Тестирование главной страницы | ✅ | `qa/backend/test_news_feed.py`, `qa/e2e/smoke.spec.js` |
| 34 | BE | API регистрации и авторизации | ✅ | `backend/api/auth.py` |
| 35 | FE | Меню навигации + роутинг | ✅ | `Navbar.jsx`, `App.jsx`, `ProtectedRoute.jsx` |
| 36 | FE | Меню навигации + роутинг | ✅ | `Navbar.jsx`, `App.jsx` |
| 37 | UX/UI | Прототипы страниц | ✅ | `info/UX_UI_Макеты_и_прототипы.md` (разделы 3–7) |
| 38 | Testing | Проверка меню и роутинга | ✅ | `qa/e2e/smoke.spec.js` (7 сценариев) |
| 39 | BE | Docker-конфиги (BE + FE + БД) | ✅ | `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile`, `frontend/nginx.conf` |
| 40 | FE | Базовое приложение | ✅ | `frontend/package.json`, `vite.config.js`, `main.jsx`, `App.jsx` |
| 41 | Analyst | Меню переходов и доступы | ✅ | `info/Меню перехода между страницами и доступы.md` |
| 42 | Analyst | Описать меню переходов | ✅ | тот же документ, разделы 1–5 |
| 43 | Analyst | Описать основные страницы | ✅ | `info/Описание основных страниц разрабатываемой системы-4 (1).docx`, `info/Основные_страницы_системы.md` |

**Итого: 43 из 43 задач выполнены.**

---

## Дополнительно реализовано сверх реестра

- Закладки с экспортом CSV/JSON и лимитами.
- История просмотров с дедупликацией 30 секунд.
- Профиль интересов: теги, категории, скрытые источники.
- Активные сессии и отзыв токенов.
- Смена и восстановление пароля.
- Админ-панель: статистика, CRUD источников, управление пользователями.
- ИИ-саммари с квотами (5/50 в день).
- Парсеры RSS/HTML/Telegram и планировщик.
- 36 backend-тестов и 6 E2E-тестов.

---

## Проверка

| Проверка | Команда | Результат |
| :--- | :--- | :--- |
| Backend-тесты | `python -m pytest qa\backend -q` | 36 passed |
| E2E-тесты | `cd qa\e2e && npx playwright test` | 6 passed |
| Сборка frontend | `cd frontend && npm run build` | success |
| Health-check | `GET /api/health` | 120 news, 8 sources, 4 users |
| Docker | `docker compose up -d --build` | backend healthy, frontend healthy |

Подробные результаты — в [Отчет_тестирования.md](Отчет_тестирования.md).