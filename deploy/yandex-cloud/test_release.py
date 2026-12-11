import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from release import Container, OperationUncertain, ReleaseError, RequestError, docker_environment, release, rollback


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
        self.container.verify.assert_called_once_with("new")

        self.container.reset_mock()
        self.container.revisions.return_value = iter([
            {"id": "new", "status": "ACTIVE", "description": payload["description"]},
        ])
        release(self.container, self.commit, self.image, {"imageSpec": {}})
        self.container.deploy.assert_not_called()
        self.container.activate.assert_not_called()
        self.container.verify.assert_called_once_with("new")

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
        self.container.verify.assert_called_once_with("old")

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

    @patch("release.request_json", side_effect=RequestError("connection lost"))
    def test_deploy_transport_error_does_not_confirm_that_request_was_rejected(self, fetch):
        with self.assertRaisesRegex(OperationUncertain, "operation may have been accepted"):
            self.container.deploy({})

    @patch("release.request_json", return_value={"id": "operation", "done": True, "response": {"id": "new"}})
    def test_deploy_reads_revision_id_from_operation_response(self, fetch):
        self.assertEqual(self.container.deploy({}), "new")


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
