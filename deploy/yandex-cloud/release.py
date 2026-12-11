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
        raise ReleaseError(f"HTTP {error.code} from {path}") from None
    except (ValueError, URLError, TimeoutError, OSError):
        raise ReleaseError(f"Invalid response or transport error from {path}") from None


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

    def wait(self, operation):
        deadline = monotonic() + 240
        while not operation.get("done"):
            if monotonic() >= deadline:
                raise ReleaseError(f"Cloud operation {operation['id']} timed out; check its status in Yandex Cloud")
            sleep(3)
            operation = request_json(f"{OPERATIONS}/{operation['id']}", token=self.token)
        if operation.get("error"):
            raise ReleaseError(f"Cloud operation {operation['id']} failed (code {operation['error'].get('code')})")
        return operation.get("response", {})

    def activate(self, revision):
        self.wait(request_json(f"{self.url}:rollback", token=self.token, payload={"revisionId": revision}))

    def deploy(self, payload):
        operation = request_json(f"{CONTAINERS}/revisions:deploy", token=self.token, payload=payload)
        revision = self.wait(operation).get("id") or self.active()
        if not revision:
            raise ReleaseError("Cloud did not report a deployed revision")
        return revision

    def verify(self, revision):
        for _ in range(12):
            try:
                health = request_json(f"{self.public_url}/api/health")
                if health.get("status") == "ok" and health.get("db") == "up":
                    feed = request_json(f"{self.public_url}/api/news?limit=1")
                    if feed.get("items") and self.active() == revision:
                        print(f"Revision {revision} passed health and feed checks: {self.public_url}")
                        return
            except ReleaseError:
                pass
            sleep(5)
        raise ReleaseError(f"Health or feed check failed for revision {revision}")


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


def publish(token, image, commit):
    tag = f"{image}:{commit}"
    with TemporaryDirectory(prefix="pulsenews-docker-") as directory:
        env = dict(os.environ, DOCKER_CONFIG=directory)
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
            "--push", "--tag", tag, "--metadata-file", str(metadata), "--file", "backend/Dockerfile", ".",
        ], env=env, check=True)
        digest = json.loads(metadata.read_text())["containerimage.digest"]
        if not DIGEST.fullmatch(digest):
            raise ReleaseError("Build did not produce a valid OCI digest")
        return f"{image}@{digest}"


def switch(container, previous, change):
    try:
        revision = change()
        container.verify(revision)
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
        container.verify(matching)
        return

    def change():
        if matching:
            container.activate(matching)
            return matching
        payload["description"] = description
        return container.deploy(payload)

    switch(container, previous, change)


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
