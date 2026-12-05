import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from trustcampaign.core import runtime  # noqa: E402
from trustcampaign.core.pipeline import run_targeted  # noqa: E402
from trustcampaign.core.runtime import models  # noqa: E402
from trustcampaign.core.targeting import ESTIMATION_NOTE, TENANT_FEATURES, target_tenant  # noqa: E402
from trustcampaign.infra.store import DEFAULT_TENANT, Database  # noqa: E402
from trustcampaign.infra.wiring import configure  # noqa: E402


class TenantTargetingTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TemporaryDirectory()
        self.previous = os.environ.get("TRUSTCAMPAIGN_HOME")
        os.environ["TRUSTCAMPAIGN_HOME"] = self.tmp.name
        os.environ["LLM_PROVIDER"] = "fake"
        os.environ["CRM_PROVIDER"] = "sqlite"
        os.environ["TRUSTCAMPAIGN_TENANT"] = DEFAULT_TENANT
        configure()
        Database().init()

    def tearDown(self) -> None:
        if self.previous is None:
            os.environ.pop("TRUSTCAMPAIGN_HOME", None)
        else:
            os.environ["TRUSTCAMPAIGN_HOME"] = self.previous
        self.tmp.cleanup()

    def _as_tenant(self, tenant_id: str):
        return runtime.current_tenant.set(tenant_id)

    def test_withdrawn_consent_is_excluded_from_audience(self) -> None:
        contacts = [
            {"contact_id": "1", "email": "a@test.com", "segment": "Clients fidèles", "marketing_consent": 1},
            {"contact_id": "2", "email": "b@test.com", "segment": "Clients fidèles", "marketing_consent": 0},
            {"contact_id": "3", "email": "c@test.com", "segment": "Clients fidèles", "marketing_consent": False},
            {"contact_id": "4", "email": "d@test.com", "segment": "Clients fidèles", "marketing_consent": 0},
            {"contact_id": "5", "email": "e@test.com", "segment": "Clients fidèles", "marketing_consent": 1},
        ]
        target = target_tenant("acme", contacts)
        self.assertEqual(target["consent_excluded"], 3)
        self.assertEqual(target["audience"], 2)

    def test_tenant_without_contacts_returns_empty_estimation(self) -> None:
        token = self._as_tenant("vide")
        try:
            target = target_tenant()
        finally:
            runtime.current_tenant.reset(token)
        self.assertEqual(target["tenant_id"], "vide")
        self.assertEqual(target["audience"], 0)
        self.assertEqual(target["selected_count"], 0)
        self.assertTrue(target["estimation"])
        self.assertEqual(target["note"], ESTIMATION_NOTE)
        self.assertEqual(target["source"], "demo-model")

    def test_tenant_with_few_labeled_contacts_uses_demo_model(self) -> None:
        database = Database()
        for index in range(8):
            responds = index < 4
            database.save_contact(
                "petit",
                contact_id=f"C-{index:03d}",
                full_name=f"Contact {index}",
                email=f"c{index}@petit.test",
                segment="Clients fidèles" if responds else "Prospects à convertir",
                marketing_consent=1,
                income=70000 if responds else 25000,
                recency=8 if responds else 80,
                spend=900 if responds else 30,
                purchases=12 if responds else 1,
                accepted_campaigns=1 if responds else 0,
                response=1 if responds else 0,
            )
        token = self._as_tenant("petit")
        try:
            target = target_tenant()
        finally:
            runtime.current_tenant.reset(token)
        self.assertEqual(target["tenant_id"], "petit")
        self.assertEqual(target["audience"], 8)
        self.assertLessEqual(target["selected_count"], 8)
        self.assertTrue(target["estimation"])
        self.assertEqual(target["note"], ESTIMATION_NOTE)
        self.assertEqual(target["source"], "demo-model")
        self.assertEqual(target["labeled_count"], 8)

    def _seed_labeled(self, tenant_id: str, count: int, prefix: str) -> None:
        database = Database()
        for index in range(count):
            responds = index % 5 != 0
            database.save_contact(
                tenant_id,
                contact_id=f"{prefix}-{index:03d}",
                full_name=f"Contact {index}",
                email=f"{prefix}{index}@{tenant_id}.test",
                segment="Clients fidèles" if responds else "Prospects à convertir",
                marketing_consent=1,
                revenu=70000 if responds else 25000,
                depenses=900 if responds else 30,
                dernier_achat=8 if responds else 80,
                annee_naissance=1970 if responds else 1990,
                a_repondu=1 if responds else 0,
                date_derniere_reponse="2026-01-15" if responds else None,
            )

    def _target(self, tenant_id: str) -> dict:
        token = self._as_tenant(tenant_id)
        try:
            return target_tenant()
        finally:
            runtime.current_tenant.reset(token)

    def test_tenant_with_250_labeled_contacts_trains_own_model(self) -> None:
        self._seed_labeled("riche", 250, "r")
        target = self._target("riche")
        self.assertEqual(target["tenant_id"], "riche")
        self.assertEqual(target["audience"], 250)
        self.assertEqual(target["labeled_count"], 250)
        self.assertFalse(target["estimation"])
        self.assertIsNone(target["note"])
        self.assertEqual(target["source"], "tenant-model")
        path = models() / "riche" / "response_model.json"
        self.assertTrue(path.is_file())
        payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(payload["features"], list(TENANT_FEATURES))

    def test_tenant_with_50_labeled_contacts_stays_on_demo(self) -> None:
        self._seed_labeled("petit50", 50, "p")
        target = self._target("petit50")
        self.assertEqual(target["tenant_id"], "petit50")
        self.assertEqual(target["audience"], 50)
        self.assertEqual(target["labeled_count"], 50)
        self.assertTrue(target["estimation"])
        self.assertEqual(target["note"], ESTIMATION_NOTE)
        self.assertEqual(target["source"], "demo-model")
        self.assertFalse((models() / "petit50" / "response_model.json").is_file())

    def test_tenant_models_are_isolated(self) -> None:
        self._seed_labeled("alpha", 250, "a")
        self._seed_labeled("beta", 50, "b")
        alpha = self._target("alpha")
        beta = self._target("beta")
        self.assertEqual(alpha["source"], "tenant-model")
        self.assertEqual(alpha["audience"], 250)
        self.assertEqual(beta["source"], "demo-model")
        self.assertEqual(beta["audience"], 50)
        self.assertTrue((models() / "alpha" / "response_model.json").is_file())
        self.assertFalse((models() / "beta" / "response_model.json").is_file())
        emails_alpha = {item["email"] for item in Database().list_contacts("alpha")}
        emails_beta = {item["email"] for item in Database().list_contacts("beta")}
        self.assertTrue(emails_alpha)
        self.assertTrue(emails_beta)
        self.assertEqual(emails_alpha & emails_beta, set())

    def test_demo_tenant_targets_kaggle_test_split(self) -> None:
        token = self._as_tenant(DEFAULT_TENANT)
        try:
            report = run_targeted()
        finally:
            runtime.current_tenant.reset(token)
        target = report["target"]
        self.assertGreater(target["selected_count"], 0)
        self.assertLess(target["selected_count"], target["audience"])
        self.assertGreater(target["audience"], 400)
        self.assertLess(target["audience"], 500)
        self.assertFalse(target["estimation"])
        self.assertIsNone(target["note"])
        self.assertEqual(target["source"], "kaggle-model")
        self.assertEqual(
            report["campaigns"]["recommended"].audience["eligible"],
            target["selected_count"],
        )
        self.assertEqual(report["campaigns"]["blocked"].status, "blocked")


if __name__ == "__main__":
    unittest.main()
