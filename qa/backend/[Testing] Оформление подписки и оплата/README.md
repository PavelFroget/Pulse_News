# Запуск комплекта

Все команды выполнять из корня репозитория, с Python-окружением, содержащим backend-зависимости.

```powershell
python -m pip install -r backend/requirements.txt
python -c "import os,pytest; os.chdir(r'qa/backend/[Testing] Проверить доступ к Premium-функциям'); raise SystemExit(pytest.main(['test_subscription.py','-v','-o','addopts=']))"
```

Переход через os.chdir нужен, чтобы pytest не трактовал квадратные скобки пути как параметризацию. conftest.py сам добавляет корень репозитория в sys.path.

Для E2E предварительно выполнить npm ci в frontend и qa/e2e, установить Chromium командой `npx playwright install chromium` из qa/e2e. Затем из корня:

```powershell
node "qa/e2e/node_modules/@playwright/test/cli.js" test --config "qa/backend/[Testing] Проверить доступ к Premium-функциям/subscription.config.js"
```

Python в PATH должен содержать backend-зависимости; порты 8000 и 5173 должны быть свободны. Конфигурация запускает и останавливает серверы автоматически. Импорты Playwright используют зависимости из qa/e2e/node_modules; локальный package.json задаёт ES modules, не требует отдельного npm install.

Комплект: 19 backend-кейсов, 2 E2E, постановка, 21 тест-кейс и отчёт. Для CI можно использовать те же команды после установки зависимостей и Chromium; отдельный workflow для этого комплекта не создавался.
