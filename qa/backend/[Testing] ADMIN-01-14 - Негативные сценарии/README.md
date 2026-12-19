# ADMIN-01–ADMIN-14 — негативные сценарии

[Отчёт и матрица проверок](Отчет_тестирования.md).

Из корня репозитория соберите фронтенд и запустите тесты в QA-окружении с Playwright и Chromium:

```powershell
npm --prefix frontend run build
python -m playwright install chromium
python -m pytest --import-mode=importlib -o addopts='' -o norecursedirs= -q qa/backend -k test_admin_wiki
```

Перед pytest задайте `QA_ADMIN_WIKI_ADMIN_PASSWORD`, `QA_ADMIN_WIKI_USER_PASSWORD` и `QA_ADMIN_WIKI_PREMIUM_PASSWORD` паролями соответствующих локальных демо-аккаунтов из QA-фикстур. Набор использует временную SQLite и запускает браузерный сервер на случайном локальном порту.
