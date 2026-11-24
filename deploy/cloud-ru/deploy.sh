#!/usr/bin/env bash
set -euo pipefail

# ==============================================================================
# Скрипт автоматического развертывания PulseNews на виртуальной машине Cloud.ru
# ==============================================================================

DEPLOY_DIR="${DEPLOY_DIR:-/opt/pulsenews}"
COMPOSE_FILE="${DEPLOY_DIR}/docker-compose.cloud.yml"
ENV_FILE="${DEPLOY_DIR}/.env"

echo "=== [Cloud.ru CD] Начало развертывания: $(date -u +"%Y-%m-%dT%H:%M:%SZ") ==="

# 1. Проверка рабочей директории
mkdir -p "${DEPLOY_DIR}"
cd "${DEPLOY_DIR}"

# 2. Аутентификация в Cloud.ru Container Registry
if [ -n "${CLOUD_RU_ROBOT_LOGIN:-}" ] && [ -n "${CLOUD_RU_ROBOT_PASSWORD:-}" ]; then
    echo "--> Авторизация в Cloud.ru Container Registry (cr.cloud.ru)..."
    echo "${CLOUD_RU_ROBOT_PASSWORD}" | docker login cr.cloud.ru -u "${CLOUD_RU_ROBOT_LOGIN}" --password-stdin
fi

# 3. Загрузка свежих образов
echo "--> Загрузка актуальных образов контейнеров..."
docker compose -f "${COMPOSE_FILE}" pull

# 4. Перезапуск сервисов с минимальным временем простоя
echo "--> Запуск обновленных контейнеров..."
docker compose -f "${COMPOSE_FILE}" up -d --remove-orphans

# 5. Проверка статуса работоспособности (Healthcheck)
echo "--> Ожидание прохождения healthcheck бэкенда..."
HEALTH_URL="http://127.0.0.1:8000/api/health"
MAX_ATTEMPTS=20
ATTEMPT=1
SUCCESS=0

while [ "${ATTEMPT}" -le "${MAX_ATTEMPTS}" ]; do
    if curl -s -f -m 3 "${HEALTH_URL}" > /dev/null 2>&1; then
        echo "--> Сервис успешно запущен и отвечает 200 OK на ${HEALTH_URL}"
        SUCCESS=1
        break
    fi
    echo "    Попытка ${ATTEMPT}/${MAX_ATTEMPTS}: бэкенд инициализируется, ждем 3 сек..."
    sleep 3
    ATTEMPT=$((ATTEMPT + 1))
done

if [ "${SUCCESS}" -ne 1 ]; then
    echo "!!! Ошибка: Бэкенд не прошел проверку здоровья за отведенное время."
    docker compose -f "${COMPOSE_FILE}" logs --tail 50 backend
    exit 1
fi

# 6. Очистка устаревших Docker-образов
echo "--> Очистка устаревших слоев и образов..."
docker image prune -f --filter "until=24h" || true

echo "=== [Cloud.ru CD] Развертывание успешно завершено: $(date -u +"%Y-%m-%dT%H:%M:%SZ") ==="
