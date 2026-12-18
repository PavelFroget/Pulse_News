# E2E-тесты (Playwright)

Тесты проверяют сквозные сценарии на запущенном приложении:

- главная страница и лента;
- страница новости и блок ИИ-саммари;
- вход по тестовым аккаунтам из `TEST_ACCOUNTS.md`, закладки;
- восстановление сессии после перезагрузки, выход, отсутствие токенов в `localStorage`;
- профиль и сохранение интересов;
- админ-панель;
- редирект гостя на авторизацию.

## Запуск

```bat
cd qa\e2e
npm install
npm test
```

По умолчанию используется установленный Microsoft Edge (`channel: msedge`).
Другой браузер: `set PW_CHANNEL=chrome` или `set PW_CHANNEL=chromium` (потребуется `npx playwright install chromium`).

Приложение должно быть запущено: `start\start.bat` (или `npm run dev` + uvicorn).
Перед ручным запуском без Docker создайте тестовые аккаунты: `python scripts/seed_dev.py`.
Базовый URL можно переопределить: `set BASE_URL=http://localhost:5173`.