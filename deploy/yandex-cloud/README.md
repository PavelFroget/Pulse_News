# Стенд PulseNews в Yandex Cloud

Сайт и API работают по одному HTTPS-адресу: `/` — лента, `/auth` — регистрация и вход, `/api/docs` — Swagger. Это отдельный каталог `pulsenews-staging` с собственной VPC, Managed PostgreSQL 16 без публичного IP, Container Registry, Lockbox и Serverless Container. Не используйте здесь реальные данные или production-ключи. Для личных функций зарегистрируйте тестовую учётку или явно создайте локальные тестовые аккаунты через `scripts/seed_dev.py`: на стенде встроенных демо-аккаунтов нет, фоновые парсеры отключены, рассылка для восстановления пароля не настроена. При первом запуске создаются справочники и 120 учебных новостей. Пересказ в карточке новости использует встроенный `heuristic-mvp-1.0`, без внешнего ML-сервиса.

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

Один раз создайте пустой Serverless Container. Провайдер IaC требует образ при создании контейнера; поэтому OpenTofu управляет его доступом, а pipeline — ревизиями. `bind_staging_container` включает поиск созданного контейнера, но сам по себе не открывает его. Включайте `allow_public_staging` отдельно, только на время согласованной работы с тестовыми данными:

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

Если платформа отклонит ссылки на секрет при выкладке от сервисного аккаунта (`Permission denied`), `release.py` повторит выкладку: прочитает те же значения из Lockbox по IAM-токену и передаст их переменными окружения. В логе появится предупреждение; ревизия получит значения в открытом виде, поэтому такая выкладка допустима только для стенда без реальных данных. Для этого CD-аккаунту нужна роль `lockbox.payloadViewer` на секрет.

## 3. Включить CD с GitHub

По умолчанию CD и публичный вызов выключены. Согласуйте одну ветку: `staging`, `master` или `feature/29-Setup-CD-in-Yandex.Cloud-and-create-staging-environment` для проверки задачи. Укажите её в `github_deploy_branch` и проверьте OpenTofu plan: должны добавляться только федерация GitHub, привязка точного OIDC subject и роль редактора контейнера. При использовании существующего стенда используйте тот же state, каталог и контейнер. Отсутствие этой переменной оставляет доверие GitHub неподключённым.

1. В [Actions Variables репозитория](https://github.com/PavelFroget/Pulse_News/settings/variables/actions) создайте переменные из `tofu output -json github_variables`, включая `YC_STAGING_BRANCH`. Добавьте `YC_LOCKBOX_VERSION_ID` с ID версии из шага 2. Это идентификаторы, не пароли. **Не добавляйте** DSN, JWT-ключ, IAM-токен или JSON-ключ сервисного аккаунта в GitHub.
2. Проверьте, что БД запущена и публичный вызов разрешён на время теста. Установите `YC_STAGING_DEPLOY_ENABLED=true`. Push в согласованную ветку с [`.github/workflows/cd-yandex-cloud.yml`](../../.github/workflows/cd-yandex-cloud.yml) запустит проверку, сборку `linux/amd64`, push в `cr.yandex` и деплой по digest. Другие ветки не получают доступ на выкладку. Повтор того же commit, digest и настроек проверяет существующую ревизию и не создаёт дубликат. При новом ID версии Lockbox создаётся новая ревизия. Ручной запуск из Actions появится после добавления workflow в ветку GitHub по умолчанию.
3. Проверьте результат на URL из вывода `tofu`. В ответе `/api/health` должны быть `status: ok`, `db: up`, а лента должна вернуть учебную новость:

```powershell
$url = (tofu "-chdir=$infra" output -raw staging_url).Trim().TrimEnd('/')
curl.exe -fsS "$url/api/health"
curl.exe -fsS "$url/api/news?limit=1"
yc serverless container revision list --container-id $vars.YC_CONTAINER_ID --folder-id $folder
```

Откройте `$url` для сайта или `$url/api/docs` для Swagger UI.

На публичном URL Yandex резервирует заголовок `Authorization` для IAM. Для личных маршрутов стенда отправляйте `X-PulseNews-Authorization: Bearer <access_token>`; токен выдаёт JSON-запрос `POST /api/auth/login`. В Swagger этот заголовок задаётся через **Authorize → PulseNewsBearer**. Локальный API по умолчанию использует обычный `Authorization: Bearer …`.

OIDC разрешён только для конкретного GitHub-репозитория и `refs/heads/<github_deploy_branch>`. IaC по умолчанию использует immutable subject с ID владельца и репозитория. Для другого репозитория обновите `github_repository`, `github_owner_id` и `github_repository_id`. Если репозиторий использует прежний формат subject без ID, задайте `github_immutable_subject=false`. Не расширяйте доверие на PR или все ветки и не добавляйте `environment:` в job без пересмотра subject. Ограничьте запись в ветку выкладки и изменения workflow через branch rules.

| Аккаунт | Роли и область действия |
| --- | --- |
| `pulsenews-staging-cd` | `container-registry.images.pusher` на registry; `serverless-containers.editor` на контейнер; `iam.serviceAccounts.user` на runtime-аккаунт; `vpc.user` только на каталог стенда; `lockbox.payloadViewer` на секрет приложения — для резервного чтения значений при выкладке. |
| `pulsenews-staging-runtime` | `container-registry.images.puller` на registry; `lockbox.payloadViewer` только на секрет приложения; `logging.writer` в каталоге стенда. |

### Выкладка без GitHub

Без CD изменения в Git сами на стенд не попадают. Перейдите на нужный коммит в чистом checkout и запустите команды ниже. Скрипт соберёт API и сайт одним образом (`backend/Dockerfile`, цель `staging`), опубликует `site-<commit>` и выложит ревизию по digest. URL, PostgreSQL и Lockbox при этом сохраняются; повторно запускать OpenTofu не нужно. Нужны Python, Yandex Cloud CLI (`yc`) в `PATH`, локальный Docker Engine с Linux-контейнерами и Buildx, а также собственный краткоживущий IAM-токен. Не запускайте операторскую и автоматическую выкладки одновременно. Саму ревизию `release.py` создаёт через `yc serverless container revision deploy`: REST-шлюз отвечает `403 Permission denied` на секреты Lockbox, привязанные к сервисному аккаунту, а CLI с тем же токеном выкладку разрешает. Логика отката и проверок по-прежнему работает через REST.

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

После выкладки `release.py` проверяет `/api/health`, ленту, HTML и файлы сайта, а также активную ревизию. Если проверка не проходит, скрипт реактивирует предыдущую ревизию, проверяет её API и всё равно завершает выкладку ошибкой. Первый релиз откатить не на что. Если результат операции облака неизвестен, скрипт не запускает конкурирующий откат: проверьте операцию по ID в Yandex Cloud и активную ревизию перед повтором или ручным откатом.

Если workflow уже есть в ветке по умолчанию, для ручного отката запустите его на ветке выкладки, выберите `rollback` и укажите ID предыдущей рабочей ревизии контейнера. Как альтернатива для оператора:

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

### Пауза без удаления данных

1. Установите GitHub Variable `YC_STAGING_DEPLOY_ENABLED=false`, если CD подключён. Убедитесь, что нет незавершённой выкладки. Для существующего контейнера стенда выполните `yc serverless container deny-unauthenticated-invoke --id $vars.YC_CONTAINER_ID --folder-id $folder`. Проверьте, что запрос к `$url` без токена получает 403.
2. Проверьте резервные копии через `yc managed-postgresql cluster list-backups --id $cluster --folder-id $folder --format json`. Если готовой копии нет, дождитесь автоматической или создайте её один раз через `yc managed-postgresql cluster backup --id $cluster --folder-id $folder`. Когда есть копия со статусом `DONE`, выполните `yc managed-postgresql cluster stop --id $cluster --folder-id $folder` и через `cluster get` подтвердите `STOPPED`. Вычисления остановленного PostgreSQL с `network-ssd` не тарифицируются; диск и другие сохранённые ресурсы могут тарифицироваться.
3. Для возобновления запустите тот же кластер командой `yc managed-postgresql cluster start --id $cluster --folder-id $folder`. Когда кластер в `RUNNING` и `ALIVE`, верните публичный вызов командой `yc serverless container allow-unauthenticated-invoke --id $vars.YC_CONTAINER_ID --folder-id $folder` и проверьте сайт, `/api/health`, вход и пересказ.

На время паузы оставьте `allow_public_staging = false` в параметрах IaC, иначе следующий `tofu apply` может восстановить публичный вызов. Не удаляйте кластер, Lockbox или образы ради паузы.
