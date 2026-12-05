import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from trustcampaign.core.targeting import (  # noqa: E402
    BADGE_ESTIMATION,
    BADGE_KAGGLE,
    BADGE_TENANT,
    MIN_LABELED,
)
from trustcampaign.infra.store import Database  # noqa: E402
from trustcampaign.infra.wiring import configure  # noqa: E402
from trustcampaign.interfaces.api import create_app  # noqa: E402


class DemoOnboardingTests(unittest.TestCase):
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

    def test_demo_load_is_isolated_and_idempotent(self) -> None:
        alpha, headers_a = self._auth("alice@demo.test", "Alpha")
        beta, headers_b = self._auth("bob@demo.test", "Beta")
        first = self.client.post("/demo/load", headers=headers_a)
        self.assertEqual(first.status_code, 200, first.text)
        body = first.json()
        self.assertEqual(body["demo_contacts"], 16)
        self.assertEqual(body["demo_campaigns"], 8)
        self.assertEqual(body["contacts"], 16)
        self.assertEqual(body["campaigns"], 8)
        self.assertFalse(body["already_loaded"])

        empty_b = self.client.get("/v1/contacts", headers=headers_b)
        self.assertEqual(empty_b.json()["contacts"], [])
        dash_b = self.client.get("/dashboard", headers=headers_b).json()
        self.assertTrue(dash_b["is_empty"])
        self.assertEqual(dash_b["contacts_count"], 0)

        second = self.client.post("/demo/load", headers=headers_a)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertTrue(second.json()["already_loaded"])
        self.assertEqual(second.json()["contacts"], 16)
        self.assertEqual(second.json()["campaigns"], 8)

        loaded_b = self.client.post("/demo/load", headers=headers_b)
        self.assertEqual(loaded_b.status_code, 200, loaded_b.text)
        self.assertFalse(loaded_b.json()["already_loaded"])

        contacts_a = self.client.get("/v1/contacts", headers=headers_a).json()["contacts"]
        contacts_b = self.client.get("/v1/contacts", headers=headers_b).json()["contacts"]
        self.assertEqual(len(contacts_a), 16)
        self.assertEqual(len(contacts_b), 16)
        self.assertTrue(all(item["tenant_id"] == alpha["tenant_id"] for item in contacts_a))
        self.assertTrue(all(item["tenant_id"] == beta["tenant_id"] for item in contacts_b))
        self.assertTrue(all(item["marketing_consent"] for item in contacts_a))
        self.assertTrue(all(item["marketing_consent"] for item in contacts_b))

        Database().save_contact(
            alpha["tenant_id"],
            contact_id="C-001",
            full_name="Ada Alpha",
            email="amina.diop@example.com",
            segment="Prospects chauds",
            marketing_consent=1,
        )
        renamed_a = self.client.get("/v1/contacts/C-001", headers=headers_a).json()
        still_b = self.client.get("/v1/contacts/C-001", headers=headers_b).json()
        self.assertEqual(renamed_a["full_name"], "Ada Alpha")
        self.assertEqual(still_b["full_name"], "Amina Diop")

        spoof = self.client.get("/v1/contacts", headers=headers_a, params={"tenant_id": beta["tenant_id"]})
        self.assertEqual(len(spoof.json()["contacts"]), 16)
        self.assertTrue(all(item["tenant_id"] == alpha["tenant_id"] for item in spoof.json()["contacts"]))

        findings_a = Database().findings(alpha["tenant_id"])
        self.client.post("/demo/load", headers=headers_a)
        self.assertEqual(len(Database().findings(alpha["tenant_id"])), len(findings_a))

        actions = Database().logged_actions(alpha["tenant_id"])
        names = []
        for row in actions:
            try:
                parsed = json.loads(row["action"])
                names.append(parsed.get("name"))
            except (TypeError, ValueError):
                names.append(row["action"])
        self.assertEqual(names.count("demo_load_attestation"), 1)

    def test_model_badge_for_demo_estimation_and_tenant(self) -> None:
        _, headers = self._auth("ops@badge.test", "Badge")
        empty = self.client.get("/dashboard", headers=headers).json()
        self.assertEqual(empty["targeting"]["badge"], "estimation")
        self.assertEqual(empty["targeting"]["badge_label"], BADGE_ESTIMATION)

        self.client.post("/demo/load", headers=headers)
        after_demo = self.client.get("/dashboard", headers=headers).json()
        self.assertFalse(after_demo["is_empty"])
        self.assertEqual(after_demo["targeting"]["badge"], "estimation")
        self.assertEqual(after_demo["targeting"]["labeled_count"], 0)

        created = self.client.post(
            "/auth/register",
            json={"email": "kaggle@badge.test", "password": "s3cret-ok", "tenant_name": "Other"},
        )
        Database().create_user("demo", "admin@kaggle.test", "s3cret-ok", role="admin")
        login = self.client.post(
            "/auth/login",
            json={"email": "admin@kaggle.test", "password": "s3cret-ok"},
        )
        self.assertEqual(login.status_code, 200, login.text)
        kaggle = self.client.get(
            "/dashboard",
            headers={"Authorization": f"Bearer {login.json()['access_token']}"},
        ).json()
        self.assertEqual(kaggle["targeting"]["badge"], "kaggle")
        self.assertEqual(kaggle["targeting"]["badge_label"], BADGE_KAGGLE)
        self.assertEqual(created.status_code, 200)

        tenant_id = self.client.post(
            "/auth/register",
            json={"email": "model@badge.test", "password": "s3cret-ok", "tenant_name": "Modele"},
        ).json()["tenant_id"]
        login_m = self.client.post(
            "/auth/login",
            json={"email": "model@badge.test", "password": "s3cret-ok"},
        )
        headers_m = {"Authorization": f"Bearer {login_m.json()['access_token']}"}
        for index in range(MIN_LABELED):
            Database().save_contact(
                tenant_id,
                contact_id=f"L-{index}",
                full_name=f"Label {index}",
                email=f"label{index}@modele.test",
                segment="Clients fidèles",
                marketing_consent=1,
                a_repondu=1,
            )
        modeled = self.client.get("/dashboard", headers=headers_m).json()
        self.assertEqual(modeled["targeting"]["badge"], "tenant")
        self.assertEqual(modeled["targeting"]["badge_label"], BADGE_TENANT)
        self.assertGreaterEqual(modeled["targeting"]["labeled_count"], MIN_LABELED)


if __name__ == "__main__":
    unittest.main()
