# Отчёт об автоматизированном тестировании регистрации и авторизации

**Проект:** PulseNews  
**Задача:** [Testing] Тестирование API для регистрации и авторизации пользователей  
**Дата:** 07.11.2026  
**Результат:** 44 PASSED / 0 FAILED / 0 SKIPPED  
**Время выполнения тестового запуска:** 10,27 с

## 1. Объём и окружение

Проверена текущая реализация API авторизации. Запущены `test_auth.py` (8 существующих сценариев) и `test_auth_extended.py` (36 дополнительных сценариев). Каждая комбинация параметризованного теста учитывается отдельно.

| Параметр | Значение |
| --- | --- |
| ОС / Python / Pytest | Windows / Python 3.13.1 / Pytest 9.2.0 |
| Способ проверки | FastAPI TestClient, приложение внутри процесса |
| База данных | Отдельная временная SQLite |
| Подготовка | Штатный `seed_database` + явный `python scripts/seed_dev.py` |
| Аккаунты | Демо User / Premium / Admin и отдельные тестовые пользователи |
| Авторизация | Реальные запросы API входа и регистрации; JWT |
| Очистка | Пользователи фикстуры дополнительных проверок удаляются после сценария |

## 2. Покрытие эндпоинтов

| Метод и путь | Проверки |
| --- | --- |
| `POST /api/auth/register` | Регистрация, дубликаты, нормализация email, обязательные поля, пароль, согласие, данные в БД |
| `POST /api/auth/login` | Вход для ролей, неверные данные, неактивные аккаунты, базовые инъекционные строки |
| `GET /api/auth/me` | Доступ по токену, отсутствие токена, истечение, подпись, тип токена, отозванная сессия |
| `POST /api/auth/refresh` | Новый рабочий access-токен, неверный тип, невалидный токен, истекшая/отозванная сессия |
| `POST /api/auth/logout` | Выход из текущей и всех сессий, последующий отказ доступа и refresh |
| `GET /api/auth/sessions` | Личный список сессий без хеша refresh-токена |
| `DELETE /api/auth/sessions/{id}` | Отзыв своей сессии, запрет отзыва чужой |
| `POST /api/auth/change-password` | Смена пароля, отказ старому паролю, валидация, отзыв токенов |
| `POST /api/auth/password-reset/request` | Получение reset-токена в демо-режиме |
| `POST /api/auth/password-reset/confirm` | Сброс пароля, одноразовость reset-токена, отзыв сессии |

## 3. Существующие автотесты — `test_auth.py`

| № | Автотест | Проверяемый результат | Статус |
| --- | --- | --- | --- |
| 1 | `test_register_user_success` | 201, access/refresh, email и роль user. | PASSED |
| 2 | `test_register_duplicate_email` | Повторная регистрация — 400 с понятным сообщением. | PASSED |
| 3 | `test_register_requires_consent` | Отказ от согласия — 400. | PASSED |
| 4 | `test_login_and_me` | Успешный вход — 200; токен дает доступ к профилю с нужным email. | PASSED |
| 5 | `test_login_wrong_password` | Неверный пароль — 401. | PASSED |
| 6 | `test_me_requires_token` | Профиль без токена — 401. | PASSED |
| 7 | `test_change_password_and_login_with_new_password` | Смена — 200; старый пароль больше не подходит, новый позволяет войти. | PASSED |
| 8 | `test_password_reset_demo_flow` | Демо-сброс — 200; вход с новым паролем успешен. | PASSED |

## 4. Дополнительные автотесты — `test_auth_extended.py`

В колонке параметров указана конкретная комбинация для параметризованного теста.

| № | Автотест / параметры | Проверяемый результат | Статус |
| --- | --- | --- | --- |
| 9 | `test_registration_storage_and_response` | Тип bearer; password/password_hash отсутствуют в проверенных ответах; в БД — PBKDF2-SHA256 с 260000 итерациями; правильный пароль проходит проверку хеша, неверный — нет. Созданы предпочтения, согласие и сессия; refresh хранится как SHA256-хеш. | PASSED |
| 10 | `test_duplicate_normalized_email_does_not_create_user` | Email с пробелами и верхним регистром распознается как дубликат: 400, в БД одна запись. | PASSED |
| 11 | `test_registration_validation` / empty_email | Пустой email — 422, пользователь не создается. | PASSED |
| 12 | `test_registration_validation` / invalid_email | Некорректный email — 422, пользователь не создается. | PASSED |
| 13 | `test_registration_validation` / empty_password | Пустой пароль — 422, пользователь не создается. | PASSED |
| 14 | `test_registration_validation` / short_password | Пароль из 4 символов — 422, пользователь не создается. | PASSED |
| 15 | `test_registration_validation` / weak_password | Пароль только из строчных букв — 422, пользователь не создается. | PASSED |
| 16 | `test_registration_validation` / long_password | Пароль из 132 символов — 422, пользователь не создается. | PASSED |
| 17 | `test_registration_missing_field[email]` | Нет поля email — 422. | PASSED |
| 18 | `test_registration_missing_field[password]` | Нет поля password — 422. | PASSED |
| 19 | `test_no_consent_creates_no_user` | Нет согласия — 400, записи пользователя в БД нет. | PASSED |
| 20 | `test_login_roles[user]` | Вход User и получение профиля с ролью user — успешны. | PASSED |
| 21 | `test_login_roles[premium]` | Вход Premium и получение профиля с ролью premium — успешны. | PASSED |
| 22 | `test_login_roles[admin]` | Вход Admin и получение профиля с ролью admin — успешны. | PASSED |
| 23 | `test_login_errors_do_not_disclose_account` | Неверный пароль и несуществующий email дают одинаковый JSON, 401 и WWW-Authenticate: Bearer. | PASSED |
| 24 | `test_inactive_account_cannot_login[banned]` | Заблокированный пользователь с правильным паролем получает 403. | PASSED |
| 25 | `test_inactive_account_cannot_login[inactive]` | Неактивный пользователь с правильным паролем получает 403. | PASSED |
| 26 | `test_me_rejects_invalid_tokens[missing]` | Без токена — 401 с WWW-Authenticate. | PASSED |
| 27 | `test_me_rejects_invalid_tokens[malformed]` | Строка вместо JWT — 401. | PASSED |
| 28 | `test_me_rejects_invalid_tokens[expired]` | JWT с истекшим exp — 401. | PASSED |
| 29 | `test_me_rejects_invalid_tokens[refresh]` | Refresh вместо access при запросе профиля — 401. | PASSED |
| 30 | `test_me_rejects_invalid_tokens[bad_signature]` | JWT с измененной подписью — 401. | PASSED |
| 31 | `test_refresh_returns_working_new_access` | Refresh — 200; выдан другой access, дающий доступ к тому же профилю. | PASSED |
| 32 | `test_refresh_rejects_invalid_session[invalid]` | Невалидная строка refresh — 401. | PASSED |
| 33 | `test_refresh_rejects_invalid_session[access]` | Access вместо refresh — 401. | PASSED |
| 34 | `test_refresh_rejects_invalid_session[expired_session]` | Истекшая запись сессии — 401 при refresh. | PASSED |
| 35 | `test_logout_revokes_expected_sessions[False]` | Выход отзывает одну сессию: ее access и refresh отвергаются; вторая сессия работает. | PASSED |
| 36 | `test_logout_revokes_expected_sessions[True]` | Выход со всех устройств отзывает две сессии; оба access и refresh первой сессии отвергаются. | PASSED |
| 37 | `test_sessions_are_personal_and_revocable` | В списке только своя сессия, нет refresh-хеша; чужую отозвать нельзя (404), чужой доступ сохранен; своя отзывается (200) и больше не дает доступа. | PASSED |
| 38 | `test_password_change_revokes_tokens` | После смены пароля старые access и refresh отвергаются (401). | PASSED |
| 39 | `test_password_change_rejects_invalid_input` / неверный текущий | 400; текущая сессия остается действующей. | PASSED |
| 40 | `test_password_change_rejects_invalid_input` / новый равен текущему | 400; текущая сессия остается действующей. | PASSED |
| 41 | `test_password_change_rejects_invalid_input` / слабый новый | 422; текущая сессия остается действующей. | PASSED |
| 42 | `test_reset_token_is_single_use_and_revokes_session` | Сброс успешен; повторное применение токена — 400; старые access/refresh — 401; новый пароль позволяет войти. | PASSED |
| 43 | `test_login_injection_payload_does_not_authenticate` / SQL-строка | `' OR 1=1 --` в пароле не обходит вход (401), в email регистрации отвергается (422); штатный вход затем работает. | PASSED |
| 44 | `test_login_injection_payload_does_not_authenticate` / script-строка | `<script>alert(1)</script>` в пароле не обходит вход (401), в email регистрации отвергается (422); штатный вход затем работает. | PASSED |

## 5. Результаты и границы проверки

Все 44 сценария прошли. Ожидаемые ответы 400, 401, 403, 404 и 422 подтверждают обработку негативных сценариев и не означают падение тестов. В проверенных сценариях дефектов не выявлено.

Проверки инъекционных строк являются базовыми проверками отказа в аутентификации и валидации. Они не подтверждают полную защиту от SQL-инъекций или XSS во всех полях и интерфейсах. Выполнение JavaScript в браузере не проверялось.

HTTPS, отсутствие открытых токенов в логах и rate limiting этим запуском не проверялись. В просмотренных `backend/main.py` и `backend/api/auth.py` ограничитель частоты запросов не обнаружен; наличие ограничения на уровне инфраструктуры не исследовалось. Подтверждение этих свойств требует проверки развернутого окружения.

Баг-репорты в трекере не создавались: в выполненных сценариях нет упавших проверок, доступ к трекеру не предоставлен. Согласование отчёта выполняется владельцем задачи.

При запуске получено одно предупреждение Starlette об использовании httpx в TestClient. На результат оно не повлияло.

## 6. Воспроизведение и итог запуска

Перенести файлы из `qa/backend/` комплекта в `qa/backend/` проекта. Из корня проекта:

```powershell
python -m pip install -r qa/backend/requirements-qa.txt
python -m pytest qa/backend/test_auth.py qa/backend/test_auth_extended.py -v -o addopts=
```

До merge использован корень исходного проекта в `PYTHONPATH` и относительные имена тестовых файлов из папки комплекта, поскольку внешний путь содержит `[Testing]`.

```text
collected 44 items
44 passed, 1 warning in 10.27s
```

## 7. Заключение

Регистрация, вход, обновление токена, выход и управление сессиями работают в проверенных сценариях текущей реализации. Проверены хранение пароля в виде хеша, отказ некорректным токенам, смена и восстановление пароля. Комплект автотестов и результаты подготовлены для передачи и merge.
