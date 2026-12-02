import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from trustcampaign.infra.wiring import configure  # noqa: E402
from trustcampaign.interfaces.api import create_app  # noqa: E402

_WEB = Path(__file__).resolve().parents[1] / "web"
_SAFE = (
    "Proposer un guide pratique pour aider les clients fidèles à mieux utiliser "
    "le tableau de bord, ton pédagogique, sans promesse chiffrée."
)


class CampaignFlowTests(unittest.TestCase):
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

    def _auth(self) -> dict:
        created = self.client.post(
            "/auth/register",
            json={"email": "flow@demo.test", "password": "s3cret-ok", "tenant_name": "Flow"},
        )
        self.assertEqual(created.status_code, 200, created.text)
        login = self.client.post("/auth/login", json={"email": "flow@demo.test", "password": "s3cret-ok"})
        self.assertEqual(login.status_code, 200, login.text)
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    def test_pick_step_skips_import_when_contacts_exist(self) -> None:
        js = (_WEB / "js" / "views" / "flow.js").read_text(encoding="utf-8")
        self.assertIn("export function pickStep", js)
        self.assertIn('if (contacts <= 0) return "contacts"', js)
        self.assertIn('if (selected <= 0) return "cibler"', js)
        self.assertIn('return "valider"', js)
        self.assertIn("export function goToStep", js)
        headers = self._auth()
        empty = self.client.get("/dashboard", headers=headers)
        self.assertEqual(empty.status_code, 200, empty.text)
        self.assertEqual(empty.json()["contacts_count"], 0)
        loaded = self.client.post("/demo/load", headers=headers)
        self.assertEqual(loaded.status_code, 200, loaded.text)
        dash = self.client.get("/dashboard", headers=headers)
        self.assertGreater(dash.json()["contacts_count"], 0)
        self.assertEqual(dash.json()["targeting"]["selected_count"], 0)

    def test_targeting_then_preview_is_ready_to_validate(self) -> None:
        headers = self._auth()
        self.assertEqual(self.client.post("/demo/load", headers=headers).status_code, 200)
        run = self.client.post(
            "/v1/agentforce/invoke",
            headers=headers,
            json={"action": "run_targeted_campaign", "input": {}},
        )
        self.assertEqual(run.status_code, 200, run.text)
        target = run.json()["target"]
        self.assertGreater(target["selected_count"], 0)
        preview = self.client.post(
            "/campaigns/preview",
            headers=headers,
            json={
                "brief": _SAFE,
                "segment": target["dominant_segment"],
                "channel": "email",
                "compose": True,
            },
        )
        self.assertEqual(preview.status_code, 200, preview.text)
        body = preview.json()
        self.assertEqual(body["verdict"]["headline"], "Prêt à valider")
        self.assertGreaterEqual(body["audience"]["selected_count"], 1)
        self.assertEqual([item["id"] for item in body["steps"]], ["brief", "filter", "audience", "copy", "verdict"])


if __name__ == "__main__":
    unittest.main()
