import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from trustcampaign.infra.wiring import configure  # noqa: E402
from trustcampaign.interfaces.api import create_app  # noqa: E402

_SAFE = {
    "brief": "Proposer un guide pratique, ton pédagogique, sans promesse chiffrée.",
    "segment": "Clients fidèles",
    "channel": "email",
    "compose": True,
}


class DraftsApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.previous = os.environ.get("TRUSTCAMPAIGN_HOME")
        os.environ["TRUSTCAMPAIGN_HOME"] = self.tmp.name
        os.environ["LLM_PROVIDER"] = "fake"
        os.environ["CRM_PROVIDER"] = "sqlite"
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

    def _auth(self, email: str, tenant_name: str) -> tuple[dict, dict]:
        created = self.client.post(
            "/auth/register",
            json={"email": email, "password": "s3cret-ok", "tenant_name": tenant_name},
        )
        self.assertEqual(created.status_code, 200, created.text)
        login = self.client.post("/auth/login", json={"email": email, "password": "s3cret-ok"})
        self.assertEqual(login.status_code, 200, login.text)
        return created.json(), {"Authorization": f"Bearer {login.json()['access_token']}"}

    def _member(self, admin_headers: dict, email: str) -> dict:
        created = self.client.post(
            "/v1/users",
            headers=admin_headers,
            json={"email": email, "password": "s3cret-ok", "role": "member"},
        )
        self.assertEqual(created.status_code, 200, created.text)
        login = self.client.post("/auth/login", json={"email": email, "password": "s3cret-ok"})
        self.assertEqual(login.status_code, 200, login.text)
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    def test_list_requires_token(self) -> None:
        self.assertEqual(self.client.get("/campaigns/drafts").status_code, 401)

    def test_detail_requires_token(self) -> None:
        self.assertEqual(self.client.get("/campaigns/drafts/abc").status_code, 401)

    def test_list_rejects_member(self) -> None:
        _, admin = self._auth("admin@drafts.test", "Drafts")
        member = self._member(admin, "member@drafts.test")
        response = self.client.get("/campaigns/drafts", headers=member)
        self.assertEqual(response.status_code, 403, response.text)

    def test_detail_rejects_member(self) -> None:
        _, admin = self._auth("admin2@drafts.test", "Drafts2")
        member = self._member(admin, "member2@drafts.test")
        response = self.client.get("/campaigns/drafts/xyz", headers=member)
        self.assertEqual(response.status_code, 403, response.text)

    def test_invalid_status_returns_400(self) -> None:
        _, headers = self._auth("status@drafts.test", "Status")
        response = self.client.get("/campaigns/drafts?status=approved", headers=headers)
        self.assertEqual(response.status_code, 400, response.text)

    def test_list_ready_and_tenant_isolation(self) -> None:
        alpha, headers_a = self._auth("a@drafts.test", "Alpha")
        beta, headers_b = self._auth("b@drafts.test", "Beta")
        first = self.client.post("/campaigns/preview", headers=headers_a, json=_SAFE)
        self.assertEqual(first.status_code, 200, first.text)
        draft_id = first.json()["draft_id"]
        ready = self.client.post(
            "/campaigns/preview",
            headers=headers_a,
            json={**_SAFE, "draft_id": draft_id, "compose": False, "status": "ready"},
        )
        self.assertEqual(ready.status_code, 200, ready.text)

        listed_a = self.client.get("/campaigns/drafts?status=ready", headers=headers_a)
        self.assertEqual(listed_a.status_code, 200, listed_a.text)
        drafts_a = listed_a.json()["drafts"]
        self.assertTrue(any(item["id"] == draft_id for item in drafts_a))
        row = next(item for item in drafts_a if item["id"] == draft_id)
        self.assertNotIn("payload", row)
        self.assertNotIn("brief", row)
        self.assertIn("subject", row)
        self.assertEqual(row["author_email"], "a@drafts.test")
        self.assertEqual(row["status"], "ready")

        listed_b = self.client.get("/campaigns/drafts?status=ready", headers=headers_b)
        self.assertEqual(listed_b.status_code, 200, listed_b.text)
        self.assertFalse(any(item["id"] == draft_id for item in listed_b.json()["drafts"]))

        detail_a = self.client.get(f"/campaigns/drafts/{draft_id}", headers=headers_a)
        self.assertEqual(detail_a.status_code, 200, detail_a.text)
        self.assertEqual(detail_a.json()["id"], draft_id)
        self.assertIn("brief", detail_a.json())

        detail_b = self.client.get(f"/campaigns/drafts/{draft_id}", headers=headers_b)
        self.assertEqual(detail_b.status_code, 404, detail_b.text)

        # Les routes GET ne permettent aucune écriture.
        self.assertEqual(
            self.client.post("/campaigns/drafts", headers=headers_a, json={}).status_code,
            405,
        )
        self.assertEqual(
            self.client.put(f"/campaigns/drafts/{draft_id}", headers=headers_a, json={}).status_code,
            405,
        )
        self.assertEqual(
            self.client.delete(f"/campaigns/drafts/{draft_id}", headers=headers_a).status_code,
            405,
        )
        self.assertEqual(alpha["tenant_id"] != beta["tenant_id"], True)


if __name__ == "__main__":
    unittest.main()
