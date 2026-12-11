import unittest
from email.message import Message
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from release import (Container, OperationUncertain, ReleaseError, RequestError, deploy_revision,
                     docker_environment, release, rollback, site_ready)


class ReleaseTests(unittest.TestCase):
    commit = "a" * 40
    image = "cr.yandex/registry/backend@sha256:" + "b" * 64

    def setUp(self):
        self.container = Mock()
        self.container.revisions.return_value = iter([{"id": "old", "status": "ACTIVE"}])
        self.container.deploy.return_value = "new"

    def test_success_and_idempotent_retry(self):
        release(self.container, self.commit, self.image, {"imageSpec": {}})
        payload = self.container.deploy.call_args.args[0]
        self.assertEqual(payload["imageSpec"]["imageUrl"], self.image)
        self.container.verify.assert_called_once_with("new", require_site=True)

        self.container.reset_mock()
        self.container.revisions.return_value = iter([
            {"id": "new", "status": "ACTIVE", "description": payload["description"]},
        ])
        release(self.container, self.commit, self.image, {"imageSpec": {}})
        self.container.deploy.assert_not_called()
        self.container.activate.assert_not_called()
        self.container.verify.assert_called_once_with("new", require_site=True)

    def test_image_digest_is_part_of_release_identity(self):
        release(self.container, self.commit, self.image, {"imageSpec": {}})
        old_description = self.container.deploy.call_args.args[0]["description"]
        self.container.revisions.return_value = iter([
            {"id": "new", "status": "ACTIVE", "description": old_description},
        ])
        release(self.container, self.commit, self.image.replace("b" * 64, "c" * 64), {"imageSpec": {}})
        self.assertNotEqual(self.container.deploy.call_args.args[0]["description"], old_description)
        self.assertEqual(self.container.deploy.call_count, 2)

    def test_failed_smoke_restores_previous_revision(self):
        self.container.active.return_value = "new"
        self.container.verify.side_effect = [ReleaseError("unhealthy"), None]
        with self.assertRaisesRegex(ReleaseError, "previous revision old restored"):
            release(self.container, self.commit, self.image, {"imageSpec": {}})
        self.container.activate.assert_called_once_with("old")
        self.container.verify.assert_called_with("old")

    def test_failed_rollback_is_not_reported_as_restored(self):
        self.container.active.return_value = "new"
        self.container.verify.side_effect = ReleaseError("unhealthy")
        self.container.activate.side_effect = ReleaseError("unavailable")
        with self.assertRaisesRegex(ReleaseError, "rollback to old not confirmed"):
            release(self.container, self.commit, self.image, {"imageSpec": {}})

    def test_first_failed_release_does_not_attempt_rollback(self):
        self.container.revisions.return_value = iter([])
        self.container.verify.side_effect = ReleaseError("unhealthy")
        with self.assertRaisesRegex(ReleaseError, "no previous revision"):
            release(self.container, self.commit, self.image, {"imageSpec": {}})
        self.container.activate.assert_not_called()

    def test_unknown_cloud_operation_does_not_race_or_claim_a_rollback(self):
        self.container.deploy.side_effect = OperationUncertain("operation still pending")
        with self.assertRaisesRegex(OperationUncertain, "operation still pending"):
            release(self.container, self.commit, self.image, {"imageSpec": {}})
        self.container.activate.assert_not_called()
        self.container.verify.assert_not_called()

    def test_manual_rollback_verifies_revision(self):
        self.container.revisions.return_value = iter([
            {"id": "new", "status": "ACTIVE"},
            {"id": "old", "status": "OBSOLETE"},
        ])
        rollback(self.container, "old")
        self.container.activate.assert_called_once_with("old")
        self.container.verify.assert_called_once_with("old", require_site=False)

    def test_manual_rollback_refuses_revision_from_other_container(self):
        with self.assertRaisesRegex(ReleaseError, "not available"):
            rollback(self.container, "foreign")
        self.container.activate.assert_not_called()


class OperationTests(unittest.TestCase):
    def setUp(self):
        with patch("release.request_json", return_value={"url": "https://staging.example.invalid/", "folderId": "folder"}):
            self.container = Container("token", "container", "folder")

    @patch("release.sleep")
    @patch("release.request_json", side_effect=[RequestError("transient"), {"done": True, "response": {"id": "new"}}])
    def test_wait_recovers_from_temporary_polling_error(self, fetch, sleep):
        result = self.container.wait({"id": "operation", "done": False})
        self.assertEqual(result["id"], "new")
        self.assertEqual(fetch.call_count, 2)

    @patch("release.monotonic", side_effect=[0, 241])
    def test_wait_reports_operation_id_on_timeout(self, now):
        with self.assertRaisesRegex(OperationUncertain, "operation not confirmed"):
            self.container.wait({"id": "operation", "done": False})

    @patch("release.deploy_revision", return_value="new")
    def test_deploy_uses_the_cloud_cli(self, deploy):
        self.assertEqual(self.container.deploy({"imageSpec": {"imageUrl": "image"}}), "new")
        self.assertEqual(deploy.call_args.args[1], "token")


class DeployCliTests(unittest.TestCase):
    payload = {
        "containerId": "container",
        "description": "git:abc;config:def",
        "resources": {"cores": "1", "memory": str(1024**3), "coreFraction": "100"},
        "executionTimeout": "30s",
        "concurrency": "8",
        "serviceAccountId": "runtime",
        "connectivity": {"networkId": "network"},
        "scalingPolicy": {"zoneInstancesLimit": "2"},
        "logOptions": {"folderId": "folder"},
        "imageSpec": {"imageUrl": "cr.yandex/registry/backend@sha256:" + "b" * 64,
                      "environment": {"DEMO_MODE": "false", "CORS_ORIGINS": ""}},
        "secrets": [{"id": "secret", "versionId": "version", "key": "DATABASE_URL",
                     "environmentVariable": "DATABASE_URL"}],
    }

    @patch("release.subprocess.run")
    def test_cli_gets_secrets_resources_and_token(self, run):
        run.return_value = Mock(returncode=0, stdout='{"id": "revision"}', stderr="")
        self.assertEqual(deploy_revision(self.payload, "token"), "revision")
        args = run.call_args.args[0]
        self.assertEqual(args[args.index("--memory") + 1], "1024MB")
        self.assertIn("id=secret,version-id=version,key=DATABASE_URL,environment-variable=DATABASE_URL", args)
        self.assertIn("DEMO_MODE=false", args)
        self.assertIn("CORS_ORIGINS=", args)
        self.assertEqual(run.call_args.kwargs["env"]["YC_IAM_TOKEN"], "token")

    @patch("release.subprocess.run")
    def test_cli_failure_is_reported(self, run):
        run.return_value = Mock(returncode=1, stdout="", stderr="ERROR: Resource exhausted\n")
        with self.assertRaisesRegex(ReleaseError, "Resource exhausted"):
            deploy_revision(self.payload, "token")

    @patch("release.request_json")
    @patch("release.subprocess.run")
    def test_permission_denied_falls_back_to_lockbox_values(self, run, request_json):
        denied = Mock(returncode=1, stdout="", stderr=(
            "ERROR: rpc error: code = PermissionDenied desc = Permission denied\n"))
        deployed = Mock(returncode=0, stdout='{"id": "revision"}', stderr="")
        run.side_effect = [denied, deployed]
        request_json.return_value = {"entries": [
            {"key": "DATABASE_URL", "textValue": "postgresql://u:p@db/x"}]}
        self.assertEqual(deploy_revision(self.payload, "token"), "revision")
        self.assertEqual(run.call_count, 2)
        retried = run.call_args_list[1].args[0]
        self.assertIn("--environment", retried)
        self.assertIn("DATABASE_URL=postgresql://u:p@db/x", retried)
        self.assertNotIn("--secret", retried)
        request_json.assert_called_once()

    @patch("release.subprocess.run")
    def test_cli_failure_keeps_the_rpc_message(self, run):
        run.return_value = Mock(returncode=1, stdout="", stderr=(
            "ERROR: execute command: run command: x-request-id = 1 rpc error: code = NotFound "
            "desc = Image not found: cr.yandex/x\n\nUse x-request-id for investigation\n"))
        with self.assertRaisesRegex(ReleaseError, "^Yandex Cloud CLI could not deploy the revision: "
                                                 "Image not found: cr.yandex/x$"):
            deploy_revision(self.payload, "token")

    @patch("release.subprocess.run")
    def test_cli_does_not_forward_a_stale_token_variable(self, run):
        run.return_value = Mock(returncode=0, stdout='{"id": "revision"}', stderr="")
        with patch.dict("os.environ", {"YC_TOKEN": "stale"}):
            deploy_revision(self.payload, "token")
        self.assertEqual(run.call_args.kwargs["env"]["YC_IAM_TOKEN"], "token")
        self.assertNotIn("YC_TOKEN", run.call_args.kwargs["env"])

    @patch("release.subprocess.run", side_effect=FileNotFoundError())
    def test_missing_cli_has_an_actionable_error(self, run):
        with self.assertRaisesRegex(ReleaseError, "Install the Yandex Cloud CLI"):
            deploy_revision(self.payload, "token")


class SiteTests(unittest.TestCase):
    url = "https://staging.example.invalid"
    page = b'<div id="root"></div><script src="/assets/app-test.js"></script><link href="/assets/app-test.css">'

    @staticmethod
    def response(mime, body):
        result = BytesIO(body)
        result.status = 200
        result.headers = Message()
        result.headers["Content-Type"] = mime
        return result

    @patch("release.urlopen")
    def test_site_loads_html_and_both_assets(self, open_url):
        open_url.side_effect = [self.response("text/html", self.page),
                                self.response("text/javascript", b"export {};"), self.response("text/css", b"body {}")]
        self.assertTrue(site_ready(self.url))
        self.assertEqual([call.args[0] for call in open_url.call_args_list],
                         [self.url + path for path in ("/", "/assets/app-test.js", "/assets/app-test.css")])

    @patch("release.urlopen")
    def test_html_fallback_is_not_a_valid_asset(self, open_url):
        open_url.side_effect = [self.response("text/html", self.page), self.response("text/html", self.page)]
        self.assertFalse(site_ready(self.url))


class DockerTests(unittest.TestCase):
    @patch("release.subprocess.run", return_value=Mock(stdout="npipe:////./pipe/dockerDesktopLinuxEngine\n"))
    def test_docker_desktop_plugins_and_context_are_preserved_without_credentials(self, run):
        with TemporaryDirectory() as source, TemporaryDirectory() as target:
            Path(source, "config.json").write_text(
                '{"credsStore":"desktop","cliPluginsExtraDirs":["extras"],"auths":{"other-registry":{}}}',
                encoding="utf-8",
            )
            with patch.dict("os.environ", {"DOCKER_CONFIG": source, "DOCKER_CONTEXT": "desktop-linux"}):
                env = docker_environment(target)
            isolated = Path(target, "config.json").read_text(encoding="utf-8")
            self.assertEqual(env["DOCKER_HOST"], "npipe:////./pipe/dockerDesktopLinuxEngine")
            self.assertNotIn("DOCKER_CONTEXT", env)
            self.assertEqual(env["DOCKER_CONFIG"], target)
            self.assertIn("cli-plugins", isolated)
            self.assertIn("extras", isolated)
            self.assertNotIn("other-registry", isolated)
            self.assertNotIn("credsStore", isolated)
