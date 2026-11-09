import os
import sqlite3
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from trustcampaign.infra.store import Database  # noqa: E402
from trustcampaign.infra.wiring import configure  # noqa: E402


class ImportStoreTests(unittest.TestCase):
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

    def test_create_and_update_import_stay_on_tenant(self) -> None:
        user = self.db.create_user("alpha", "admin@alpha.test", "s3cret-ok", role="admin")
        record = self.db.create_import("alpha", filename="clients.csv", created_by=user["id"])
        self.assertEqual(record["tenant_id"], "alpha")
        self.assertEqual(record["filename"], "clients.csv")
        self.assertEqual(record["status"], "pending")
        self.assertEqual(record["created_by"], user["id"])
        updated = self.db.update_import(
            "alpha",
            record["id"],
            status="done",
            rows_total=2,
            rows_ok=2,
            rows_rejected=0,
        )
        self.assertEqual(updated["status"], "done")
        self.assertEqual(updated["rows_ok"], 2)
        self.assertIsNone(self.db.get_import("beta", record["id"]))
        with self.assertRaises(ValueError):
            self.db.update_import("beta", record["id"], status="failed")

    def test_upsert_contacts_inserts_then_updates_by_email(self) -> None:
        batch = self.db.create_import("alpha", filename="v1.csv")
        first = self.db.upsert_contacts(
            "alpha",
            [
                {
                    "contact_id": "C-IMP-1",
                    "full_name": "Ada Lovelace",
                    "email": "ada@alpha.test",
                    "segment": "Clients fidèles",
                    "marketing_consent": 1,
                },
                {"full_name": "Sans mail", "segment": "Clients fidèles"},
            ],
            batch["id"],
        )
        self.assertEqual(first["rows_ok"], 1)
        self.assertEqual(first["rows_rejected"], 1)
        self.db.update_import(
            "alpha",
            batch["id"],
            status="done",
            rows_total=2,
            rows_ok=first["rows_ok"],
            rows_rejected=first["rows_rejected"],
            error_report="e-mail manquant",
        )
        contact = self.db.get_contact("alpha", "C-IMP-1")
        self.assertEqual(contact["email"], "ada@alpha.test")
        self.assertEqual(contact["source_import_id"], batch["id"])
        self.assertIsNone(contact["revenu"])
        self.assertIsNone(contact["depenses"])
        self.assertIsNone(contact["dernier_achat"])
        self.assertIsNone(contact["annee_naissance"])
        self.assertIsNone(contact["a_repondu"])
        self.assertIsNone(contact["date_derniere_reponse"])

        later = self.db.create_import("alpha", filename="v2.csv")
        second = self.db.upsert_contacts(
            "alpha",
            [
                {
                    "full_name": "Ada King",
                    "email": "ada@alpha.test",
                    "segment": "Prospects chauds",
                    "marketing_consent": 0,
                }
            ],
            later["id"],
        )
        self.assertEqual(second["rows_ok"], 1)
        contacts = self.db.list_contacts("alpha")
        self.assertEqual(len(contacts), 1)
        self.assertEqual(contacts[0]["full_name"], "Ada King")
        self.assertEqual(contacts[0]["segment"], "Prospects chauds")
        self.assertEqual(contacts[0]["source_import_id"], later["id"])
        self.assertFalse(contacts[0]["marketing_consent"])

    def test_same_email_can_exist_in_two_tenants(self) -> None:
        alpha_import = self.db.create_import("alpha", filename="alpha.csv")
        beta_import = self.db.create_import("beta", filename="beta.csv")
        shared = {
            "full_name": "Shared Person",
            "email": "shared@example.com",
            "segment": "Clients fidèles",
            "marketing_consent": 1,
        }
        self.db.upsert_contacts("alpha", [{**shared, "full_name": "Shared Alpha"}], alpha_import["id"])
        self.db.upsert_contacts("beta", [{**shared, "full_name": "Shared Beta"}], beta_import["id"])
        alpha = [item for item in self.db.list_contacts("alpha") if item["email"] == "shared@example.com"]
        beta = [item for item in self.db.list_contacts("beta") if item["email"] == "shared@example.com"]
        self.assertEqual(len(alpha), 1)
        self.assertEqual(len(beta), 1)
        self.assertEqual(alpha[0]["full_name"], "Shared Alpha")
        self.assertEqual(beta[0]["full_name"], "Shared Beta")
        self.assertEqual(alpha[0]["tenant_id"], "alpha")
        self.assertEqual(beta[0]["tenant_id"], "beta")

    def test_upsert_stores_optional_feature_columns(self) -> None:
        batch = self.db.create_import("alpha", filename="features.csv")
        stored = self.db.upsert_contacts(
            "alpha",
            [
                {
                    "full_name": "Ada Lovelace",
                    "email": "ada@alpha.test",
                    "segment": "Clients fidèles",
                    "revenu": 45000,
                    "depenses": 1200,
                    "dernier_achat": 12,
                    "annee_naissance": 1815,
                    "a_repondu": 1,
                    "date_derniere_reponse": "2026-01-15",
                }
            ],
            batch["id"],
        )
        self.assertEqual(stored["rows_ok"], 1)
        contact = self.db.list_contacts("alpha")[0]
        self.assertEqual(contact["revenu"], 45000)
        self.assertEqual(contact["depenses"], 1200)
        self.assertEqual(contact["dernier_achat"], 12)
        self.assertEqual(contact["annee_naissance"], 1815)
        self.assertTrue(contact["a_repondu"])
        self.assertEqual(contact["date_derniere_reponse"], "2026-01-15")

    def test_migration_adds_french_contact_columns(self) -> None:
        path = Path(self.tmp.name) / "legacy.db"
        connection = sqlite3.connect(path)
        connection.executescript(
            """
            CREATE TABLE tenants (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            INSERT INTO tenants VALUES ('demo', 'Démo', '2026-01-01T00:00:00+00:00');
            CREATE TABLE dim_contact (
                tenant_id TEXT NOT NULL,
                contact_id TEXT NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL,
                segment TEXT NOT NULL,
                marketing_consent INTEGER NOT NULL,
                lifecycle_stage TEXT NOT NULL,
                salesforce_id TEXT,
                PRIMARY KEY (tenant_id, contact_id)
            );
            """
        )
        connection.close()
        Database(path).init()
        connection = sqlite3.connect(path)
        columns = {row[1] for row in connection.execute("PRAGMA table_info(dim_contact)")}
        connection.close()
        for name in (
            "revenu",
            "depenses",
            "dernier_achat",
            "annee_naissance",
            "a_repondu",
            "date_derniere_reponse",
            "segment",
        ):
            self.assertIn(name, columns)

    def test_upsert_rejects_foreign_import_id(self) -> None:
        foreign = self.db.create_import("alpha", filename="alpha.csv")
        with self.assertRaises(ValueError):
            self.db.upsert_contacts(
                "beta",
                [{"full_name": "Bob", "email": "bob@beta.test", "marketing_consent": 1}],
                foreign["id"],
            )


if __name__ == "__main__":
    unittest.main()
