# Отчёт об автоматизированном тестировании API избранного

**Проект:** PulseNews  
**Задача:** [Testing] Протестировать API для добавления и удаления новости в избранное  
**Дата запуска:** 07.11.2026  
**Результат:** 31 PASSED / 0 FAILED / 0 SKIPPED  
**Продолжительность:** 8,64 с

## 1. Проверяемые маршруты

| Метод и путь | Назначение |
| --- | --- |
| `GET /api/bookmarks` | Список избранных новостей текущего пользователя |
| `POST /api/bookmarks` | Добавление новости в избранное |
| `DELETE /api/bookmarks/{news_id}` | Удаление новости из избранного |
| `GET /api/news/{id}` | Проверка флага `is_bookmarked` после добавления/удаления |
| `GET /api/bookmarks/export` | Существующая регрессионная проверка доступности экспорта |

## 2. Окружение

| Параметр | Значение |
| --- | --- |
| ОС / Python / Pytest | Windows / Python 3.13.1 / Pytest 9.2.0 |
| Метод | FastAPI TestClient |
| База данных | Отдельная временная SQLite |
| Данные | Штатный seed, активные новости |
| Роли | User / Premium / Admin |
| Файлы | `test_bookmarks.py` — 5, `test_bookmark_actions.py` — 26 сценариев |
| Очистка | Созданные тестовые пользователи удаляются после сценариев |

## 3. Существующие проверки — `test_bookmarks.py`

| № | Автотест | Проверяемый результат | Статус |
| --- | --- | --- | --- |
| 1 | `test_bookmark_requires_auth` | Список и добавление без токена возвращают 401. | PASSED |
| 2 | `test_bookmark_lifecycle` | Добавление новости, наличие в списке, повторное добавление без дубля, удаление и исчезновение из списка. | PASSED |
| 3 | `test_export_forbidden_for_user` | Экспорт CSV для User запрещен: 403. | PASSED |
| 4 | `test_export_csv_for_premium` | Экспорт CSV для Premium возвращает 200, CSV и attachment. | PASSED |
| 5 | `test_export_json_for_premium` | Экспорт JSON для Premium возвращает 200 и список. | PASSED |

## 4. Дополнительные проверки — `test_bookmark_actions.py`

| № | Автотест | Проверяемый результат | Статус |
| --- | --- | --- | --- |
| 6 | `test_add_remove_lifecycle_for_roles[user]` | Полный цикл добавления/удаления для User, запись БД и `is_bookmarked`. | PASSED |
| 7 | `test_add_remove_lifecycle_for_roles[premium]` | Полный цикл для Premium. | PASSED |
| 8 | `test_add_remove_lifecycle_for_roles[admin]` | Полный цикл для Admin. | PASSED |
| 9 | `test_repeated_add_does_not_duplicate` | Три добавления создают одну запись; повторные ответы имеют `created=false` и тот же ID. | PASSED |
| 10 | `test_delete_missing_and_repeat_delete` | Удаление отсутствующей закладки — 404; повторное удаление после удаления — 404. | PASSED |
| 11 | `test_can_add_again_after_removal` | После удаления новость можно добавить повторно. | PASSED |
| 12 | `test_bookmarks_are_personal[user]` | Чужой список пуст; чужое удаление не затрагивает владельца. | PASSED |
| 13 | `test_bookmarks_are_personal[premium]` | То же для Premium. | PASSED |
| 14 | `test_bookmarks_are_personal[admin]` | То же для Admin. | PASSED |
| 15 | `test_actions_require_valid_access[missing-add]` | Добавление без токена — 401, запись не создана. | PASSED |
| 16 | `test_actions_require_valid_access[missing-delete]` | Удаление без токена — 401, запись сохраняется. | PASSED |
| 17 | `test_actions_require_valid_access[malformed-add]` | Невалидный access при добавлении — 401. | PASSED |
| 18 | `test_actions_require_valid_access[malformed-delete]` | Невалидный access при удалении — 401. | PASSED |
| 19 | `test_actions_require_valid_access[expired-add]` | Истекший access при добавлении — 401. | PASSED |
| 20 | `test_actions_require_valid_access[expired-delete]` | Истекший access при удалении — 401. | PASSED |
| 21 | `test_actions_require_valid_access[refresh-add]` | Refresh вместо access при добавлении — 401. | PASSED |
| 22 | `test_actions_require_valid_access[refresh-delete]` | Refresh вместо access при удалении — 401. | PASSED |
| 23 | `test_actions_require_valid_access[revoked-add]` | Отозванный access при добавлении — 401. | PASSED |
| 24 | `test_actions_require_valid_access[revoked-delete]` | Отозванный access при удалении — 401. | PASSED |
| 25 | `test_add_rejects_invalid_payload[payload0]` | Пустой JSON — 422. | PASSED |
| 26 | `test_add_rejects_invalid_payload[payload1]` | `news_id=null` — 422. | PASSED |
| 27 | `test_add_rejects_invalid_payload[payload2]` | Строковый `news_id` — 422. | PASSED |
| 28 | `test_add_rejects_invalid_payload[payload3]` | Массив вместо `news_id` — 422. | PASSED |
| 29 | `test_add_nonexistent_news` | Добавление несуществующей новости — 404 и запись не создается. | PASSED |
| 30 | `test_delete_rejects_non_numeric_id` | Нечисловой ID в DELETE — 422. | PASSED |
| 31 | `test_removal_keeps_news_and_other_bookmarks` | Удаление одной закладки не удаляет саму новость и сохраняет остальные закладки. | PASSED |

## 5. Итог

Все **31 сценарий пройден**. Ожидаемые ответы 401, 404 и 422 являются успешными негативными проверками.

Подтверждено:
- добавление новости в избранное для User / Premium / Admin;
- получение списка избранного;
- удаление закладки;
- повторное добавление без создания дубля;
- персональная изоляция данных пользователей;
- корректное обновление `is_bookmarked`;
- работа сессий и отказ при невалидной авторизации;
- валидация тела запроса и ID новости;
- сохранность новости и других закладок после удаления.

В текущем API нет отдельного параметра `user_id` в контракте добавления/удаления. Тест проверяет, что передача такого поля не дает управлять чужой записью: фактический владелец определяется токеном.

Лимит 1000 закладок, нагрузка, rate limiting, логи и искусственная ошибка 500 этим запуском отдельно не проверялись. Багов по выполненным сценариям не выявлено.

Получено одно предупреждение Starlette об использовании httpx в TestClient; оно не повлияло на результат.

## 6. Воспроизведение

```powershell
python -m pip install -r qa/backend/requirements-qa.txt
python -m pytest qa/backend/test_bookmarks.py qa/backend/test_bookmark_actions.py -v -o addopts=
```

Итог запуска:

```text
collected 31 items
31 passed, 1 warning in 8.64s
```
