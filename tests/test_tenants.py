import os
import sqlite3
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from trustcampaign.infra.store import DEFAULT_TENANT, Database  # noqa: E402
from trustcampaign.infra.wiring import configure  # noqa: E402

_CAMPAIGN = {
    "segment": "Clients fidèles",
    "channel": "email",
    "intent": "nurture",
    "status": "approved",
    "risk_score": 0,
    "subject": "Sujet",
    "body": "Corps {{UnsubscribeLink}}",
    "cta": "Lire",
    "created_at": "2026-11-08T00:00:00+00:00",
    "sends": 1,
}


class TenantIsolationTests(unittest.TestCase):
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

    def test_two_tenants_never_see_each_other(self) -> None:
        self.db.save_contact(
            "alpha",
            contact_id="C-001",
            full_name="Alice Alpha",
            email="alice@alpha.test",
            segment="Clients fidèles",
            marketing_consent=1,
        )
        self.db.save_contact(
            "beta",
            contact_id="C-001",
            full_name="Bob Beta",
            email="bob@beta.test",
            segment="Prospects chauds",
            marketing_consent=1,
        )
        self.db.save_campaign(
            "alpha",
            campaign_id="TC-SHARED",
            name="Campagne Alpha",
            findings=[{"source": "brief", "code": "alpha.only", "severity": "info", "message": "secret alpha"}],
            **_CAMPAIGN,
        )
        self.db.save_campaign(
            "beta",
            campaign_id="TC-SHARED",
            name="Campagne Beta",
            findings=[{"source": "brief", "code": "beta.only", "severity": "info", "message": "secret beta"}],
            **_CAMPAIGN,
        )
        self.db.log_action("alpha", {"secret": "alpha"})
        self.db.log_action("beta", {"secret": "beta"})

        alpha_contacts = self.db.list_contacts("alpha")
        beta_contacts = self.db.list_contacts("beta")
        self.assertEqual([item["full_name"] for item in alpha_contacts], ["Alice Alpha"])
        self.assertEqual([item["full_name"] for item in beta_contacts], ["Bob Beta"])
        self.assertEqual(self.db.get_contact("alpha", "C-001")["email"], "alice@alpha.test")
        self.assertEqual(self.db.get_contact("beta", "C-001")["email"], "bob@beta.test")
        self.assertIsNone(self.db.get_contact("alpha", "C-005"))

        demo_ids = {item["contact_id"] for item in self.db.list_contacts(DEFAULT_TENANT)}
        self.assertIn("C-005", demo_ids)
        self.assertNotIn("C-005", {item["contact_id"] for item in alpha_contacts})
        self.assertNotIn("C-005", {item["contact_id"] for item in beta_contacts})

        self.assertEqual(self.db.audience("alpha", "Clients fidèles")["total"], 1)
        self.assertEqual(self.db.audience("beta", "Clients fidèles")["total"], 0)
        self.assertEqual(self.db.audience("beta", "Prospects chauds")["eligible"], 1)

        alpha_names = {row["campaign_name"] for row in self.db.performance("alpha")}
        beta_names = {row["campaign_name"] for row in self.db.performance("beta")}
        self.assertEqual(alpha_names, {"Campagne Alpha"})
        self.assertEqual(beta_names, {"Campagne Beta"})
        self.assertNotIn("Relance essai 14 jours", alpha_names)
        self.assertNotIn("Relance essai 14 jours", beta_names)

        alpha_findings = {item["code"] for item in self.db.findings("alpha")}
        beta_findings = {item["code"] for item in self.db.findings("beta")}
        self.assertEqual(alpha_findings, {"alpha.only"})
        self.assertEqual(beta_findings, {"beta.only"})

        alpha_logs = self.db.logged_actions("alpha")
        beta_logs = self.db.logged_actions("beta")
        self.assertEqual(len(alpha_logs), 1)
        self.assertIn("alpha", alpha_logs[0]["action"])
        self.assertNotIn("beta", alpha_logs[0]["action"])
        self.assertEqual(len(beta_logs), 1)
        self.assertIn("beta", beta_logs[0]["action"])
        self.assertNotIn("alpha", beta_logs[0]["action"])

    def test_legacy_campaign_id_unique_is_rebuilt(self) -> None:
        path = Path(self.tmp.name) / "legacy.db"
        connection = sqlite3.connect(path)
        connection.executescript(
            """
            CREATE TABLE tenants (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL
            );
            INSERT INTO tenants VALUES ('demo', 'Démo', '2026-01-01T00:00:00+00:00');
            CREATE TABLE dim_campaign (
                campaign_id TEXT PRIMARY KEY,
                campaign_name TEXT NOT NULL,
                segment TEXT NOT NULL,
                channel TEXT NOT NULL,
                intent TEXT NOT NULL,
                status TEXT NOT NULL,
                risk_score INTEGER NOT NULL,
                subject TEXT NOT NULL DEFAULT '',
                body TEXT NOT NULL DEFAULT '',
                cta TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                tenant_id TEXT NOT NULL DEFAULT 'demo'
            );
            CREATE TABLE fact_engagement (
                campaign_id TEXT PRIMARY KEY,
                sends INTEGER NOT NULL DEFAULT 0,
                delivered INTEGER NOT NULL DEFAULT 0,
                opens INTEGER NOT NULL DEFAULT 0,
                clicks INTEGER NOT NULL DEFAULT 0,
                conversions INTEGER NOT NULL DEFAULT 0,
                unsubscribes INTEGER NOT NULL DEFAULT 0,
                revenue_eur REAL NOT NULL DEFAULT 0,
                tenant_id TEXT NOT NULL DEFAULT 'demo'
            );
            CREATE TABLE fact_security_finding (
                finding_id INTEGER PRIMARY KEY AUTOINCREMENT,
                campaign_id TEXT,
                source TEXT NOT NULL,
                code TEXT NOT NULL,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                tenant_id TEXT NOT NULL DEFAULT 'demo'
            );
            INSERT INTO dim_campaign VALUES (
                'TC-RUN-OK', 'Run demo', 'Clients fidèles', 'email', 'nurture',
                'approved', 0, '', '', '', '2026-11-08T00:00:00+00:00', 'demo'
            );
            INSERT INTO fact_engagement VALUES (
                'TC-RUN-OK', 1, 0, 0, 0, 0, 0, 0, 'demo'
            );
            """
        )
        connection.commit()
        connection.close()
        database = Database(path)
        database.init()
        database.save_campaign(
            "acme",
            campaign_id="TC-RUN-OK",
            name="Run Acme",
            findings=[],
            **_CAMPAIGN,
        )
        self.assertEqual(database.get_campaign("demo", "TC-RUN-OK")["campaign_name"], "Run demo")
        self.assertEqual(database.get_campaign("acme", "TC-RUN-OK")["campaign_name"], "Run Acme")

    def test_read_without_tenant_id_is_rejected(self) -> None:
        with self.assertRaises(TypeError):
            self.db.list_contacts()
        with self.assertRaises(ValueError):
            self.db.performance("  ")


if __name__ == "__main__":
    unittest.main()
