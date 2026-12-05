import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from trustcampaign.infra.store import Database  # noqa: E402
from trustcampaign.infra.wiring import configure  # noqa: E402
from trustcampaign.interfaces.api import create_app  # noqa: E402

_NOW = datetime.now(timezone.utc).replace(microsecond=0)
_RECENT = _NOW.isoformat()
_OLD = (_NOW - timedelta(days=45)).isoformat()


class DashboardApiTests(unittest.TestCase):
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

    def test_dashboard_requires_auth(self) -> None:
        self.assertEqual(self.client.get("/dashboard").status_code, 401)

    def test_empty_tenant_returns_zeroed_payload(self) -> None:
        _, headers = self._auth("empty@dash.test", "Vide")
        response = self.client.get("/dashboard", headers=headers)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["contacts_count"], 0)
        self.assertTrue(body["is_empty"])
        self.assertEqual(body["targeting"]["badge"], "estimation")
        self.assertEqual(body["targeting"]["badge_label"], "Estimation, modèle de démonstration")
        self.assertEqual(body["prepared_sends"], 0)
        self.assertEqual(body["delivered"], 0)
        self.assertEqual(body["opens"], 0)
        self.assertEqual(body["clicks"], 0)
        self.assertEqual(body["imports_recent"], [])
        self.assertEqual(body["campaigns_by_status"], {"approved": 0, "needs_review": 0, "blocked": 0})
        self.assertIsNone(body["response"]["predicted"])
        self.assertIsNone(body["response"]["observed"])
        self.assertEqual(body["response"]["labeled_contacts"], 0)
        self.assertEqual(body["security_alerts_30d"], [])
        self.assertEqual(body["targeting"]["selected_count"], 0)
        self.assertEqual(len(body["alerts_by_day"]), 30)
        self.assertTrue(all(item["count"] == 0 for item in body["alerts_by_day"]))
        self.assertEqual(body["activity"], [])
        self.assertEqual(body["alerts_by_kind"], {
            "injection": 0,
            "pii": 0,
            "promises": 0,
            "other": 0,
            "total": 0,
        })
        self.assertEqual(body["todo"]["items"], [])
        self.assertIn("Rien à traiter", body["todo"]["idle"])
        self.assertNotIn("todo_counts", body)
        self.assertFalse(body["engagement_is_sample"])
        self.assertFalse(body["observed_is_sample"])
        self.assertFalse(body["is_demo_workspace"])

    def test_dashboard_is_isolated_between_tenants(self) -> None:
        alpha, headers_a = self._auth("alice@dash.test", "Alpha")
        beta, headers_b = self._auth("bob@dash.test", "Beta")
        tenant_a = alpha["tenant_id"]
        tenant_b = beta["tenant_id"]
        database = Database()
        self._seed_alpha(database, tenant_a)
        database.save_contact(
            tenant_b,
            contact_id="C-B",
            full_name="Bob Beta",
            email="bob@beta.test",
            segment="Prospects chauds",
            marketing_consent=1,
            a_repondu=1,
        )
        database.save_campaign(
            tenant_b,
            campaign_id="TC-B",
            name="Campagne Beta",
            segment="Prospects chauds",
            channel="email",
            intent="nurture",
            status="needs_review",
            risk_score=20,
            subject="B",
            body="Corps {{UnsubscribeLink}}",
            cta="Lire",
            created_at=_RECENT,
            sends=3,
            findings=[
                {
                    "source": "brief",
                    "code": "tone.urgency",
                    "severity": "info",
                    "message": "Urgence Beta",
                }
            ],
        )
        database.save_targeting_run(
            tenant_b,
            {
                "audience": 99,
                "selected_count": 80,
                "hits": 40,
                "rate": 0.5,
                "base_rate": 0.2,
                "threshold": 0.4,
                "mix": {"Prospects chauds": 80},
                "source": "tenant-model",
            },
        )

        dash_a = self.client.get("/dashboard", headers=headers_a)
        dash_b = self.client.get("/dashboard", headers=headers_b)
        self.assertEqual(dash_a.status_code, 200, dash_a.text)
        self.assertEqual(dash_b.status_code, 200, dash_b.text)
        body_a = dash_a.json()
        body_b = dash_b.json()

        self.assertEqual(body_a["contacts_count"], 2)
        self.assertEqual(body_b["contacts_count"], 1)
        self.assertEqual(body_a["campaigns_by_status"], {"approved": 2, "needs_review": 0, "blocked": 1})
        self.assertEqual(body_b["campaigns_by_status"], {"approved": 0, "needs_review": 1, "blocked": 0})
        self.assertAlmostEqual(body_a["response"]["observed"], 0.5)
        self.assertEqual(body_a["response"]["labeled_contacts"], 2)
        self.assertAlmostEqual(body_a["response"]["predicted"], 0.4)
        self.assertEqual(body_a["targeting"]["selected_count"], 4)
        self.assertEqual(body_a["targeting"]["mix"], {"Clients fidèles": 3, "Prospects chauds": 1})
        self.assertEqual(body_b["targeting"]["selected_count"], 80)
        types_a = {item["type"]: item["count"] for item in body_a["security_alerts_30d"]}
        self.assertEqual(types_a.get("injection.instruction"), 1)
        self.assertEqual(types_a.get("policy.guaranteed_return"), 1)
        self.assertNotIn("tone.urgency", types_a)
        self.assertNotIn("policy.old", types_a)
        types_b = {item["type"] for item in body_b["security_alerts_30d"]}
        self.assertEqual(types_b, {"tone.urgency"})
        self.assertEqual(len(body_a["imports_recent"]), 1)
        self.assertEqual(body_a["imports_recent"][0]["filename"], "alpha.csv")
        self.assertFalse(any(item["filename"] == "alpha.csv" for item in body_b["imports_recent"]))
        names_a = {item["title"] for item in body_a["activity"] if item["kind"] == "campaign"}
        self.assertIn("Campagne Alpha", names_a)
        self.assertNotIn("Campagne Beta", names_a)
        self.assertLessEqual(len(body_a["activity"]), 5)
        ids_a = {item["id"] for item in body_a["todo"]["items"]}
        ids_b = {item["id"] for item in body_b["todo"]["items"]}
        self.assertNotIn("review", ids_a)
        self.assertIn("review", ids_b)
        self.assertIn("alerts", ids_a)
        self.assertEqual(body_a["alerts_by_kind"]["injection"], 1)
        self.assertEqual(body_a["alerts_by_kind"]["promises"], 1)
        self.assertEqual(body_b["alerts_by_kind"]["other"], 1)

        spoof = self.client.get("/dashboard", headers=headers_a, params={"tenant_id": tenant_b})
        self.assertEqual(spoof.json()["contacts_count"], 2)
        self.assertEqual(spoof.json()["targeting"]["selected_count"], 4)

    def _seed_alpha(self, database: Database, tenant_id: str) -> None:
        database.save_contact(
            tenant_id,
            contact_id="C-A1",
            full_name="Ada Alpha",
            email="ada@alpha.test",
            segment="Clients fidèles",
            marketing_consent=1,
            a_repondu=1,
        )
        database.save_contact(
            tenant_id,
            contact_id="C-A2",
            full_name="Abel Alpha",
            email="abel@alpha.test",
            segment="Prospects chauds",
            marketing_consent=1,
            a_repondu=0,
        )
        imported = database.create_import(tenant_id, filename="alpha.csv")
        database.update_import(
            tenant_id,
            imported["id"],
            status="done",
            rows_total=2,
            rows_ok=2,
            rows_rejected=0,
        )
        database.save_campaign(
            tenant_id,
            campaign_id="TC-A-OK",
            name="Campagne Alpha",
            segment="Clients fidèles",
            channel="email",
            intent="nurture",
            status="approved",
            risk_score=0,
            subject="A",
            body="Corps {{UnsubscribeLink}}",
            cta="Lire",
            created_at=_RECENT,
            sends=4,
            findings=[
                {
                    "source": "brief",
                    "code": "injection.instruction",
                    "severity": "critical",
                    "message": "Injection Alpha",
                }
            ],
        )
        database.save_campaign(
            tenant_id,
            campaign_id="TC-A-BLOCK",
            name="Campagne Alpha bloquée",
            segment="Clients fidèles",
            channel="email",
            intent="nurture",
            status="blocked",
            risk_score=90,
            subject="A",
            body="Corps {{UnsubscribeLink}}",
            cta="Lire",
            created_at=_RECENT,
            sends=0,
            findings=[
                {
                    "source": "output",
                    "code": "policy.guaranteed_return",
                    "severity": "critical",
                    "message": "Promesse Alpha",
                }
            ],
        )
        database.save_campaign(
            tenant_id,
            campaign_id="TC-A-OLD",
            name="Campagne ancienne",
            segment="Clients fidèles",
            channel="email",
            intent="nurture",
            status="approved",
            risk_score=5,
            subject="Old",
            body="Corps {{UnsubscribeLink}}",
            cta="Lire",
            created_at=_OLD,
            sends=1,
            findings=[
                {
                    "source": "brief",
                    "code": "policy.old",
                    "severity": "warning",
                    "message": "Trop ancienne",
                }
            ],
        )
        database.save_targeting_run(
            tenant_id,
            {
                "audience": 10,
                "selected_count": 4,
                "hits": 2,
                "rate": 0.4,
                "base_rate": 0.2,
                "threshold": 0.61,
                "mix": {"Clients fidèles": 3, "Prospects chauds": 1},
                "source": "tenant-model",
            },
        )


class DashboardSampleFlagTests(unittest.TestCase):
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

    def test_sample_flags_after_demo_load(self) -> None:
        _, headers = self._auth("demo@sample.test", "Demo")
        loaded = self.client.post("/demo/load", headers=headers)
        self.assertEqual(loaded.status_code, 200, loaded.text)
        body = self.client.get("/dashboard", headers=headers).json()
        self.assertTrue(body["engagement_is_sample"])
        self.assertTrue(body["is_demo_workspace"])
        self.assertFalse(body["observed_is_sample"])
        self.assertGreater(body["delivered"], 0)

    def test_sample_flags_absent_for_own_data(self) -> None:
        own, headers = self._auth("own@sample.test", "Propre")
        DashboardApiTests()._seed_alpha(Database(), own["tenant_id"])
        body = self.client.get("/dashboard", headers=headers).json()
        self.assertFalse(body["engagement_is_sample"])
        self.assertFalse(body["observed_is_sample"])
        self.assertFalse(body["is_demo_workspace"])

    def test_sample_flags_isolated_between_tenants(self) -> None:
        demo, headers_demo = self._auth("a@sample.test", "Alpha")
        own, headers_own = self._auth("b@sample.test", "Beta")
        self.assertEqual(self.client.post("/demo/load", headers=headers_demo).status_code, 200)
        DashboardApiTests()._seed_alpha(Database(), own["tenant_id"])
        body_demo = self.client.get("/dashboard", headers=headers_demo).json()
        body_own = self.client.get("/dashboard", headers=headers_own).json()
        self.assertTrue(body_demo["engagement_is_sample"])
        self.assertTrue(body_demo["is_demo_workspace"])
        self.assertFalse(body_own["engagement_is_sample"])
        self.assertFalse(body_own["is_demo_workspace"])
        spoof = self.client.get(
            "/dashboard",
            headers=headers_demo,
            params={"tenant_id": own["tenant_id"]},
        )
        self.assertTrue(spoof.json()["engagement_is_sample"])
        self.assertTrue(spoof.json()["is_demo_workspace"])

    def test_observed_is_sample_only_for_demo_labels(self) -> None:
        demo, headers = self._auth("obs@sample.test", "Observé")
        self.client.post("/demo/load", headers=headers)
        Database().save_contact(
            demo["tenant_id"],
            contact_id="C-001",
            full_name="Amina Diop",
            email="amina.diop@example.com",
            segment="Prospects chauds",
            marketing_consent=1,
            a_repondu=1,
        )
        labeled = self.client.get("/dashboard", headers=headers).json()
        self.assertTrue(labeled["observed_is_sample"])
        self.assertTrue(labeled["engagement_is_sample"])
        Database().save_contact(
            demo["tenant_id"],
            contact_id="C-OWN",
            full_name="Ada Propre",
            email="ada@propre.test",
            segment="Clients fidèles",
            marketing_consent=1,
            a_repondu=0,
        )
        mixed = self.client.get("/dashboard", headers=headers).json()
        self.assertFalse(mixed["observed_is_sample"])
        self.assertFalse(mixed["is_demo_workspace"])
        self.assertTrue(mixed["engagement_is_sample"])


if __name__ == "__main__":
    unittest.main()
