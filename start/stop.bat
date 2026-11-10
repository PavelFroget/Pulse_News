@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0.."

echo ============================================================
echo   PulseNews - остановка проекта
echo ============================================================
echo.

where docker >nul 2>&1
if errorlevel 1 (
  echo [ОШИБКА] Docker не найден в PATH.
  pause
  exit /b 1
)

if /I not "%~1"=="clean" goto normal_stop

echo ВНИМАНИЕ: удаляются контейнеры И данные базы в volume.
choice /C YN /M "Продолжить"
if errorlevel 2 goto cancelled
docker compose down -v
echo Контейнеры и volume удалены.
goto done

:normal_stop
docker compose down
echo Контейнеры остановлены. Данные базы сохранены в volume pulsenews_news_data.

:done
echo.
pause
endlocal
exit /b 0

:cancelled
echo Отменено.
echo.
pause
endlocal
exit /b 0