import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from trustcampaign.infra.store import Database  # noqa: E402
from trustcampaign.infra.wiring import configure  # noqa: E402
from trustcampaign.interfaces.api import create_app  # noqa: E402

_GENERATE = {
    "brief": "Proposer un guide pratique, ton pédagogique, sans promesse chiffrée.",
    "segment": "Clients fidèles",
    "channel": "email",
}


class RoleGateTests(unittest.TestCase):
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
        registered = self.client.post(
            "/auth/register",
            json={"email": "admin@acme.test", "password": "s3cret-ok", "tenant_name": "Acme"},
        )
        self.assertEqual(registered.status_code, 200, registered.text)
        self.tenant_id = registered.json()["tenant_id"]
        Database().create_user(self.tenant_id, "member@acme.test", "s3cret-ok", role="member")
        self.admin = self._login("admin@acme.test")
        self.member = self._login("member@acme.test")

    def tearDown(self) -> None:
        if self.previous is None:
            os.environ.pop("TRUSTCAMPAIGN_HOME", None)
        else:
            os.environ["TRUSTCAMPAIGN_HOME"] = self.previous
        self.tmp.cleanup()

    def _login(self, email: str) -> dict:
        response = self.client.post("/auth/login", json={"email": email, "password": "s3cret-ok"})
        self.assertEqual(response.status_code, 200, response.text)
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def _assert_gate(self, method: str, path: str, *, admin_ok: int = 200, **kwargs) -> None:
        no_token = getattr(self.client, method.lower())(path, **kwargs)
        self.assertEqual(no_token.status_code, 401, path)
        member = getattr(self.client, method.lower())(path, headers=self.member, **kwargs)
        self.assertEqual(member.status_code, 403, path)
        admin = getattr(self.client, method.lower())(path, headers=self.admin, **kwargs)
        self.assertEqual(admin.status_code, admin_ok, admin.text)

    def test_demo_load_is_admin_only(self) -> None:
        self._assert_gate("post", "/demo/load")

    def test_import_upload_is_admin_only(self) -> None:
        files = {"file": ("ok.csv", b"email,nom\nada@acme.test,Ada\n", "text/csv")}
        self._assert_gate("post", "/imports", files=files, data={"consent_confirmed": "oui"})

    def test_campaign_generate_is_admin_only(self) -> None:
        self._assert_gate("post", "/v1/campaigns/generate", json=_GENERATE)

    def test_campaign_preview_is_admin_only(self) -> None:
        self._assert_gate("post", "/campaigns/preview", json={**_GENERATE, "compose": False})

    def test_invoke_generate_campaign_is_admin_only(self) -> None:
        self._assert_gate(
            "post",
            "/v1/agentforce/invoke",
            json={"action": "generate_campaign", "input": _GENERATE, "role": "admin"},
        )

    def test_invoke_run_targeted_campaign_is_admin_only(self) -> None:
        no_token = self.client.post(
            "/v1/agentforce/invoke",
            json={"action": "run_targeted_campaign", "input": {}},
        )
        self.assertEqual(no_token.status_code, 401)
        member = self.client.post(
            "/v1/agentforce/invoke",
            headers=self.member,
            json={"action": "run_targeted_campaign", "input": {}},
        )
        self.assertEqual(member.status_code, 403)
        admin = self.client.post(
            "/v1/agentforce/invoke",
            headers=self.admin,
            json={"action": "run_targeted_campaign", "input": {}},
        )
        self.assertEqual(admin.status_code, 200, admin.text)
        self.assertIn("target", admin.json())

    def test_user_management_is_admin_only(self) -> None:
        self._assert_gate("get", "/v1/users")
        self._assert_gate(
            "post",
            "/v1/users",
            json={"email": "second@acme.test", "password": "s3cret-ok", "role": "member"},
        )
        listed = self.client.get("/v1/users", headers=self.admin)
        emails = {item["email"] for item in listed.json()["users"]}
        self.assertIn("second@acme.test", emails)
        self.assertTrue(all("password_hash" not in item for item in listed.json()["users"]))

    def test_member_can_read_contacts_history_scan_and_imports(self) -> None:
        self.assertEqual(self.client.get("/dashboard", headers=self.member).status_code, 200)
        self.assertEqual(self.client.get("/v1/contacts", headers=self.member).status_code, 200)
        self.assertEqual(self.client.get("/v1/analytics/campaigns", headers=self.member).status_code, 200)
        self.assertEqual(self.client.get("/v1/agentforce/catalog", headers=self.member).status_code, 200)
        scan = self.client.post(
            "/v1/security/scan",
            headers=self.member,
            json={"text": "Proposer un guide pratique."},
        )
        self.assertEqual(scan.status_code, 200)
        performance = self.client.post(
            "/v1/agentforce/invoke",
            headers=self.member,
            json={"action": "campaign_performance", "input": {}},
        )
        self.assertEqual(performance.status_code, 200)
        self.assertEqual(self.client.get("/imports", headers=self.member).status_code, 200)
        export = self.client.post("/v1/analytics/export", headers=self.member)
        self.assertEqual(export.status_code, 200)

    def test_member_cannot_spoof_admin_role_in_body(self) -> None:
        response = self.client.post(
            "/v1/campaigns/generate",
            headers=self.member,
            json={**_GENERATE, "role": "admin", "tenant_id": self.tenant_id},
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
