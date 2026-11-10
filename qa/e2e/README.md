# E2E-тесты (Playwright)

Тесты проверяют сквозные сценарии на запущенном приложении:

- главная страница и лента;
- страница новости и блок ИИ-саммари;
- вход демо-пользователя, закладки;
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
Базовый URL можно переопределить: `set BASE_URL=http://localhost:5173`.