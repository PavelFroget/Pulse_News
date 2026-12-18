# Комплект QA для [задачи #87](https://github.com/PavelFroget/Pulse_News/issues/87)

Проверка команд запуска из README и примера настроек `backend/.env.example` в чистом окружении.

## Состав

- [Описание задачи](Описание_задачи.md)
- [Отчёт тестирования](Отчет_тестирования.md) — воспроизведение шагов README в чистой копии репозитория, проверка `.env.example`, значения переменных и отсутствие секретов.
- `qa/backend/test_config_contract.py` — автоматическая проверка соответствия `backend/.env.example` настройкам `Settings`, пустых секретных значений и скрытия секретов в `repr`.

## Как воспроизвести проверку

1. Экспортировать чистую копию репозитория без `.env`, БД, `node_modules` и `.venv`:
   ```powershell
   git archive --format=tar -o clean.tar HEAD
   mkdir clean; tar -xf clean.tar -C clean; Remove-Item clean.tar
   ```
2. В каталоге `clean` выполнить шаги README «Запуск без Docker» и «Настройки `.env`»:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
   Copy-Item backend\.env.example .env
   .\.venv\Scripts\python.exe -c "from backend.main import initialize; initialize()"
   .\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
   ```
3. Во втором терминале:
   ```powershell
   cd frontend
   npm ci
   npm run build
   npm run dev -- --host 127.0.0.1 --strictPort
   ```
4. Проверить `GET http://127.0.0.1:8000/api/health`, `GET http://127.0.0.1:5173/`, `GET http://127.0.0.1:5173/api/health`, вход демо-пользователя и выдачу `/api/news`.
5. Дополнительно: `docker compose config` в чистой копии с `.env` (без запуска контейнеров).
