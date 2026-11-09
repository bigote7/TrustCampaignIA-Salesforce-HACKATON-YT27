import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from trustcampaign.core.auth import verify_password  # noqa: E402
from trustcampaign.infra.store import DEFAULT_TENANT, Database  # noqa: E402
from trustcampaign.infra.wiring import configure  # noqa: E402


class UserStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.previous = os.environ.get("TRUSTCAMPAIGN_HOME")
        os.environ["TRUSTCAMPAIGN_HOME"] = self.tmp.name
        os.environ["CRM_PROVIDER"] = "sqlite"
        os.environ["LLM_PROVIDER"] = "fake"
        configure()
        self.db = Database()
        self.db.init()

    def tearDown(self) -> None:
        if self.previous is None:
            os.environ.pop("TRUSTCAMPAIGN_HOME", None)
        else:
            os.environ["TRUSTCAMPAIGN_HOME"] = self.previous
        self.tmp.cleanup()

    def test_create_user(self) -> None:
        created = self.db.create_user(
            DEFAULT_TENANT,
            "admin@demo.test",
            "s3cret-demo",
            role="admin",
        )
        fetched = self.db.get_user_by_email("admin@demo.test")
        listed = self.db.list_users(DEFAULT_TENANT)
        self.assertEqual(created["email"], "admin@demo.test")
        self.assertEqual(created["tenant_id"], DEFAULT_TENANT)
        self.assertEqual(created["role"], "admin")
        self.assertEqual(fetched["id"], created["id"])
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["email"], "admin@demo.test")
        self.assertNotIn("password", created)
        self.assertNotEqual(created["password_hash"], "s3cret-demo")

    def test_email_is_unique(self) -> None:
        self.db.create_user(DEFAULT_TENANT, "same@demo.test", "first-pass")
        with self.assertRaises(ValueError):
            self.db.create_user(DEFAULT_TENANT, "same@demo.test", "other-pass")
        with self.assertRaises(ValueError):
            self.db.create_user("alpha", "SAME@demo.test", "other-pass")
        self.assertEqual(len(self.db.list_users(DEFAULT_TENANT)), 1)
        self.assertEqual(self.db.list_users("alpha"), [])

    def test_password_is_hashed_and_verified(self) -> None:
        plaintext = "jamais-en-clair"
        user = self.db.create_user(DEFAULT_TENANT, "member@demo.test", plaintext)
        self.assertFalse(plaintext in user["password_hash"])
        self.assertTrue(user["password_hash"].startswith("$2"))
        self.assertTrue(verify_password(plaintext, user["password_hash"]))
        self.assertFalse(verify_password("mauvais-mot-de-passe", user["password_hash"]))
        stored = self.db.get_user_by_email("member@demo.test")
        self.assertNotEqual(stored["password_hash"], plaintext)
        self.assertTrue(verify_password(plaintext, stored["password_hash"]))


if __name__ == "__main__":
    unittest.main()
