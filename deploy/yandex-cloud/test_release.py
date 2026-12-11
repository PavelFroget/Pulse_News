import unittest
from unittest.mock import Mock

from release import ReleaseError, release, rollback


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
