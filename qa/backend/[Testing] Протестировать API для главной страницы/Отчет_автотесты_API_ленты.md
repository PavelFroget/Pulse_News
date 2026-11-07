# Отчёт об автоматизированном тестировании API главной страницы

**Проект:** PulseNews  
**Задача:** [Testing] Протестировать API для главной страницы  
**Дата:** 07.11.2026  
**Результат общего запуска:** 55 PASSED / 1 FAILED / 0 SKIPPED  
**Всего:** 56 сценариев  
**Продолжительность общего запуска:** 8,24 с

## 1. Объём и окружение

Проверена текущая реализация `GET /api/news` и выполнена регрессия существующего модуля новостей.

| Параметр | Значение |
| --- | --- |
| ОС / Python / Pytest | Windows / 3.13.1 / 9.2.0 |
| Метод | FastAPI TestClient, запросы к приложению внутри процесса |
| БД | Отдельная временная SQLite |
| Данные | Штатный seed; дополнительные новости с уникальным поисковым маркером |
| Роли | Guest / User / Premium / Admin |
| Файлы | `test_news_feed.py` — 12; `test_feed_extended.py` — 44 сценария |
| Изоляция | Очистка дополнительных записей и восстановление пользовательских настроек |

Параметризованные комбинации учитываются как отдельные сценарии. Результат относится к указанным двум модулям.

## 2. Текущий контракт API

Фильтры: `category_id`, `tag_id`, `region_id`, `source_id`, `language_code`, `date_from`, `date_to`, `query`. Сортировка: `recent`, `popular`, `recommendations`.

Пагинация постраничная: `page`, `limit` (1–50). Ответ содержит `items`, `total`, `page`, `limit`, `total_pages`, `next_cursor`. Значение `next_cursor` — номер следующей страницы; оно передается следующим запросом как `page`.

Карточки возвращаются по схеме `NewsOut`. Выдача отбирает `content_status=active` и `canonical_news_id=null`. Несколько активных канонических новостей одного `cluster_id` могут присутствовать одновременно: тест не требует удаления всех новостей одного кластера.

## 3. Существующие проверки — `test_news_feed.py`

| № | Автотест | Проверяемый результат | Статус |
| --- | --- | --- | --- |
| 1 | `test_feed_first_page` | 200, 10 элементов, total ≥ 100, данные пагинации и заполненные поля первой карточки. | PASSED |
| 2 | `test_feed_limit_is_capped` | limit=51 — 422. | PASSED |
| 3 | `test_feed_filter_by_category` | Непустая выдача выбранной категории, 200. | PASSED |
| 4 | `test_feed_search` | 200; возвращенные заголовки/краткие тексты содержат поисковый фрагмент. | PASSED |
| 5 | `test_feed_sort_popular` | Первые пять счетчиков просмотров идут по невозрастанию на сидированных данных. | PASSED |
| 6 | `test_news_detail_increments_views` | Повторное получение новости увеличивает счетчик на 1. | PASSED |
| 7 | `test_news_detail_404` | Несуществующая новость — 404. | PASSED |
| 8 | `test_similar_news` | Похожие материалы — 200 и массив. | PASSED |
| 9 | `test_share_links` | 200, URL новости, ссылки Telegram/VK. | PASSED |
| 10 | `test_ai_summary_requires_auth` | ИИ-сводка без авторизации — 401. | PASSED |
| 11 | `test_ai_summary_for_user` | 200, сводка, ключевые пункты и оставшаяся квота. | PASSED |
| 12 | `test_ml_analyze` | 200, русский язык, ожидаемая категория и список тегов. | PASSED |

## 4. Дополнительные проверки — `test_feed_extended.py`

| № | Автотест / параметры | Проверяемый результат | Статус |
| --- | --- | --- | --- |
| 13 | `test_feed_contract_for_roles[guest]` | 200, 12 карточек, total ≥ 100, пагинация, поля карточки, active и отсутствие ссылки на канонический дубль. | PASSED |
| 14 | `test_feed_contract_for_roles[user]` | Та же проверка для User. | PASSED |
| 15 | `test_feed_contract_for_roles[premium]` | Та же проверка для Premium. | PASSED |
| 16 | `test_feed_contract_for_roles[admin]` | Та же проверка для Admin. | PASSED |
| 17 | `test_single_filter[category_id]` | Непустой результат; все карточки выбранной категории. | PASSED |
| 18 | `test_single_filter[tag_id]` | Непустой результат; все карточки содержат выбранный тег. | PASSED |
| 19 | `test_single_filter[region_id]` | Непустой результат; все карточки выбранного региона. | PASSED |
| 20 | `test_single_filter[source_id]` | Непустой результат; все карточки выбранного источника. | PASSED |
| 21 | `test_single_filter[language_code]` | Непустой результат; все карточки выбранного языка. | PASSED |
| 22 | `test_combined_filters` | Категория, тег, регион, источник и язык одновременно; непустая выдача удовлетворяет всем условиям. | PASSED |
| 23 | `test_date_range_inclusive` | Точный набор из четырех новостей за интервал, обе границы включены. | PASSED |
| 24 | `test_search_in_each_text_field[title]` | Уникальный фрагмент в заголовке найден без учета регистра и внешних пробелов. | PASSED |
| 25 | `test_search_in_each_text_field[content]` | Аналогичный поиск по полному тексту. | PASSED |
| 26 | `test_search_in_each_text_field[snippet]` | Аналогичный поиск по краткому тексту. | PASSED |
| 27 | `test_empty_results` | Нет совпадений: items=[], total=0, total_pages=1, next_cursor=null. | PASSED |
| 28 | `test_invalid_parameters_return_422[params0]` | page=0 — 422 и detail. | PASSED |
| 29 | `test_invalid_parameters_return_422[params1]` | page=-1 — 422 и detail. | PASSED |
| 30 | `test_invalid_parameters_return_422[params2]` | page=bad — 422 и detail. | PASSED |
| 31 | `test_invalid_parameters_return_422[params3]` | limit=0 — 422 и detail. | PASSED |
| 32 | `test_invalid_parameters_return_422[params4]` | limit=51 — 422 и detail. | PASSED |
| 33 | `test_invalid_parameters_return_422[params5]` | limit=bad — 422 и detail. | PASSED |
| 34 | `test_invalid_parameters_return_422[params6]` | sort_by=unknown — 422 и detail. | PASSED |
| 35 | `test_invalid_parameters_return_422[params7]` | date_from=bad — 422 и detail. | PASSED |
| 36 | `test_invalid_parameters_return_422[params8]` | date_to=bad — 422 и detail. | PASSED |
| 37 | `test_invalid_parameters_return_422[params9]` | tag_id=bad — 422 и detail. | PASSED |
| 38 | `test_invalid_parameters_return_422[params10]` | source_id=bad — 422 и detail. | PASSED |
| 39 | `test_invalid_parameters_return_422[params11]` | category_id=bad — 422 и detail. | PASSED |
| 40 | `test_invalid_parameters_return_422[params12]` | region_id=bad — 422 и detail. | PASSED |
| 41 | `test_maximum_page_size` | limit=50 возвращает ровно 50 элементов на сидированных данных. | PASSED |
| 42 | `test_pagination_has_no_duplicates_or_omissions` | Четыре страницы из 10 контролируемых новостей, limit=3, корректный next_cursor, точный набор ID без пропусков и повторов. | PASSED |
| 43 | `test_page_beyond_end` | Страница за пределами выдачи: пустой items, total сохранен, next_cursor=null. | PASSED |
| 44 | `test_statuses_and_canonical_duplicates_excluded` | blocked/deleted/draft/restricted и канонический дубль исключены; возвращены все 10 ожидаемых active-записей. | PASSED |
| 45 | `test_diversification_when_alternative_sources_exist` | При пяти новостях каждого из двух источников требуется не более двух подряд; получена серия из трех в конце страницы. | **FAILED — FEED-001** |
| 46 | `test_sort_order_on_controlled_data[recent]` | На контролируемых данных даты идут по невозрастанию. | PASSED |
| 47 | `test_sort_order_on_controlled_data[popular]` | На контролируемых данных просмотры идут по невозрастанию. | PASSED |
| 48 | `test_muted_sources_for_roles[user]` | Скрытый источник исключен для User; гостю остается виден полный набор. | PASSED |
| 49 | `test_muted_sources_for_roles[premium]` | То же для Premium. | PASSED |
| 50 | `test_muted_sources_for_roles[admin]` | То же для Admin. | PASSED |
| 51 | `test_recommendations_use_favorite_tags[user]` | Рекомендации User возвращают точный набор с любимым тегом. | PASSED |
| 52 | `test_recommendations_use_favorite_tags[premium]` | То же для Premium. | PASSED |
| 53 | `test_recommendations_use_favorite_tags[admin]` | То же для Admin. | PASSED |
| 54 | `test_guest_recommendations_fall_back_to_recent` | Гостевые рекомендации совпадают с recent на контролируемом наборе. | PASSED |
| 55 | `test_no_favorite_tags_falls_back_to_recent` | Без любимых тегов рекомендации User совпадают с recent. | PASSED |
| 56 | `test_bookmark_flag_is_personal` | Своя закладка отмечена только владельцу; Guest и Premium не получают чужой признак. | PASSED |

## 5. Найденный дефект

**FEED-001:** `_diversify` может завершать страницу тремя новостями одного источника подряд, хотя исходный набор позволяет избежать этого. Для пяти записей A и пяти B алгоритм формирует `A,A,B,A,A,B,A,B,B,B`.

Отдельный повтор теста после добавления диагностического вывода последовательности подтвердил дефект: **1 failed за 1,40 с**. Тест не помечен xfail и не пропущен. Полные шаги — в `Баг_репорт_FEED_001.md`. Предлагаемый приоритет P2; окончательный приоритет назначается командой. Исходный backend не изменялся.

## 6. Границы результатов

- Проверена постраничная навигация по текущему контракту, а не отдельный входной параметр cursor.
- Проверки сортировки подтверждают порядок на указанных данных. Общее сохранение глобальной сортировки после перестановки источников не доказано.
- Проверка 100+ сидированных новостей подтверждает объем доступной ленты; не проверены все возможные комбинации фильтров и данных.
- ETag/304/cache_key в просмотренном обработчике не реализованы; нагрузка, p95, лимит запросов, логи ПДн, искусственная ошибка 500 и истекшая авторизация в ленте этим запуском не проверялись.
- Время 8,24 с относится ко всему тестовому запуску, а не к SLA отдельного запроса или p95.
- Проверки выполнялись через API. Ручная проверка браузером не проводилась.

Получено одно предупреждение Starlette об httpx в TestClient; оно не является причиной падения FEED-001.

## 7. Воспроизведение

После merge из корня проекта:

```powershell
python -m pip install -r qa/backend/requirements-qa.txt
python -m pytest qa/backend/test_news_feed.py qa/backend/test_feed_extended.py -v -o addopts=
```

До merge использован `PYTHONPATH`, указывающий на исходный проект, и относительные имена файлов из директории комплекта.

```text
collected 56 items
1 failed, 55 passed, 1 warning in 8.24s
```

## 8. Итог

Тестирование выполнено, результаты задокументированы. Основные сценарии получения ленты, фильтрации, пагинации и персонализации прошли. Есть один открытый дефект чередования источников; подтверждать полностью зеленый набор тестов до его исправления нельзя.
