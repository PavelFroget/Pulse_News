"""Publish and manage immutable PulseNews revisions in the staging folder."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

CONTAINERS = "https://serverless-containers.api.cloud.yandex.net/containers/v1"
OPERATIONS = "https://operation.api.cloud.yandex.net/operations"
EXCHANGE = "https://auth.yandex.cloud/oauth/token"
DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
RESOURCE_ID = re.compile(r"[a-z0-9]{16,64}\Z")


class ReleaseError(Exception):
    pass


class RequestError(ReleaseError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


class OperationUncertain(ReleaseError):
    """The provider may still apply a revision change; do not claim a rollback."""


def request_json(url, *, token=None, payload=None, form=None):
    headers = {"Accept": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode()
    if form is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        body = urlencode(form).encode()
    path = urlsplit(url).path
    try:
        with urlopen(Request(url, data=body, headers=headers), timeout=15) as response:
            data = json.load(response)
            if not isinstance(data, dict):
                raise ValueError("Expected a JSON object")
            return data
    except HTTPError as error:
        # Never print provider response bodies or request payloads to the Actions log.
        raise RequestError(f"HTTP {error.code} from {path}", error.code) from None
    except (ValueError, URLError, TimeoutError, OSError):
        raise RequestError(f"Invalid response or transport error from {path}") from None


def site_ready(url):
    try:
        with urlopen(f"{url}/", timeout=15) as response:
            if response.status != 200 or response.headers.get_content_type() != "text/html":
                return False
            page = response.read(65536)
        if b'id="root"' not in page:
            return False
        for pattern, types in (
            (rb'src="(/assets/[\w.-]+\.js)"', {"application/javascript", "text/javascript"}),
            (rb'href="(/assets/[\w.-]+\.css)"', {"text/css"}),
        ):
            asset = re.search(pattern, page)
            if not asset:
                return False
            with urlopen(url + asset[1].decode("ascii"), timeout=15) as response:
                if response.status != 200 or response.headers.get_content_type() not in types or not response.read(1):
                    return False
        return True
    except (URLError, TimeoutError, OSError):
        return False


def resource_id(name):
    value = os.environ.get(name, "")
    if not RESOURCE_ID.fullmatch(value):
        raise ReleaseError(f"Set {name} to the staging resource ID (see deploy/yandex-cloud/README.md)")
    return value


def iam_token():
    if token := os.environ.get("YC_IAM_TOKEN"):
        return token  # Optional operator access outside GitHub Actions.
    account = resource_id("YC_DEPLOY_SA_ID")
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    oidc_url = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_URL")
    oidc_request_token = os.environ.get("ACTIONS_ID_TOKEN_REQUEST_TOKEN")
    if not (oidc_url and oidc_request_token and re.fullmatch(r"[\w.-]+/[\w.-]+", repository)):
        raise ReleaseError("GitHub OIDC not available (id-token: write is required)")
    query = urlencode({"audience": f"https://github.com/{repository}"})
    separator = "&" if "?" in oidc_url else "?"
    jwt = request_json(oidc_url + separator + query, token=oidc_request_token)["value"]
    result = request_json(EXCHANGE, form={
        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
        "requested_token_type": "urn:ietf:params:oauth:token-type:access_token",
        "audience": account,
        "subject_token": jwt,
        "subject_token_type": "urn:ietf:params:oauth:token-type:id_token",
    })
    token = result["access_token"]
    print(f"::add-mask::{token}", flush=True)
    return token


class Container:
    def __init__(self, token, container_id, folder_id):
        self.token = token
        self.id = container_id
        self.url = f"{CONTAINERS}/containers/{container_id}"
        info = request_json(self.url, token=token)
        public_url = urlsplit(info["url"])
        if info["folderId"] != folder_id or public_url.scheme != "https" or not public_url.hostname:
            raise ReleaseError("Container is not in the configured staging folder or has no HTTPS URL")
        self.public_url = info["url"].rstrip("/")

    def revisions(self):
        query = {"containerId": self.id, "pageSize": 100}
        while True:
            page = request_json(f"{CONTAINERS}/revisions?{urlencode(query)}", token=self.token)
            yield from page.get("revisions", [])
            if not page.get("nextPageToken"):
                return
            query["pageToken"] = page["nextPageToken"]

    def active(self):
        return next((rev["id"] for rev in self.revisions() if rev["status"] == "ACTIVE"), None)

    def change(self, url, payload):
        try:
            operation = request_json(url, token=self.token, payload=payload)
        except RequestError as error:
            if error.status is not None and 400 <= error.status < 500 and error.status != 408:
                raise
            raise OperationUncertain(
                f"{error}; the operation may have been accepted. Check staging operations before retrying"
            ) from None
        return self.wait(operation)

    def wait(self, operation):
        operation_id = operation.get("id")
        if not operation_id:
            raise OperationUncertain("Provider returned no operation ID; check staging operations before retrying")
        deadline = monotonic() + 240
        while not operation.get("done"):
            if monotonic() >= deadline:
                raise OperationUncertain(f"Cloud operation {operation_id} not confirmed; check its status before retrying")
            sleep(3)
            try:
                operation = request_json(f"{OPERATIONS}/{operation_id}", token=self.token)
            except RequestError as error:
                if error.status is not None and 400 <= error.status < 500 and error.status not in {408, 429}:
                    raise OperationUncertain(f"Cannot query cloud operation {operation_id}: {error}") from None
        if operation.get("error"):
            raise ReleaseError(f"Cloud operation {operation_id} failed (code {operation['error'].get('code')})")
        return operation.get("response", {})

    def activate(self, revision):
        self.change(f"{self.url}:rollback", {"revisionId": revision})

    def deploy(self, payload):
        return deploy_revision(payload, self.token)

    def verify(self, revision, *, require_site=False):
        for _ in range(12):
            try:
                health = request_json(f"{self.public_url}/api/health")
                if health.get("status") == "ok" and health.get("db") == "up":
                    feed = request_json(f"{self.public_url}/api/news?limit=1")
                    if (feed.get("items") and (not require_site or site_ready(self.public_url))
                            and self.active() == revision):
                        checks = "site, health and feed" if require_site else "health and feed"
                        print(f"Revision {revision} passed {checks} checks: {self.public_url}")
                        return
            except ReleaseError:
                pass
            sleep(5)
        checks = "Site, health or feed" if require_site else "Health or feed"
        raise ReleaseError(f"{checks} check failed for revision {revision}")


def revision_spec(container_id):
    return {
        "containerId": container_id,
        "resources": {"cores": "1", "memory": str(1024**3), "coreFraction": "100"},
        "concurrency": "8",
        "executionTimeout": "30s",
        "serviceAccountId": resource_id("YC_RUNTIME_SA_ID"),
        "connectivity": {"networkId": resource_id("YC_NETWORK_ID")},
        "scalingPolicy": {"zoneInstancesLimit": "2"},
        "logOptions": {"folderId": resource_id("YC_FOLDER_ID")},
        "imageSpec": {"environment": {
            "DEMO_MODE": "false",
            "REQUIRE_POSTGRES": "true",
            "SEED_ON_START": "true",
            "ENABLE_SCHEDULER": "false",
            "ENABLE_TELEGRAM_PARSING": "false",
            "CORS_ORIGINS": "",
            "POOL_SIZE": "8",
            "API_RATE_LIMIT_ENABLED": "true",
            "FEED_CACHE_TTL_SECONDS": "10",
        }},
        "secrets": [
            {"id": resource_id("YC_LOCKBOX_SECRET_ID"), "versionId": resource_id("YC_LOCKBOX_VERSION_ID"),
             "key": key, "environmentVariable": key}
            for key in ("DATABASE_URL", "SECRET_KEY")
        ],
    }


def secret_arguments(payload):
    """Reference Lockbox values so the container never stores them in plain sight."""
    arguments = []
    for secret in payload["secrets"]:
        arguments += ["--secret", ",".join((
            f'id={secret["id"]}', f'version-id={secret["versionId"]}',
            f'key={secret["key"]}', f'environment-variable={secret["environmentVariable"]}'))]
    return arguments


def lockbox_environment(payload, environment):
    """Return CLI arguments with the values read from Lockbox at deploy time.

    The container API can reject Lockbox references from a service account even when that account
    can read the payload, so the same secret values are passed as environment variables instead.
    """
    cli = os.environ.get("YC_CLI", "yc")
    folder = payload["logOptions"]["folderId"]
    arguments = []
    for secret in payload["secrets"]:
        try:
            result = subprocess.run(
                [cli, "lockbox", "payload", "get", "--id", secret["id"],
                 "--version-id", secret["versionId"], "--key", secret["key"],
                 "--folder-id", folder],
                text=True, capture_output=True, timeout=120, env=environment)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ReleaseError(f"Cannot run the Yandex Cloud CLI: {error}") from None
        if result.returncode != 0:
            raise ReleaseError(f'Cannot read the Lockbox secret {secret["id"]} key {secret["key"]}')
        value = result.stdout.rstrip("\r\n")
        if not value:
            raise ReleaseError(f'Lockbox secret {secret["id"]} has no text value for {secret["key"]}')
        arguments += ["--environment", f'{secret["environmentVariable"]}={value}']
    return arguments


def deploy_revision(payload, token):
    """Deploy through the CLI: the REST gateway denies service-account secrets to Lockbox."""
    cli = os.environ.get("YC_CLI", "yc")
    args = [
        cli, "serverless", "container", "revision", "deploy",
        "--container-id", payload["containerId"],
        "--image", payload["imageSpec"]["imageUrl"],
        "--description", payload["description"],
        "--service-account-id", payload["serviceAccountId"],
        "--network-id", payload["connectivity"]["networkId"],
        "--memory", f'{int(payload["resources"]["memory"]) // (1024 * 1024)}MB',
        "--cores", payload["resources"]["cores"],
        "--core-fraction", payload["resources"]["coreFraction"],
        "--execution-timeout", payload["executionTimeout"],
        "--concurrency", payload["concurrency"],
        "--zone-instances-limit", payload["scalingPolicy"]["zoneInstancesLimit"],
        "--log-folder-id", payload["logOptions"]["folderId"],
        "--format", "json",
        "--no-cli-auto-prompt",
    ]
    for name, value in payload["imageSpec"]["environment"].items():
        args += ["--environment", f"{name}={value}"]
    environment = dict(os.environ, YC_IAM_TOKEN=token)
    environment.pop("YC_TOKEN", None)

    def run_cli(extra):
        try:
            return subprocess.run(args + extra, text=True, capture_output=True, timeout=240,
                                  env=environment)
        except FileNotFoundError:
            raise ReleaseError(
                "Install the Yandex Cloud CLI (yc) to deploy a revision with Lockbox secrets") from None
        except (OSError, subprocess.TimeoutExpired) as error:
            raise ReleaseError(f"Cannot run the Yandex Cloud CLI: {error}") from None

    def describe(result):
        lines = [line.strip() for line in result.stderr.splitlines() if line.strip()]
        message = next((line for line in lines if line.startswith("ERROR:")),
                       lines[-1] if lines else "unknown error")
        if "desc = " in message:
            message = message.split("desc = ", 1)[1]
        return message

    result = run_cli(secret_arguments(payload))
    if result.returncode != 0 and "permission denied" in describe(result).lower():
        print("::warning::Yandex Cloud rejected Lockbox references from the service account; "
              "passing the same values as environment variables", flush=True)
        result = run_cli(lockbox_environment(payload, environment))
    if result.returncode != 0:
        raise ReleaseError(f"Yandex Cloud CLI could not deploy the revision: {describe(result)[:300]}")
    try:
        revision = json.loads(result.stdout).get("id")
    except (ValueError, AttributeError):
        raise ReleaseError("Yandex Cloud CLI returned an unexpected result") from None
    if not revision:
        raise ReleaseError("Yandex Cloud CLI did not report the deployed revision ID")
    return revision


def docker_environment(directory):
    source = Path(os.environ.get("DOCKER_CONFIG") or Path.home() / ".docker").resolve()
    try:
        config = json.loads((source / "config.json").read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        config = {}
    except (OSError, ValueError):
        raise ReleaseError("Cannot read Docker client configuration") from None
    plugins = config.get("cliPluginsExtraDirs", []) if isinstance(config, dict) else None
    if not isinstance(plugins, list) or any(not isinstance(path, str) for path in plugins):
        raise ReleaseError("Invalid Docker client plugin configuration")
    # Preserve Buildx discovery (Docker Desktop uses the user's plugin directory), not login data.
    # An empty auth entry prevents Docker from selecting a system-wide credential store by default.
    isolated = {"cliPluginsExtraDirs": [str(source / "cli-plugins"), *plugins], "auths": {"cr.yandex": {}}}
    (Path(directory) / "config.json").write_text(json.dumps(isolated), encoding="utf-8")

    host = subprocess.run(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"],
                          check=True, capture_output=True, text=True).stdout.strip()
    if not host.startswith(("unix://", "npipe:////./pipe/")):
        raise ReleaseError("Use a local Docker Engine context (Linux containers) for the release")
    env = dict(os.environ, DOCKER_CONFIG=str(directory), DOCKER_HOST=host)
    for name in ("DOCKER_CONTEXT", "BUILDX_CONFIG", "BUILDX_BUILDER"):
        env.pop(name, None)
    return env


def publish(token, image, commit):
    tag = f"{image}:site-{commit}"
    with TemporaryDirectory(prefix="pulsenews-docker-") as directory:
        env = docker_environment(directory)
        subprocess.run(["docker", "login", "cr.yandex", "--username", "iam", "--password-stdin"],
                       input=token + "\n", text=True, check=True, env=env)
        previous = subprocess.run(
            ["docker", "buildx", "imagetools", "inspect", "--format", "{{.Manifest.Digest}}", tag],
            text=True, capture_output=True, env=env,
        )
        if previous.returncode == 0 and DIGEST.fullmatch(previous.stdout.strip()):
            return f"{image}@{previous.stdout.strip()}"
        metadata = Path(directory) / "build.json"
        subprocess.run([
            "docker", "buildx", "build", "--platform", "linux/amd64", "--provenance=false", "--sbom=false",
            "--push", "--tag", tag, "--metadata-file", str(metadata),
            "--file", "backend/Dockerfile", "--target", "staging", ".",
        ], env=env, check=True)
        digest = json.loads(metadata.read_text())["containerimage.digest"]
        if not DIGEST.fullmatch(digest):
            raise ReleaseError("Build did not produce a valid OCI digest")
        return f"{image}@{digest}"


def switch(container, previous, change, *, require_site=False):
    try:
        revision = change()
        container.verify(revision, require_site=require_site)
    except OperationUncertain:
        # Returning to the old revision while this operation is in flight would race it.
        raise
    except ReleaseError as failure:
        if not previous:
            raise ReleaseError(f"{failure}; no previous revision to restore") from None
        print(f"{failure}; restoring previous revision {previous}", file=sys.stderr)
        try:
            if container.active() != previous:
                container.activate(previous)
            container.verify(previous)
        except ReleaseError as rollback_error:
            raise ReleaseError(f"{failure}; rollback to {previous} not confirmed: {rollback_error}") from None
        raise ReleaseError(f"{failure}; previous revision {previous} restored") from None


def release(container, commit, image, payload):
    payload = {**payload, "imageSpec": {**payload["imageSpec"], "imageUrl": image}}
    config_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:16]
    description = f"git:{commit};config:{config_hash}"
    revisions = list(container.revisions())
    previous = next((rev["id"] for rev in revisions if rev["status"] == "ACTIVE"), None)
    matching = next((rev["id"] for rev in revisions
                     if rev.get("description") == description and rev["status"] in ("ACTIVE", "OBSOLETE")), None)
    if matching is not None and matching == previous:
        container.verify(matching, require_site=True)
        return

    def change():
        if matching:
            container.activate(matching)
            return matching
        payload["description"] = description
        return container.deploy(payload)

    switch(container, previous, change, require_site=True)


def rollback(container, revision):
    revisions = {rev["id"]: rev["status"] for rev in container.revisions()}
    if revisions.get(revision) not in ("ACTIVE", "OBSOLETE"):
        raise ReleaseError("Rollback revision is not available in this staging container")
    previous = next((rid for rid, state in revisions.items() if state == "ACTIVE"), None)

    def change():
        if previous != revision:
            container.activate(revision)
        return revision

    switch(container, previous, change)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rollback", metavar="REVISION_ID")
    args = parser.parse_args()
    try:
        container_id = resource_id("YC_CONTAINER_ID")
        folder_id = resource_id("YC_FOLDER_ID")
        if args.rollback is not None and not RESOURCE_ID.fullmatch(args.rollback):
            raise ReleaseError("Supply a valid existing staging revision ID for rollback")
        token = iam_token()
        container = Container(token, container_id, folder_id)
        if args.rollback:
            rollback(container, args.rollback)
            return 0
        commit = os.environ.get("GITHUB_SHA", "")
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            raise ReleaseError("GITHUB_SHA must identify the commit being built")
        spec = revision_spec(container_id)
        image = publish(token, f"cr.yandex/{resource_id('YC_REGISTRY_ID')}/backend", commit)
        release(container, commit, image, spec)
    except (KeyError, OSError, subprocess.CalledProcessError, ReleaseError) as error:
        print(f"Staging release failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
