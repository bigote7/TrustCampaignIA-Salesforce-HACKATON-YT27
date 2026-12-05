import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from trustcampaign.infra.wiring import configure  # noqa: E402
from trustcampaign.interfaces.api import create_app  # noqa: E402
from trustcampaign.interfaces.import_routes import MAX_BYTES  # noqa: E402


class ImportApiTests(unittest.TestCase):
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

    def _auth(self, email: str, tenant_name: str) -> dict:
        created = self.client.post(
            "/auth/register",
            json={"email": email, "password": "s3cret-ok", "tenant_name": tenant_name},
        )
        self.assertEqual(created.status_code, 200, created.text)
        login = self.client.post("/auth/login", json={"email": email, "password": "s3cret-ok"})
        self.assertEqual(login.status_code, 200, login.text)
        return {"Authorization": f"Bearer {login.json()['access_token']}"}

    def _upload(
        self,
        headers: dict,
        name: str,
        content: bytes | str,
        content_type: str = "text/csv",
        consent: bool = True,
    ):
        payload = content.encode("utf-8") if isinstance(content, str) else content
        data = {"consent_confirmed": "oui"} if consent else None
        return self.client.post(
            "/imports",
            headers=headers,
            files={"file": (name, payload, content_type)},
            data=data,
        )

    def test_file_too_large_is_rejected(self) -> None:
        headers = self._auth("ops@alpha.test", "Alpha")
        response = self._upload(headers, "huge.csv", b"x" * (MAX_BYTES + 1))
        self.assertEqual(response.status_code, 400)
        self.assertIn("5 Mo", response.json()["detail"])
        listed = self.client.get("/imports", headers=headers)
        self.assertEqual(listed.json()["imports"], [])

    def test_wrong_format_is_rejected(self) -> None:
        headers = self._auth("ops@alpha.test", "Alpha")
        xlsx = self._upload(headers, "contacts.xlsx", "email,nom\nada@example.com,Ada\n")
        self.assertEqual(xlsx.status_code, 400)
        self.assertIn("CSV", xlsx.json()["detail"])
        latin = self._upload(headers, "contacts.csv", b"email,nom\ncaf\xe9,Ada\n")
        self.assertEqual(latin.status_code, 400)
        self.assertIn("UTF-8", latin.json()["detail"])

    def test_partial_import_stores_valid_rows_and_error_report(self) -> None:
        headers = self._auth("ops@alpha.test", "Alpha")
        csv_text = (
            "email,nom,segment\n"
            "ada@example.com,Ada Lovelace,Clients fidèles\n"
            "pas-un-mail,Invalide,Clients fidèles\n"
            "bob@example.com,Bob Martin,Prospects chauds\n"
        )
        response = self._upload(headers, "clients.csv", csv_text)
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["rows_total"], 3)
        self.assertEqual(body["rows_ok"], 2)
        self.assertEqual(body["rows_rejected"], 1)
        import_id = body["import_id"]

        listed = self.client.get("/imports", headers=headers)
        self.assertEqual(listed.status_code, 200)
        ids = {item["id"] for item in listed.json()["imports"]}
        self.assertIn(import_id, ids)
        self.assertTrue(all("error_report" not in item for item in listed.json()["imports"]))

        errors = self.client.get(f"/imports/{import_id}/errors", headers=headers)
        self.assertEqual(errors.status_code, 200)
        rejected = errors.json()["rejected"]
        self.assertEqual(rejected, [{"ligne": 2, "raison": "email invalide"}])

        contacts = self.client.get("/v1/contacts", headers=headers)
        names = {item["full_name"] for item in contacts.json()["contacts"]}
        self.assertIn("Ada Lovelace", names)
        self.assertIn("Bob Martin", names)
        self.assertNotIn("Invalide", names)

    def test_cross_tenant_cannot_read_import_errors(self) -> None:
        headers_a = self._auth("alice@alpha.test", "Alpha")
        headers_b = self._auth("bob@beta.test", "Beta")
        created = self._upload(
            headers_a,
            "clients.csv",
            "email,nom\nada@alpha.test,Ada\n",
        )
        self.assertEqual(created.status_code, 200, created.text)
        import_id = created.json()["import_id"]

        listed_b = self.client.get("/imports", headers=headers_b)
        self.assertEqual(listed_b.status_code, 200)
        self.assertEqual(listed_b.json()["imports"], [])

        errors_b = self.client.get(f"/imports/{import_id}/errors", headers=headers_b)
        self.assertEqual(errors_b.status_code, 404)

        errors_a = self.client.get(f"/imports/{import_id}/errors", headers=headers_a)
        self.assertEqual(errors_a.status_code, 200)

    def test_import_with_and_without_feature_columns(self) -> None:
        headers = self._auth("ops@alpha.test", "Alpha")
        with_cols = self._upload(
            headers,
            "full.csv",
            "email,nom,revenu,dépenses,dernier_achat,année de naissance,segment,a_répondu,date_dernière_réponse\n"
            "ada@alpha.test,Ada,45000,1200,12,1815,Clients fidèles,oui,2026-01-15\n",
        )
        self.assertEqual(with_cols.status_code, 200, with_cols.text)
        without = self._upload(headers, "minimal.csv", "email,nom\nbob@alpha.test,Bob\n")
        self.assertEqual(without.status_code, 200, without.text)

        contacts = {item["email"]: item for item in self.client.get("/v1/contacts", headers=headers).json()["contacts"]}
        ada = contacts["ada@alpha.test"]
        bob = contacts["bob@alpha.test"]
        self.assertEqual(ada["revenu"], 45000)
        self.assertEqual(ada["depenses"], 1200)
        self.assertEqual(ada["dernier_achat"], 12)
        self.assertEqual(ada["annee_naissance"], 1815)
        self.assertTrue(ada["a_repondu"])
        self.assertEqual(ada["date_derniere_reponse"], "2026-01-15")
        self.assertIsNone(bob["revenu"])
        self.assertIsNone(bob["a_repondu"])
        self.assertIsNone(bob["date_derniere_reponse"])

    def test_import_requires_consent_column_or_attestation(self) -> None:
        headers = self._auth("ops@consent.test", "Consent")
        refused = self._upload(
            headers,
            "sans.csv",
            "email,nom\nada@consent.test,Ada\n",
            consent=False,
        )
        self.assertEqual(refused.status_code, 400, refused.text)
        self.assertIn("consentement", refused.json()["detail"].casefold())
        self.assertEqual(self.client.get("/imports", headers=headers).json()["imports"], [])

        attested = self._upload(
            headers,
            "atteste.csv",
            "email,nom\nada@consent.test,Ada\n",
            consent=True,
        )
        self.assertEqual(attested.status_code, 200, attested.text)
        contacts = {
            item["email"]: item
            for item in self.client.get("/v1/contacts", headers=headers).json()["contacts"]
        }
        self.assertTrue(contacts["ada@consent.test"]["marketing_consent"])
        actions = self.client.get("/dashboard", headers=headers).json()["activity"]
        titles = {item["title"] for item in actions}
        self.assertIn("Consentement attesté", titles)

        with_col = self._upload(
            headers,
            "colonne.csv",
            "email,nom,consentement\nbob@consent.test,Bob,non\n",
            consent=False,
        )
        self.assertEqual(with_col.status_code, 200, with_col.text)
        contacts = {
            item["email"]: item
            for item in self.client.get("/v1/contacts", headers=headers).json()["contacts"]
        }
        self.assertFalse(contacts["bob@consent.test"]["marketing_consent"])

    def test_import_without_token_returns_401(self) -> None:
        self.assertEqual(self.client.get("/imports").status_code, 401)
        response = self.client.post(
            "/imports",
            files={"file": ("clients.csv", b"email\nada@example.com\n", "text/csv")},
        )
        self.assertEqual(response.status_code, 401)


if __name__ == "__main__":
    unittest.main()
