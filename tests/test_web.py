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


class WebCockpitTests(unittest.TestCase):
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

    def test_expected_files_exist(self) -> None:
        expected = [
            _WEB / "index.html",
            _WEB / "css" / "tokens.css",
            _WEB / "css" / "components.css",
            _WEB / "js" / "app.js",
            _WEB / "js" / "api.js",
            _WEB / "js" / "auth.js",
            _WEB / "js" / "router.js",
            _WEB / "js" / "ui.js",
            _WEB / "js" / "charts.js",
            _WEB / "js" / "views" / "dashboard.js",
            _WEB / "js" / "views" / "scan.js",
            _WEB / "js" / "views" / "campaigns.js",
            _WEB / "js" / "views" / "campaign_new.js",
            _WEB / "js" / "views" / "targeting.js",
            _WEB / "js" / "views" / "history.js",
            _WEB / "js" / "views" / "contacts.js",
            _WEB / "js" / "views" / "imports.js",
        ]
        for path in expected:
            self.assertTrue(path.is_file(), path)
        self.assertFalse((_WEB / "cockpit.html").exists())

    def test_design_tokens_and_theme(self) -> None:
        css = (_WEB / "css" / "tokens.css").read_text(encoding="utf-8")
        components = (_WEB / "css" / "components.css").read_text(encoding="utf-8")
        ui = (_WEB / "js" / "ui.js").read_text(encoding="utf-8")
        self.assertIn("--ink", css)
        self.assertIn("--space-md", css)
        self.assertIn("--radius-md", css)
        self.assertIn("--shadow-md", css)
        self.assertIn("prefers-color-scheme", css)
        self.assertIn("data-theme", css)
        self.assertIn(":focus-visible", components)
        self.assertIn("sessionStorage", ui)
        self.assertNotIn("localStorage", ui)

    def test_hash_routes_are_wired(self) -> None:
        router = (_WEB / "js" / "router.js").read_text(encoding="utf-8")
        for route in (
            "/dashboard",
            "/scan",
            "/campaigns",
            "/campaigns/new",
            "/targeting",
            "/history",
            "/contacts",
            "/imports",
            "/login",
        ):
            self.assertIn(route, router)

    def test_static_modules_are_javascript(self) -> None:
        response = self.client.get("/js/app.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn("javascript", response.headers.get("content-type", ""))
        self.assertIn("startRouter", response.text)


if __name__ == "__main__":
    unittest.main()
