# Комплект QA для [задачи #111](https://github.com/PavelFroget/Pulse_News/issues/111)

Подтверждение результатов регресса и проверок безопасности для релизного тега `v1.0.0`.

## Состав

- [Описание задачи](Описание_задачи.md)
- [Отчёт тестирования](Отчет_тестирования.md) — сводка регресса, безопасности, найденных несоответствий и остаточных рисков.
- `regression-summary.json` — машинная сводка прогонов регресса (backend, security, lint, deploy, frontend build, E2E, defense, load, tag).
- `security-summary.json` — сводка проверок безопасности (gitleaks, pip-audit, npm audit, конфигурация/секреты, security-тесты) без значений секретов.
- `logs/pytest-full.txt`, `logs/pytest-security.txt`, `logs/e2e-smoke.txt`, `logs/deploy-unittest.txt` — вывод соответствующих прогонов.
- `info/release-v1.0.0-regression-security.md` — отчёт для приёмки в каталоге `info/`.

## Как повторить

Из корня репозитория на коммите тега `715b452905f3129bf281b7684e4f5b687e48af43` (`v1.0.0`):

```powershell
$env:PYTHONIOENCODING = 'utf-8'
python -m pip install -r qa/backend/requirements-qa.txt -r qa/backend/requirements-lint.txt
$tests = @(Get-ChildItem qa/backend/test_*.py | Select-Object -ExpandProperty FullName)
python -m pytest -c qa/backend/pytest.ini @tests -q
python -m pytest -c qa/backend/pytest.ini qa/backend/test_security_hardening.py qa/backend/test_api_boundaries.py qa/backend/test_auth.py qa/backend/test_auth_access.py qa/backend/test_cloud_auth.py qa/backend/test_rate_limiter.py qa/backend/test_load_guards.py qa/backend/test_admin.py -q
python -m ruff check backend deploy/yandex-cloud qa/load
python -m unittest discover -s deploy/yandex-cloud
```

Frontend и E2E — после запуска backend (`uvicorn backend.main:app --host 127.0.0.1 --port 8000`) и frontend (`npm run dev -- --host 127.0.0.1 --strictPort` в `frontend/`, деморежим, чистая SQLite):

```powershell
cd frontend; npm ci; npm run build; cd ..
cd qa/e2e; npm ci; npx playwright install ffmpeg
npx playwright test
node defense-run.mjs --out ..\backend\[Testing + BE]\ Проверить\ вход\ и\ главный\ сценарий\ в\ день\ защиты\ и\ записать\ прогон
```

Секреты и зависимости:

```powershell
gitleaks dir <чистая-копия-тега> --redact=100
gitleaks git . --log-opts=--all --redact=100
python -m pip_audit -r backend/requirements.txt
npm audit --omit=dev  # в frontend/
```
