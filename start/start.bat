@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0.."

echo ============================================================
echo   PulseNews - запуск проекта в Docker
echo ============================================================
echo.

where docker >nul 2>&1
if errorlevel 1 (
  echo [ОШИБКА] Docker не найден в PATH.
  echo Установите Docker Desktop: https://www.docker.com/products/docker-desktop/
  pause
  exit /b 1
)

docker info >nul 2>&1
if not errorlevel 1 goto docker_ready

echo [1/4] Docker Desktop не запущен. Пытаюсь запустить...

set "DOCKER_EXE="
if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" set "DOCKER_EXE=%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
if not defined DOCKER_EXE if exist "%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe" set "DOCKER_EXE=%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe"
if not defined DOCKER_EXE if exist "%LOCALAPPDATA%\Docker\Docker Desktop.exe" set "DOCKER_EXE=%LOCALAPPDATA%\Docker\Docker Desktop.exe"

if not defined DOCKER_EXE (
  echo [ОШИБКА] Не удалось найти Docker Desktop. Запустите его вручную.
  pause
  exit /b 1
)

start "" "%DOCKER_EXE%"
set /a ATTEMPTS=0

:wait_docker
timeout /t 3 /nobreak >nul
docker info >nul 2>&1
if not errorlevel 1 goto docker_ready
set /a ATTEMPTS+=1
if !ATTEMPTS! geq 30 (
  echo [ОШИБКА] Docker не запустился за 90 секунд. Запустите Docker Desktop вручную и повторите.
  pause
  exit /b 1
)
goto wait_docker

:docker_ready

if not defined SECRET_KEY (
  echo [INFO] SECRET_KEY не задан - генерирую временный ключ для локального запуска...
  for /f "delims=" %%i in ('powershell -NoProfile -Command "[guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')"') do set "SECRET_KEY=%%i"
)
if not defined SECRET_KEY (
  echo [ОШИБКА] Не удалось сгенерировать SECRET_KEY. Задайте его вручную.
  pause
  exit /b 1
)

echo [2/4] Сборка и запуск контейнеров...
docker compose up -d --build
if errorlevel 1 (
  echo.
  echo [ОШИБКА] Не удалось собрать или запустить контейнеры.
  echo Проверьте вывод выше: docker compose logs
  pause
  exit /b 1
)

echo [3/4] Ожидание готовности приложения...
set /a TRIES=0

:wait_app
set /a TRIES+=1
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://localhost:5173/api/health' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } } catch { }; exit 1"
if not errorlevel 1 goto app_ready
if !TRIES! geq 40 (
  echo [ПРЕДУПРЕЖДЕНИЕ] Приложение ещё не отвечает. Проверьте: docker compose logs backend
  goto app_ready
)
timeout /t 3 /nobreak >nul
goto wait_app

:app_ready
setlocal DisableDelayedExpansion
echo [4/5] Создание тестовых аккаунтов...
docker compose exec -T backend python /app/scripts/seed_dev.py
if errorlevel 1 echo [ПРЕДУПРЕЖДЕНИЕ] Не удалось создать тестовые аккаунты. Проверьте TEST_ACCOUNTS.md и docker compose logs backend.
echo [5/5] Готово. Открываю браузер...
start "" http://localhost:5173

echo.
echo ============================================================
echo   Приложение запущено
echo ============================================================
echo   Frontend:  http://localhost:5173
echo   API docs:  http://localhost:8000/api/docs
echo   Health:    http://localhost:8000/api/health
echo.
echo   Тестовые аккаунты (только для разработки):
echo     user@pulsenews.local     / PnUser!7Kx9mQ2v
echo     premium@pulsenews.local  / PnPremium!4Rt8wZ3n
echo     admin@pulsenews.local    / PnAdmin!6Hs2yL9c
echo   Подробнее: TEST_ACCOUNTS.md
echo.
echo   Остановка: start\stop.bat
echo ============================================================
echo.
pause
endlocal