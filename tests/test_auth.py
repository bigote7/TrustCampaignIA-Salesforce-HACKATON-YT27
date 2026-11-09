import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from trustcampaign.core.auth import (  # noqa: E402
    TokenError,
    create_token,
    decode_token,
    jwt_secret,
)
from trustcampaign.infra.wiring import configure  # noqa: E402
from trustcampaign.interfaces.auth_routes import create_app  # noqa: E402

_EMAIL = "admin@acme.test"
_PASSWORD = "correct-horse"


class AuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.previous = os.environ.get("TRUSTCAMPAIGN_HOME")
        os.environ["TRUSTCAMPAIGN_HOME"] = self.tmp.name
        os.environ["CRM_PROVIDER"] = "sqlite"
        os.environ["LLM_PROVIDER"] = "fake"
        os.environ["JWT_SECRET"] = "test-jwt-secret-not-for-production-use"
        os.environ["TRUSTCAMPAIGN_TEST"] = "1"
        configure()
        self.client = TestClient(create_app())

    def tearDown(self) -> None:
        if self.previous is None:
            os.environ.pop("TRUSTCAMPAIGN_HOME", None)
        else:
            os.environ["TRUSTCAMPAIGN_HOME"] = self.previous
        self.tmp.cleanup()

    def _register(self):
        return self.client.post(
            "/auth/register",
            json={
                "email": _EMAIL,
                "password": _PASSWORD,
                "tenant_name": "Acme",
            },
        )

    def test_login_correct(self) -> None:
        created = self._register()
        self.assertEqual(created.status_code, 200, created.text)
        self.assertEqual(created.json()["role"], "admin")
        self.assertTrue(created.json()["tenant_id"])
        response = self.client.post(
            "/auth/login",
            json={"email": _EMAIL, "password": _PASSWORD},
        )
        self.assertEqual(response.status_code, 200, response.text)
        token = response.json()["access_token"]
        self.assertEqual(response.json()["tenant_name"], "Acme")
        claims = decode_token(token)
        self.assertEqual(claims["user_id"], created.json()["user_id"])
        self.assertEqual(claims["tenant_id"], created.json()["tenant_id"])
        self.assertEqual(claims["role"], "admin")
        self.assertGreater(claims["exp"], 0)

    def test_login_wrong_password(self) -> None:
        self._register()
        response = self.client.post(
            "/auth/login",
            json={"email": _EMAIL, "password": "mauvais-mot-de-passe"},
        )
        self.assertEqual(response.status_code, 401)
        self.assertNotIn("access_token", response.json())

    def test_expired_token(self) -> None:
        token = create_token("user-1", "tenant-1", "admin", ttl_seconds=-60)
        with self.assertRaises(TokenError) as caught:
            decode_token(token)
        self.assertIn("expiré", str(caught.exception).casefold())

    def test_forged_token(self) -> None:
        forged = create_token("user-1", "tenant-1", "admin", secret="autre-secret-not-for-production-use")
        with self.assertRaises(TokenError) as caught:
            decode_token(forged, secret=jwt_secret())
        self.assertIn("invalide", str(caught.exception).casefold())


if __name__ == "__main__":
    unittest.main()
