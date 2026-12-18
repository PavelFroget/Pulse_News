# Настройка Continuous Deployment (CD) в Cloud.ru

Данный раздел содержит конфигурацию и руководство по автоматическому развертыванию бэкенда сервиса **PulseNews** в облачной инфраструктуре **Cloud.ru** (ранее SberCloud).

---

## 1. Архитектура развертывания

```
GitHub Push (master) 
       │
       ▼
GitHub Actions CI/CD (.github/workflows/cd-cloud-ru.yml)
  ├── 1. Проверка синтаксиса и прогон тестов (pytest)
  ├── 2. Сборка Docker-образа бэкенда (Buildx)
  ├── 3. Публикация в Cloud.ru Container Registry (cr.cloud.ru)
  └── 4. Доставка на ВМ Cloud.ru Evolution Compute через SSH / SCP:
         ├── Синхронизация docker-compose.cloud.yml и deploy.sh
         ├── Загрузка свежих образов из реестра
         ├── Бесшовный перезапуск контейнеров (docker compose up -d)
         └── Проверка healthcheck (/api/health)
```

---

## 2. Предварительные шаги в Cloud.ru

### Шаг 1: Создание Container Registry (CR)
1. В консоли Cloud.ru перейдите в сервис **Container Registry**.
2. Создайте реестр (например, с именем `pulsenews`).
3. Создайте сервисного пользователя / робота с ролью `Developer` или `Admin` для пуша и пулла образов.
4. Сохраните логин и пароль робота.

### Шаг 2: Создание виртуальной машины (Evolution Compute)
1. В консоли Cloud.ru создайте ВМ на базе **Ubuntu 22.04 LTS / 24.04 LTS**.
2. Привяжите **Публичный IP-адрес** к ВМ.
3. Откройте в группе безопасности (Security Group) порты:
   - `22/TCP` — доступ по SSH;
   - `80/TCP` — HTTP (фронтенд);
   - `8000/TCP` — API бэкенда;
   - `443/TCP` — HTTPS (при наличии SSL-сертификата).
4. Установите на ВМ Docker и Docker Compose:
   ```bash
   curl -fsSL https://get.docker.com | sh
   sudo usermod -aG docker $USER
   sudo systemctl enable --now docker
   ```

---

## 3. Секреты в репозитории GitHub (GitHub Actions Secrets)

Перейдите в репозиторий: **Settings -> Secrets and variables -> Actions** и добавьте следующие секреты:

| Имя секрета | Описание | Пример |
|---|---|---|
| `CLOUD_RU_ROBOT_LOGIN` | Логин робота Cloud.ru Container Registry | `cr-robot-xxx` |
| `CLOUD_RU_ROBOT_PASSWORD` | Пароль / API-токен робота | `••••••••••••` |
| `CLOUD_RU_PROJECT` | Название проекта / реестра в CR | `pulsenews` |
| `CLOUD_RU_VM_HOST` | Публичный IP-адрес ВМ Cloud.ru | `178.xxx.xxx.xxx` |
| `CLOUD_RU_VM_USER` | Имя пользователя SSH на ВМ | `ubuntu` |
| `CLOUD_RU_SSH_KEY` | Приватный SSH-ключ для доступа к ВМ | `-----BEGIN OPENSSH PRIVATE KEY-----...` |
| `CLOUD_RU_SSH_PORT` | Порт SSH (необязательно, по умолчанию 22) | `22` |
| `SECRET_KEY` | Секретный ключ подписи JWT токенов (обязателен) | сгенерируйте: `openssl rand -hex 32` |

---

## 4. Файлы конфигурации CD

- **`.github/workflows/cd-cloud-ru.yml`** — пайплайн GitHub Actions:
  - Автоматически запускается при коммитах в `master` (в пути `backend/**`, `deploy/**`, `docker-compose.yml`);
  - **Режим верификации (Dry-Run)**: при отсутствии платных секретов Cloud.ru пайплайн автоматически прогоняет тесты, собирает Docker-образ, валидирует синтаксис Docker Compose и скрипта деплоя, и успешно завершается с зелёным статусом (без лишних расходов).
  - **Продакшен-деплой**: как только в секреты репозитория добавлены данные Cloud.ru, пайплайн автоматически пушит образ в `cr.cloud.ru` и выкатывает на ВМ.
  - Поддерживает ручной запуск (**Run workflow**) с возможностью указания произвольного тега образа или пропуска тестов.
- **`deploy/cloud-ru/docker-compose.cloud.yml`** — конфигурация сервисов для продакшена в Cloud.ru с использованием образов из `cr.cloud.ru`.
- **`deploy/cloud-ru/deploy.sh`** — скрипт деплоя на сервере с авторизацией в реестре, подтягиванием образов, рестартом и валидацией `/api/health`.

---

## 5. Ручной запуск и диагностика

### Ручной запуск пайплайна через GitHub
1. Перейдите во вкладку **Actions**.
2. Выберите workflow **CD Cloud.ru (Backend Deploy)**.
3. Нажмите **Run workflow**, выберите ветку `master` и запустите.

### Ручной запуск на сервере
При необходимости обновления на сервере вручную:
```bash
cd /opt/pulsenews
export CLOUD_RU_ROBOT_LOGIN="ваш_логин"
export CLOUD_RU_ROBOT_PASSWORD="ваш_пароль"
./deploy.sh
```

### Просмотр логов бэкенда на сервере
```bash
docker compose -f /opt/pulsenews/docker-compose.cloud.yml logs -f backend
```
