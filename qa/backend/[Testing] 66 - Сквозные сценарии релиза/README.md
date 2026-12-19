# #66 — Сквозные сценарии релиза

[Описание для PR](Описание_задачи.md) · [Результаты](Отчет_тестирования.md)

Из корня репозитория в окружении с зависимостями QA:

```powershell
python -m pytest --import-mode=importlib -o addopts='' -o norecursedirs= -q qa/backend -k 'test_registration_to_profile or test_filter_to_article or test_bookmark_and_history_survive_new_login or test_checkout_unlocks_premium_export or test_guest_reads_feed_but_cannot_open_private_sections'
```

Сценарии используют временную SQLite, синтетические аккаунты и имитатор оплаты.
