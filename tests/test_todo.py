import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from trustcampaign.core.dashboard import build_todo, sample_flags, summarize_alerts  # noqa: E402
from trustcampaign.infra.store import Database  # noqa: E402
from trustcampaign.infra.wiring import configure  # noqa: E402
from trustcampaign.interfaces.api import create_app  # noqa: E402


def _empty_counts(**overrides):
    counts = {
        "contacts_count": 0,
        "needs_review": 0,
        "imports_rejected": 0,
        "alerts_7d": 0,
        "ready_drafts": 0,
        "own_drafts": 0,
        "selected_count": 0,
    }
    counts.update(overrides)
    return counts


class TodoBuilderTests(unittest.TestCase):
    def test_empty_admin_suggests_demo(self) -> None:
        todo = build_todo(role="admin", **_empty_counts())
        self.assertEqual(todo["items"], [])
        self.assertIn("Rien à traiter", todo["idle"])
        self.assertIn("charger des données d'exemple", todo["idle"])

    def test_empty_member_suggests_import(self) -> None:
        todo = build_todo(role="member", **_empty_counts())
        self.assertEqual(todo["items"], [])
        self.assertIn("importer un CSV", todo["idle"])

    def test_admin_orders_by_priority(self) -> None:
        todo = build_todo(
            role="admin",
            **_empty_counts(
                contacts_count=10,
                needs_review=2,
                imports_rejected=1,
                alerts_7d=4,
                ready_drafts=3,
            ),
        )
        ids = [item["id"] for item in todo["items"]]
        self.assertEqual(ids, ["review", "rejects", "alerts", "ready"])
        self.assertIsNone(todo["idle"])
        self.assertEqual(todo["items"][0]["href"], "#/history")
        self.assertEqual(todo["items"][1]["href"], "#/campagne/contacts")
        self.assertEqual(todo["items"][2]["href"], "#/campagne/valider")
        self.assertEqual(todo["items"][3]["href"], "#/history")

    def test_member_only_sees_own_drafts(self) -> None:
        member = build_todo(
            role="member",
            **_empty_counts(needs_review=5, imports_rejected=2, alerts_7d=9, ready_drafts=4, own_drafts=2),
        )
        self.assertEqual([item["id"] for item in member["items"]], ["drafts"])
        self.assertEqual(member["items"][0]["count"], 2)
        self.assertEqual(member["items"][0]["href"], "#/history")

    def test_member_without_drafts_is_idle(self) -> None:
        todo = build_todo(role="member", **_empty_counts(contacts_count=8, needs_review=3))
        self.assertEqual(todo["items"], [])
        self.assertIn("Rien à traiter", todo["idle"])

    def test_sample_flags_require_demo_only_metrics(self) -> None:
        empty = sample_flags()
        self.assertFalse(empty["engagement_is_sample"])
        self.assertFalse(empty["observed_is_sample"])
        self.assertFalse(empty["is_demo_workspace"])
        demo = sample_flags(demo_engagement=10, demo_assets=24)
        self.assertTrue(demo["engagement_is_sample"])
        self.assertTrue(demo["is_demo_workspace"])
        mixed = sample_flags(demo_engagement=10, other_engagement=1, demo_assets=24, own_assets=1)
        self.assertFalse(mixed["engagement_is_sample"])
        self.assertFalse(mixed["is_demo_workspace"])
        observed = sample_flags(labeled_demo=3)
        self.assertTrue(observed["observed_is_sample"])
        self.assertFalse(sample_flags(labeled_demo=3, labeled_other=1)["observed_is_sample"])

    def test_summarize_alerts_groups_known_kinds(self) -> None:
        summary = summarize_alerts(
            [
                {"type": "injection.instruction", "count": 2},
                {"type": "pii.email", "count": 1},
                {"type": "policy.guaranteed_return", "count": 3},
                {"type": "tone.urgency", "count": 4},
            ]
        )
        self.assertEqual(summary["injection"], 2)
        self.assertEqual(summary["pii"], 1)
        self.assertEqual(summary["promises"], 3)
        self.assertEqual(summary["other"], 4)
        self.assertEqual(summary["total"], 10)


class TodoApiTests(unittest.TestCase):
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

    def _login(self, email: str) -> dict:
        login = self.client.post("/auth/login", json={"email": email, "password": "s3cret-ok"})
        self.assertEqual(login.status_code, 200, login.text)
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    def test_empty_tenant_todo_and_nulls(self) -> None:
        _, headers = self._auth("empty@todo.test", "Vide")
        body = self.client.get("/dashboard", headers=headers).json()
        self.assertIn("todo", body)
        self.assertEqual(body["todo"]["items"], [])
        self.assertIn("charger des données d'exemple", body["todo"]["idle"])
        self.assertNotIn("todo_counts", body)
        self.assertEqual(body["alerts_by_kind"]["total"], 0)
        self.assertEqual(body["alerts_by_kind"]["injection"], 0)
        self.assertIsNone(body["response"]["predicted"])
        self.assertIsNone(body["response"]["observed"])
        self.assertEqual(body["delivered"], 0)
        self.assertEqual(body["activity"], [])

    def test_admin_and_member_see_different_todos(self) -> None:
        admin, headers_admin = self._auth("admin@todo.test", "TodoCo")
        tenant_id = admin["tenant_id"]
        member = Database().create_user(tenant_id, "member@todo.test", "s3cret-ok", role="member")
        headers_member = self._login("member@todo.test")
        database = Database()
        recent = (datetime.now(timezone.utc) - timedelta(days=1)).replace(microsecond=0).isoformat()
        database.save_campaign(
            tenant_id,
            campaign_id="TC-REVIEW",
            name="Campagne à relire",
            segment="Clients fidèles",
            channel="email",
            intent="nurture",
            status="needs_review",
            risk_score=20,
            subject="A",
            body="Corps {{UnsubscribeLink}}",
            cta="Lire",
            created_at=recent,
            sends=0,
            findings=[
                {
                    "source": "brief",
                    "code": "injection.instruction",
                    "severity": "critical",
                    "message": "Injection",
                }
            ],
        )
        imported = database.create_import(tenant_id, filename="rejets.csv")
        database.update_import(
            tenant_id,
            imported["id"],
            status="done",
            rows_total=4,
            rows_ok=1,
            rows_rejected=3,
        )
        database.upsert_campaign_draft(
            tenant_id,
            created_by=admin["user_id"],
            brief="Prêt",
            status="ready",
        )
        database.upsert_campaign_draft(
            tenant_id,
            created_by=member["id"],
            brief="En cours",
            status="draft",
        )
        admin_todo = self.client.get("/dashboard", headers=headers_admin).json()["todo"]
        member_todo = self.client.get("/dashboard", headers=headers_member).json()["todo"]
        admin_ids = [item["id"] for item in admin_todo["items"]]
        member_ids = [item["id"] for item in member_todo["items"]]
        self.assertEqual(admin_ids, ["review", "rejects", "alerts", "ready"])
        self.assertEqual(member_ids, ["drafts"])
        self.assertNotIn("review", member_ids)
        self.assertNotIn("drafts", admin_ids)

    def test_todo_is_isolated_between_tenants(self) -> None:
        alpha, headers_a = self._auth("a@iso.test", "Alpha")
        _, headers_b = self._auth("b@iso.test", "Beta")
        Database().save_campaign(
            alpha["tenant_id"],
            campaign_id="TC-A",
            name="Relire Alpha",
            segment="Clients fidèles",
            channel="email",
            intent="nurture",
            status="needs_review",
            risk_score=12,
            subject="A",
            body="Corps {{UnsubscribeLink}}",
            cta="Lire",
            created_at="2026-11-10T10:00:00+00:00",
            sends=0,
            findings=[],
        )
        body_a = self.client.get("/dashboard", headers=headers_a).json()
        body_b = self.client.get("/dashboard", headers=headers_b).json()
        ids_a = [item["id"] for item in body_a["todo"]["items"]]
        ids_b = [item["id"] for item in body_b["todo"]["items"]]
        self.assertIn("review", ids_a)
        self.assertNotIn("review", ids_b)
        self.assertTrue(body_b["todo"]["idle"])
        spoof = self.client.get("/dashboard", headers=headers_a, params={"tenant_id": body_b.get("tenant_id")})
        spoof_ids = [item["id"] for item in spoof.json()["todo"]["items"]]
        self.assertIn("review", spoof_ids)


if __name__ == "__main__":
    unittest.main()
