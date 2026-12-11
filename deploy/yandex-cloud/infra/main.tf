terraform {
  required_version = ">= 1.10.0"
  required_providers {
    yandex = {
      source  = "registry.terraform.io/yandex-cloud/yandex"
      version = "0.264.0"
    }
  }
}

variable "cloud_id" {
  type        = string
  description = "Existing Yandex Cloud with active billing. Only a new staging folder is managed."
}

variable "github_repository" {
  type        = string
  default     = "PavelFroget/Pulse_News"
  description = "Case-sensitive owner/repository in the trusted GitHub OIDC subject."
}

variable "github_oidc_subject" {
  type        = string
  default     = "repo:PavelFroget@157232730/Pulse_News@1483824658:ref:refs/heads/master"
  description = "Exact immutable GitHub OIDC subject for master. Update together with github_repository for a different repository."
}

variable "bind_staging_container" {
  type        = bool
  default     = false
  description = "Enable after creating an empty pulsenews-staging Serverless Container in the isolated folder."
}

provider "yandex" {
  cloud_id = var.cloud_id
  zone     = "ru-central1-a"
}

locals {
  name          = "pulsenews-staging"
  oidc_audience = "https://github.com/${var.github_repository}"
  zones = {
    ru-central1-a = "10.54.1.0/24"
    ru-central1-b = "10.54.2.0/24"
    ru-central1-d = "10.54.3.0/24"
  }
  deploy_member  = "serviceAccount:${yandex_iam_service_account.deploy.id}"
  runtime_member = "serviceAccount:${yandex_iam_service_account.runtime.id}"
}

resource "yandex_resourcemanager_folder" "staging" {
  name     = local.name
  cloud_id = var.cloud_id
}

resource "yandex_vpc_network" "staging" {
  name      = local.name
  folder_id = yandex_resourcemanager_folder.staging.id
}

resource "yandex_vpc_subnet" "staging" {
  for_each       = local.zones
  name           = "${local.name}-${each.key}"
  zone           = each.key
  folder_id      = yandex_resourcemanager_folder.staging.id
  network_id     = yandex_vpc_network.staging.id
  v4_cidr_blocks = [each.value]
}

resource "yandex_vpc_security_group" "postgres" {
  name       = "${local.name}-postgres"
  folder_id  = yandex_resourcemanager_folder.staging.id
  network_id = yandex_vpc_network.staging.id

  ingress {
    description    = "Yandex Serverless Containers service subnets in the staging VPC"
    protocol       = "TCP"
    port           = 6432
    v4_cidr_blocks = ["198.19.0.0/16"]
  }
}

resource "yandex_mdb_postgresql_cluster" "staging" {
  name                = local.name
  folder_id           = yandex_resourcemanager_folder.staging.id
  environment         = "PRODUCTION" # Stable PostgreSQL update channel, not an application prod environment.
  network_id          = yandex_vpc_network.staging.id
  security_group_ids  = [yandex_vpc_security_group.postgres.id]
  deletion_protection = true

  config {
    version = "16"
    resources {
      resource_preset_id = "b2.medium"
      disk_type_id       = "network-ssd"
      disk_size          = 20
    }
    pooler_config {
      pooling_mode = "SESSION"
    }
  }

  host {
    zone             = "ru-central1-a"
    subnet_id        = yandex_vpc_subnet.staging["ru-central1-a"].id
    assign_public_ip = false
  }
}

resource "yandex_container_registry" "staging" {
  name      = local.name
  folder_id = yandex_resourcemanager_folder.staging.id
}

data "yandex_serverless_container" "api" {
  count     = var.bind_staging_container ? 1 : 0
  name      = local.name
  folder_id = yandex_resourcemanager_folder.staging.id
  # The provider's resource requires an image on creation. Bootstrap the empty container with yc;
  # keep IaC from redeploying revisions or requiring a dummy image.
}

resource "yandex_lockbox_secret" "app" {
  name                = "${local.name}-backend"
  folder_id           = yandex_resourcemanager_folder.staging.id
  deletion_protection = true
  # Populate the secret version out of band so Terraform state holds no credentials.
}

resource "yandex_iam_service_account" "deploy" {
  name      = "${local.name}-cd"
  folder_id = yandex_resourcemanager_folder.staging.id
}

resource "yandex_iam_service_account" "runtime" {
  name      = "${local.name}-runtime"
  folder_id = yandex_resourcemanager_folder.staging.id
}

resource "yandex_iam_workload_identity_oidc_federation" "github" {
  name      = "${local.name}-github"
  folder_id = yandex_resourcemanager_folder.staging.id
  issuer    = "https://token.actions.githubusercontent.com"
  jwks_url  = "https://token.actions.githubusercontent.com/.well-known/jwks"
  audiences = [local.oidc_audience]
}

resource "yandex_iam_workload_identity_federated_credential" "github" {
  service_account_id  = yandex_iam_service_account.deploy.id
  federation_id       = yandex_iam_workload_identity_oidc_federation.github.id
  external_subject_id = var.github_oidc_subject
}

resource "yandex_container_registry_iam_binding" "push" {
  registry_id = yandex_container_registry.staging.id
  role        = "container-registry.images.pusher"
  members     = [local.deploy_member]
}

resource "yandex_container_registry_iam_binding" "pull" {
  registry_id = yandex_container_registry.staging.id
  role        = "container-registry.images.puller"
  members     = [local.runtime_member]
}

resource "yandex_serverless_container_iam_binding" "deploy" {
  count        = var.bind_staging_container ? 1 : 0
  container_id = data.yandex_serverless_container.api[0].id
  role         = "serverless-containers.editor"
  members      = [local.deploy_member]
}

resource "yandex_serverless_container_iam_binding" "invoke" {
  count        = var.bind_staging_container ? 1 : 0
  container_id = data.yandex_serverless_container.api[0].id
  role         = "serverless-containers.containerInvoker"
  members      = ["system:allUsers"] # Test data only; application auth still applies.
}

resource "yandex_iam_service_account_iam_member" "use_runtime" {
  service_account_id = yandex_iam_service_account.runtime.id
  role               = "iam.serviceAccounts.user"
  member             = local.deploy_member
}

resource "yandex_resourcemanager_folder_iam_member" "use_vpc" {
  folder_id = yandex_resourcemanager_folder.staging.id
  role      = "vpc.user"
  member    = local.deploy_member
}

resource "yandex_lockbox_secret_iam_member" "read_payload" {
  secret_id = yandex_lockbox_secret.app.id
  role      = "lockbox.payloadViewer"
  member    = local.runtime_member
}

resource "yandex_resourcemanager_folder_iam_member" "write_logs" {
  folder_id = yandex_resourcemanager_folder.staging.id
  role      = "logging.writer"
  member    = local.runtime_member
}

output "github_variables" {
  value = {
    YC_FOLDER_ID         = yandex_resourcemanager_folder.staging.id
    YC_REGISTRY_ID       = yandex_container_registry.staging.id
    YC_CONTAINER_ID      = try(data.yandex_serverless_container.api[0].id, "")
    YC_DEPLOY_SA_ID      = yandex_iam_service_account.deploy.id
    YC_RUNTIME_SA_ID     = yandex_iam_service_account.runtime.id
    YC_NETWORK_ID        = yandex_vpc_network.staging.id
    YC_LOCKBOX_SECRET_ID = yandex_lockbox_secret.app.id
  }
}

output "postgres_host" {
  value = "c-${yandex_mdb_postgresql_cluster.staging.id}.rw.mdb.yandexcloud.net"
}

output "postgres_cluster_id" {
  value = yandex_mdb_postgresql_cluster.staging.id
}

output "staging_url" {
  value = try(data.yandex_serverless_container.api[0].url, "")
}

output "staging_folder_id" {
  value = yandex_resourcemanager_folder.staging.id
}
