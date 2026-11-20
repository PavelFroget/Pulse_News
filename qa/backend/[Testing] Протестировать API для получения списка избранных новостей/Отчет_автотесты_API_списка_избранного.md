# Отчёт об автоматизированном тестировании API списка избранного

**Проект:** PulseNews  
**Задача:** [Testing] Протестировать API для получения списка избранных новостей  
**Дата отчёта:** 09.11.2026  
**Результат:** 16 PASSED / 0 FAILED / 0 SKIPPED  
**Продолжительность:** 6,70 с

## 1. Объект проверки

Проверен `GET /api/bookmarks` (`backend/api/bookmarks.py::list_bookmarks`). API требует авторизацию и возвращает массив `BookmarkOut` с полями:

- `id` закладки;
- `news_id` новости;
- `news` с объектом `NewsOut`;
- `created_at` временем добавления.

## 2. Окружение

| Параметр | Значение |
| --- | --- |
| ОС / Python / Pytest | Windows / Python 3.13.1 / Pytest 9.2.0 |
| Метод | FastAPI TestClient |
| База данных | Отдельная временная SQLite |
| Данные | Штатный seed, активные канонические новости |
| Роли | User / Premium / Admin |
| Изоляция | Тестовые пользователи создаются отдельно и удаляются после сценария |

## 3. Результаты

| № | Автотест | Проверяемый результат | Статус |
| --- | --- | --- | --- |
| 1 | `test_list_contract_for_roles[user]` | User получает 200 и две закладки; проверены ID, вложенная новость, заголовок, URL, источник, теги и даты. `news.is_bookmarked=true`. | PASSED |
| 2 | `test_list_contract_for_roles[premium]` | Та же проверка для Premium. | PASSED |
| 3 | `test_list_contract_for_roles[admin]` | Та же проверка для Admin. | PASSED |
| 4 | `test_empty_list_for_new_user` | Новый пользователь получает пустой массив. | PASSED |
| 5 | `test_list_requires_auth` | Запрос без токена возвращает 401 с detail. | PASSED |
| 6 | `test_list_rejects_invalid_access[malformed]` | Невалидный JWT — 401. | PASSED |
| 7 | `test_list_rejects_invalid_access[expired]` | Истёкший access-токен — 401. | PASSED |
| 8 | `test_list_rejects_invalid_access[refresh]` | Refresh-токен вместо access — 401. | PASSED |
| 9 | `test_list_rejects_invalid_access[revoked]` | После logout прежний access-токен — 401. | PASSED |
| 10 | `test_list_is_private_between_users` | Пользователь видит только свои закладки; Premium не видит закладки другого пользователя. | PASSED |
| 11 | `test_list_order_is_newest_bookmark_first` | Список отсортирован по `created_at` от нового к старому. | PASSED |
| 12 | `test_list_contains_each_bookmark_once` | Каждая закладка и каждая новость присутствуют в списке один раз. | PASSED |
| 13 | `test_list_reflects_add_and_remove` | Список обновляется после добавления и удаления новостей. | PASSED |
| 14 | `test_list_response_has_no_private_user_fields` | В ответе нет user_id, password_hash, refresh_token_hash и password. | PASSED |
| 15 | `test_list_news_payload_matches_detail` | Вложенная новость соответствует ответу `GET /api/news/{id}` по основным полям и имеет `is_bookmarked=true`. | PASSED |
| 16 | `test_duplicate_post_does_not_create_duplicate_list_item` | Три повторных POST формируют одну запись в списке. | PASSED |

## 4. Итог запуска

Параметризованные проверки считаются отдельными сценариями: запущено **16 тестовых кейсов** — 3 роли, 4 варианта невалидного access и 9 одиночных проверок.

```text
collected 16 items
16 passed, 1 warning in 6.70s
```

## 5. Границы проверки

Проверен текущий API без отдельной серверной пагинации или фильтрации списка: обработчик возвращает все пользовательские закладки и сортирует их по времени создания. Лимит количества закладок, экспорт, нагрузка, rate limiting, логи и искусственная ошибка 500 в этот комплект не входят.

Ожидаемый 401 в негативных сценариях означает успешное прохождение проверки. Дефектов по выполненным сценариям не выявлено.

При запуске получено одно предупреждение Starlette об использовании httpx в TestClient; на результат тестов оно не повлияло.

## 6. Воспроизведение

```powershell
python -m pip install -r qa/backend/requirements-qa.txt
python -m pytest qa/backend/test_bookmark_list.py -v -o addopts=
```

## 7. Итог

API списка избранного в проверенном объёме корректно возвращает персональный список для User / Premium / Admin, вложенные данные новостей, порядок добавления и признак `is_bookmarked`, а также отклоняет запросы с отсутствующей или невалидной авторизацией.
