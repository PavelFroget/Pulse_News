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
echo [4/4] Готово. Открываю браузер...
start "" http://localhost:5173

echo.
echo ============================================================
echo   Приложение запущено
echo ============================================================
echo   Frontend:  http://localhost:5173
echo   API docs:  http://localhost:8000/api/docs
echo   Health:    http://localhost:8000/api/health
echo.
echo   Демо-аккаунты:
echo     user@pulsenews.local     / Demo123!
echo     premium@pulsenews.local  / Demo123!
echo     admin@pulsenews.local    / Admin123!
echo.
echo   Остановка: start\stop.bat
echo ============================================================
echo.
pause
endlocal