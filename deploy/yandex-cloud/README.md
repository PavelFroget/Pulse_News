# Стенд PulseNews в Yandex Cloud

Стенд обслуживает API по HTTPS. Это отдельный каталог `pulsenews-staging` с собственной VPC, Managed PostgreSQL 16 без публичного IP, Container Registry, Lockbox и Serverless Container. В него нельзя импортировать production-данные или использовать production-ключи. У API публичный URL, но авторизация личных маршрутов остаётся включённой. Демо-учётки и фоновые задачи выключены, справочники и 120 учебных новостей создаются при первом запуске.

## 1. Подготовить облако

Нужны облако с активным биллингом, учётная запись с правами на создание каталога, ресурсов и IAM-привязок в нём, [Yandex Cloud CLI](https://yandex.cloud/ru/docs/cli/quickstart) и [OpenTofu](https://opentofu.org/docs/intro/install/) 1.10+. Для первого запуска с GitHub нужен доступ на изменение Actions Variables в `PavelFroget/Pulse_News`. Команды ниже — PowerShell, из корня проекта на ветке с этим каталогом `deploy/`. Выполняйте их по шагам: после ошибки `plan` не запускайте `apply` со старым файлом плана.

```powershell
yc init
yc resource-manager cloud list
$env:TF_VAR_cloud_id = '<ID выделенного облака>'
$env:YC_TOKEN = (yc iam create-token).Trim()
$infra = 'deploy/yandex-cloud/infra'
tofu "-chdir=$infra" init
tofu "-chdir=$infra" plan -out=staging-base.tfplan
tofu "-chdir=$infra" apply staging-base.tfplan
```

Если реестр провайдеров недоступен, настройте официальное зеркало Yandex (до `init`). Сохраните вне репозитория файл, например `$HOME/pulsenews-tofu.rc`, и задайте `$env:TF_CLI_CONFIG_FILE = "$HOME/pulsenews-tofu.rc"`:

```hcl
provider_installation {
  network_mirror {
    url     = "https://terraform-mirror.yandexcloud.net/"
    include = ["registry.terraform.io/yandex-cloud/yandex"]
  }
}
```

Один раз создайте пустой Serverless Container. Провайдер IaC требует образ при создании контейнера; поэтому OpenTofu управляет его доступом, а pipeline — ревизиями. После создания оставьте параметр `bind_staging_container` включённым:

```powershell
$folder = (tofu "-chdir=$infra" output -raw staging_folder_id).Trim()
# Если `yc serverless container get --name pulsenews-staging --folder-id $folder`
# уже находит контейнер, пропустите create.
yc serverless container create --name pulsenews-staging --folder-id $folder
'bind_staging_container = true' | Set-Content -Encoding ascii "$infra/container.auto.tfvars"
tofu "-chdir=$infra" plan -out=staging-bind.tfplan
tofu "-chdir=$infra" apply staging-bind.tfplan
$vars = tofu "-chdir=$infra" output -json github_variables | ConvertFrom-Json
```

Проверяйте `plan` перед применением. Сохраните state и `container.auto.tfvars` в защищённом месте, для совместной работы используйте отдельное хранилище state с блокировкой. `.tfstate`, `.tfplan` и `.tfvars` исключены из Git. Не начинайте заново с пустым state в уже созданном окружении. `environment = "PRODUCTION"` в ресурсе PostgreSQL — канал обновлений СУБД, а не подключение к production PulseNews.

## 2. Подготовить БД и Lockbox

```powershell
$cluster = (tofu "-chdir=$infra" output -raw postgres_cluster_id).Trim()
$pgHost = (tofu "-chdir=$infra" output -raw postgres_host).Trim()
$pgHost
```

В консоли Yandex Cloud откройте этот кластер в каталоге стенда. Создайте пользователя `pulse` с отдельным случайным паролем (например, 32 случайных байта в hex) и БД `pulsenews`, владельцем выберите `pulse`. Не давайте этому пользователю доступ к другим БД. Можно выполнить то же через CLI, введя пароль без его передачи в аргументах процесса:

```powershell
$pgPassword = Read-Host 'Новый пароль пользователя pulse' -AsSecureString
[System.Net.NetworkCredential]::new('', $pgPassword).Password | yc managed-postgresql user create pulse --cluster-id $cluster --folder-id $folder --password-from-stdin
yc managed-postgresql database create pulsenews --cluster-id $cluster --folder-id $folder --owner pulse
Remove-Variable pgPassword
```

В Lockbox откройте `pulsenews-staging-backend` (`$vars.YC_LOCKBOX_SECRET_ID`) и добавьте **одну** версию с двумя записями:

| Ключ | Значение |
| --- | --- |
| `DATABASE_URL` | `postgresql+psycopg2://pulse:<пароль>@<postgres_host>:6432/pulsenews?sslmode=verify-full&sslrootcert=/app/backend/certs/yandex-cloud-mdb-ca.crt` |
| `SECRET_KEY` | Новый случайный секрет подписи, не менее 32 байт, сгенерированный менеджером паролей. |

В DSN подставьте `$pgHost` и пароль; если пароль содержит зарезервированные в URL символы, экранируйте их percent-encoding. Образ содержит [публичный CA Yandex](https://storage.yandexcloud.net/cloud-certs/CA.pem), проверенный по официальной копии; следите за его обновлением. Порт 6432 — Odyssey в режиме `SESSION`, необходимом для настроек сессии и соединений. Сам кластер принимает соединения только из VPC стенда. Сохраните ID версии Lockbox (не значения): его можно взять в консоли или командой `yc lockbox secret list-versions --id $vars.YC_LOCKBOX_SECRET_ID --folder-id $folder`.

## 3. Включить CD с GitHub

1. В [Actions Variables репозитория](https://github.com/PavelFroget/Pulse_News/settings/variables/actions) создайте переменные из `tofu output -json github_variables`: `YC_FOLDER_ID`, `YC_CONTAINER_ID`, `YC_REGISTRY_ID`, `YC_DEPLOY_SA_ID`, `YC_RUNTIME_SA_ID`, `YC_NETWORK_ID`, `YC_LOCKBOX_SECRET_ID`. Добавьте `YC_LOCKBOX_VERSION_ID` с ID версии из шага 2. Это идентификаторы, не пароли. **Не добавляйте** DSN, JWT-ключ, IAM-токен или JSON-ключ сервисного аккаунта в GitHub.
2. В `master` должен быть файл [`.github/workflows/cd-yandex-cloud.yml`](../../.github/workflows/cd-yandex-cloud.yml). Запустите **Actions → CD Yandex Cloud Staging → Run workflow → master → deploy**. После первого запуска каждый push в `master` запустит проверку, сборку `linux/amd64`, push в `cr.yandex` и деплой по digest. Повтор того же commit, digest и настроек проверяет существующую ревизию и не создаёт дубликат. При новом ID версии Lockbox создаётся новая ревизия.
3. Проверьте результат на URL из вывода `tofu`. В ответе `/api/health` должны быть `status: ok`, `db: up`, а лента должна вернуть учебную новость:

```powershell
$url = (tofu "-chdir=$infra" output -raw staging_url).Trim().TrimEnd('/')
curl.exe -fsS "$url/api/health"
curl.exe -fsS "$url/api/news?limit=1"
yc serverless container revision list --container-id $vars.YC_CONTAINER_ID --folder-id $folder
```

Swagger UI: откройте `$url/api/docs` в браузере.

OIDC разрешён только для конкретного GitHub-репозитория и `refs/heads/master`. IaC уже содержит immutable subject с ID владельца и репозитория. Для другого репозитория или собственного формата OIDC задайте точный `github_oidc_subject` и `github_repository`; не расширяйте доверие на PR или все ветки. Не добавляйте `environment:` в job без пересмотра subject. Ограничьте запись в `master` и изменения workflow через branch rules.

| Аккаунт | Роли и область действия |
| --- | --- |
| `pulsenews-staging-cd` | `container-registry.images.pusher` на registry; `serverless-containers.editor` на контейнер; `iam.serviceAccounts.user` на runtime-аккаунт; `vpc.user` только на каталог стенда. |
| `pulsenews-staging-runtime` | `container-registry.images.puller` на registry; `lockbox.payloadViewer` только на секрет приложения; `logging.writer` в каталоге стенда. |

### Первый тест до merge (опционально)

Оператор с правами на эти ресурсы может запустить настоящую ревизию прямо из чистого checkout PR. Нужны Python, локальный Docker Engine с Linux-контейнерами и Buildx (в том числе Docker Desktop), собственный краткоживущий IAM-токен. Не запускайте этот скрипт одновременно с выкладкой через Actions. Этот запуск не подтверждает GitHub OIDC; после merge всё равно запустите workflow на `master`.

```powershell
$vars.PSObject.Properties | ForEach-Object {
    Set-Item -Path "Env:$($_.Name)" -Value ([string]$_.Value)
}
$env:YC_LOCKBOX_VERSION_ID = '<ID активной версии Lockbox>'
$env:YC_IAM_TOKEN = (yc iam create-token).Trim()
$env:GITHUB_SHA = (git rev-parse HEAD).Trim()
python deploy/yandex-cloud/release.py
Remove-Item Env:YC_IAM_TOKEN
```

## 4. Откат и проверка

После выкладки CD проверяет `/api/health`, ленту и активную ревизию. Если проверка не проходит, CD реактивирует предыдущую ревизию, проверяет её и всё равно помечает run ошибкой. Первый релиз откатить не на что. Если результат операции облака неизвестен, CD не запускает конкурирующий откат: проверьте операцию по ID в Yandex Cloud и активную ревизию перед повтором или ручным откатом.

Для ручного отката запустите тот же workflow на `master`, выберите `rollback` и укажите ID предыдущей рабочей ревизии контейнера. Как альтернатива для оператора:

```powershell
yc serverless container rollback --id $vars.YC_CONTAINER_ID --folder-id $folder --revision-id '<рабочая ревизия>'
curl.exe -fsS "$url/api/health"
curl.exe -fsS "$url/api/news?limit=1"
```

Храните рабочие образы и версии секрета, на которые ссылаются ревизии для отката. Ротация JWT-ключа сбрасывает сессии; при ротации пароля БД сначала подготовьте способ сохранить доступ откатной версии. Откат приложения не отменяет изменения схемы или данных. Будущие изменения БД должны быть совместимы с предыдущей ревизией.

Для приёмки стенда запишите ссылки на Actions runs, два ID ревизий и результаты smoke: первый деплой, повтор без дубликатов, второй деплой, ручной откат и тест автоматического возврата при неуспешном smoke на своём стенде в согласованное окно. Затем повторите [нагрузочную проверку](../../qa/load/README.md) и приложите облачные метрики CPU, памяти и инстансов. Локальные тесты не заменяют эти проверки.

## Эксплуатация

- [Рассчитайте стоимость до `apply`](https://yandex.cloud/ru/prices). Одноузловой PostgreSQL оплачивается, пока существует запущенный кластер, даже если у контейнера нет трафика. Также учитывайте образы, Lockbox, логи и вызовы. Для API задан лимит двух инстансов на зону и нет постоянно прогретых инстансов.
- Логи и состояние проверяйте в консоли Yandex Cloud в каталоге стенда. При 503 проверьте сетевую привязку ревизии, TLS/владельца БД, статусы Lockbox-версии и IAM. Не переносите полные payload или токены в лог PR.
- После приёмки проверьте, остались ли в Cloud.ru ВМ, диски, IP и образы, относящиеся только к старому стенду. Если есть нужные данные, сохраните их, затем снимите эти ресурсы с эксплуатации и отзовите только выделенные ключи. Отключение старого GitHub workflow не останавливает биллинг Cloud.ru.
