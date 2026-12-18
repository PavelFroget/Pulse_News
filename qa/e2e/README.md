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

## Запись прогона в день защиты

Сценарий `defense-run.mjs` проверяет вход всех демо-аккаунтов и главный сценарий и сохраняет видео `defense-run.webm`, скриншоты и `defense-run-result.json`:

```powershell
cd qa\e2e
npm ci
npx playwright install ffmpeg
node defense-run.mjs --out ..\..\info\defense-day
```

Для записи видео нужен FFmpeg Playwright (скачивается один раз, ~1,6 МБ); браузер берётся установленный (`msedge`, либо `PW_CHANNEL=chrome`). Код возврата 0 означает, что все шаги пройдены; при сбое сохраняются видео, скриншот `failure-*.png` и JSON с ошибкой.
