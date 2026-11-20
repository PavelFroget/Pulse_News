# Комплект QA: добавление и удаление новости в избранное

## Состав
- `test_bookmarks.py` — 5 существующих тестов проекта.
- `test_bookmark_actions.py` — 26 дополнительных сценариев.
- `conftest.py`, `pytest.ini`, `requirements-qa.txt` — настройки запуска и зависимости.
- `Описание_и_комментарий.md` — текст для карточки задачи.
- `Отчет_автотесты_API_избранное.md` — подробный отчёт по 31 сценарию.

## Merge и запуск
Перенести содержимое этой директории в `qa/backend/` целевого проекта. Из корня проекта:

```powershell
python -m pip install -r qa/backend/requirements-qa.txt
python -m pytest qa/backend/test_bookmarks.py qa/backend/test_bookmark_actions.py -v -o addopts=
```

Результат проверки: **31 passed, 1 warning in 8.64s**. Тесты используют временную SQLite и штатные сидированные данные.
