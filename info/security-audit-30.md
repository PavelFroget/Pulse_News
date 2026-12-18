# Аудит безопасности PulseNews

Проверка по задаче `[BE] Проверка безопасности проекта` (#30) на ветке `feature/30-Safety-check-project` от `master`.
Охват: `backend/`, `frontend/`, `deploy/`, `.github/`, шаблоны конфигурации. Сканер: навык `rc-codeprobe-security`
(injection, auth/access control, XSS, mass assignment, CSRF, deserialization, утечки данных, misconfiguration).

Вне охвата: CVE зависимостей (нужен `npm audit`/`pip-audit`), облачная инфраструктура и IAM, CI-логи, бинарные файлы.

## Находки и статус

| ID | Важность | Место | Суть | Статус |
| --- | --- | --- | --- | --- |
| SEC-001 | Critical | `backend/api/parser.py` | В демо-режиме (по умолчанию) управляющие маршруты парсера были доступны без авторизации: можно было запускать парсинг, менять настройки и писать новости в ленту | Исправлено |
| SEC-002 | Critical | `backend/parsers/runner.py`, `backend/parsers/web_parser.py` | SSRF: `/api/parser/test` принимал любой URL, сервер запрашивал loopback/link-local адреса и шёл по редиректам | Исправлено |
| SEC-003 | Major | `backend/parsers/web_parser.py` | Проверка TLS-сертификата отключена (`verify=False`) для всех запросов парсера | Исправлено |
| SEC-004 | Major | `backend/app/config.py` | CORS по умолчанию `*` вместе с `allow_credentials=True` | Исправлено |
| SEC-005 | Major | `backend/app/config.py`, `backend/db/seed.py` | Демо-аккаунты с публичными паролями могли попасть в PostgreSQL-развёртывание, если `DEMO_MODE` оставлен по умолчанию | Исправлено |
| SEC-006 | Minor | `backend/main.py`, `frontend/nginx.conf` | Нет защитных заголовков (CSP, `nosniff`, frame options, Referrer-Policy, Permissions-Policy), nginx раскрывает версию | Исправлено |

## Что сделано

- **SEC-001.** `_verify_parser_access` больше не пропускает гостей в демо-режиме: все маршруты `/api/parser/*`
  требуют администратора (401 без токена, 403 для обычного пользователя).
- **SEC-002.** Новый модуль `backend/app/net_guard.py` проверяет схему (`http`/`https`), отсутствие учётных данных
  в URL и резолвит хост: loopback, private, link-local, multicast и reserved адреса отклоняются. `_fetch` проверяет
  каждый шаг редиректа (не более 6), `/api/parser/test` возвращает понятную ошибку вместо запроса.
- **SEC-003.** Парсер использует `verify=True`; проверка сертификатов снова включена.
- **SEC-004.** `CORS_ORIGINS` по умолчанию пуст (same-origin), `*` остаётся только явной настройкой для локальной
  разработки; шаблон `.env.example` обновлён.
- **SEC-005.** `Settings` завершает запуск с ошибкой `Disable DEMO_MODE for a PostgreSQL deployment`, если
  `DEMO_MODE=true` и `REQUIRE_POSTGRES=true`. Локальный SQLite-режим не затронут.
- **SEC-006.** FastAPI добавляет `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
  `Permissions-Policy` и CSP для HTML сайта (Swagger на `/api/docs` исключён); nginx добавляет те же заголовки,
  CSP для SPA и `server_tokens off`.

## Проверено — нарушений не найдено

- SQL-инъекции: только параметризованные запросы SQLAlchemy; сырых строк с пользовательским вводом нет.
- XSS: в React нет `dangerouslySetInnerHTML`/`innerHTML`/`eval`; шаблоны экранируются.
- Mass assignment: входные схемы Pydantic с `extra="forbid"`, `**request` в ORM не передаётся.
- CSRF: аутентификация Bearer-токенами без cookie-сессий, state-changing API не полагается на cookie.
- Секреты: `.env` не отслеживается, в репозитории только шаблон; `SECRET_KEY`, DSN и токены скрыты в `repr`.
- JWT: `exp`/`iat`/`jti` обязательны, срок access ≤ 15 минут, refresh ≤ 30 дней, refresh-токены хранятся хешем.
- Пароли: PBKDF2-HMAC-SHA256 (260k итераций, соль), политика ≥ 8 символов и 3 группы.
- Доступ: админские маршруты закрыты `require_admin`, ресурсы пользователя фильтруются по `current_user`.
- Платёжный webhook: HMAC-SHA256 с `compare_digest`, при пустом секрете — 503.
- Идемпотентность: ключ привязан к пользователю и маршруту, ответ зашифрован, чужой ответ не воспроизводится.

## Остаточные риски

- Демо-аккаунты с известными паролями остаются в локальном SQLite-режиме; на PostgreSQL демо-режим запрещён.
- `/api/docs` и `/api/redoc` публичны — это требование стенда, но в продакшене их стоит закрыть.
- Контейнеры собираются без `USER` (root внутри контейнера). Не меняли, чтобы не сломать существующие тома
  SQLite; рекомендуется вынести в отдельную задачу вместе с миграцией томов.
- Лимитер входов хранится в памяти процесса: при нескольких репликах лимит действует на каждую отдельно.
- `net_guard` резолвит DNS перед запросом, но не защищает от DNS rebinding на уровне соединения.
- Проверка CVE зависимостей и облачных настроек (IAM, публичный доступ) в этот аудит не входит.

## Воспроизведение проверок

```powershell
python -m pip install -r qa/backend/requirements-qa.txt -r qa/backend/requirements-lint.txt
python -m ruff check backend deploy/yandex-cloud qa/load
python -m pytest qa/backend
python -m unittest discover -s deploy/yandex-cloud
```

Тесты `qa/backend/test_security_hardening.py` фиксируют SEC-001…SEC-005.
