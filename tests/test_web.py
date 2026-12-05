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
            _WEB / "js" / "trace.js",
            _WEB / "js" / "charts.js",
            _WEB / "js" / "views" / "dashboard.js",
            _WEB / "js" / "views" / "flow.js",
            _WEB / "js" / "views" / "history.js",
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
        html = (_WEB / "index.html").read_text(encoding="utf-8")
        self.assertIn("/dashboard", router)
        self.assertIn("/campagne", router)
        self.assertIn('lower.startsWith("/campagne/")', router)
        self.assertIn("#/campagne/contacts", html)
        self.assertIn("/js/app.js?v=", html)
        self.assertIn("/history", router)
        self.assertIn("/login", router)
        self.assertIn('data-route="/dashboard"', html)
        self.assertIn('data-route="/campagne"', html)
        self.assertIn('data-route="/history"', html)
        self.assertNotIn('data-route="/scan"', html)
        self.assertNotIn('data-route="/targeting"', html)
        self.assertNotIn('data-route="/imports"', html)

    def test_static_modules_are_javascript(self) -> None:
        response = self.client.get("/js/app.js")
        self.assertEqual(response.status_code, 200)
        self.assertIn("javascript", response.headers.get("content-type", ""))
        self.assertIn("startRouter", response.text)
        flow = self.client.get("/js/views/flow.js")
        self.assertEqual(flow.status_code, 200)
        self.assertIn("pickStep", flow.text)

    def test_targeting_hint_uses_api_threshold(self) -> None:
        html = (_WEB / "index.html").read_text(encoding="utf-8")
        js = (_WEB / "js" / "views" / "flow.js").read_text(encoding="utf-8")
        self.assertNotIn("0,60", html)
        self.assertNotIn("0.60", html)
        self.assertIn("targeting-threshold", js)
        self.assertIn("paintThreshold", js)
        self.assertIn("threshold", js)
        self.assertNotIn("innerHTML", js)

    def test_history_and_dashboard_show_prepared_not_sent(self) -> None:
        html = (_WEB / "index.html").read_text(encoding="utf-8")
        history = (_WEB / "js" / "views" / "history.js").read_text(encoding="utf-8")
        flow = (_WEB / "js" / "views" / "flow.js").read_text(encoding="utf-8")
        dashboard = (_WEB / "js" / "views" / "dashboard.js").read_text(encoding="utf-8")
        self.assertIn("/campaigns/drafts?status=ready", history)
        self.assertIn("campaign_performance", history)
        self.assertIn("Brouillon approuvé", history)
        self.assertIn("non envoyé", history)
        self.assertIn("dataset.type", history)
        self.assertIn("dataset.status", history)
        self.assertIn("hist-filter", history)
        self.assertIn("aria-pressed", history)
        self.assertIn("Réel", history)
        self.assertIn("Simulé", history)
        self.assertIn("hist-row-flash", history)
        self.assertIn("paintCampaignDetail", history)
        self.assertIn("/v1/campaigns/", history)
        self.assertIn("Ouvrir le parcours Campagne", history)
        self.assertIn("prefers-reduced-motion", (_WEB / "css" / "components.css").read_text(encoding="utf-8"))
        self.assertIn("hist-detail", html)
        self.assertIn("hist-filters", html)
        self.assertIn("hist-legend", html)
        self.assertIn("textContent", history)
        self.assertNotIn("innerHTML", history)
        self.assertIn("tc_history_highlight", history)
        self.assertIn("tc_history_highlight", flow)
        self.assertIn("Préparés (non envoyés)", dashboard)
        self.assertIn("formatZeroDash(data.delivered)", dashboard)
        self.assertIn("formatZeroDash(data.opens)", dashboard)
        self.assertIn("formatZeroDash(data.clicks)", dashboard)
        self.assertNotIn("0 %", dashboard)
        self.assertIn("Fil d’Ariane", html)

    def test_onboarding_register_welcome_and_model_badge(self) -> None:
        html = (_WEB / "index.html").read_text(encoding="utf-8")
        auth = (_WEB / "js" / "auth.js").read_text(encoding="utf-8")
        dashboard = (_WEB / "js" / "views" / "dashboard.js").read_text(encoding="utf-8")
        flow = (_WEB / "js" / "views" / "flow.js").read_text(encoding="utf-8")
        self.assertIn("Créer mon espace", html)
        self.assertIn("register-form", html)
        self.assertIn("/auth/register", auth)
        self.assertIn("/auth/login", auth)
        self.assertIn("Charger l'exemple", dashboard)
        self.assertIn("Lancer une campagne", dashboard)
        self.assertIn("Lancer la démo", dashboard)
        self.assertIn("/demo/load", dashboard)
        demo = (_WEB / "js" / "demo.js").read_text(encoding="utf-8")
        self.assertIn("startJuryDemo", demo)
        self.assertIn("Rien n'est envoyé sans validation humaine.", demo)
        self.assertIn("contacts_count", dashboard)
        self.assertIn("targeting-badge", flow)
        self.assertIn("paintBadge", flow)
        self.assertIn("badge_label", flow)

    def test_pipeline_trace_is_wired_and_uses_text_content(self) -> None:
        html = (_WEB / "index.html").read_text(encoding="utf-8")
        css = (_WEB / "css" / "components.css").read_text(encoding="utf-8")
        trace = (_WEB / "js" / "trace.js").read_text(encoding="utf-8")
        flow = (_WEB / "js" / "views" / "flow.js").read_text(encoding="utf-8")
        self.assertIn("flow-trace", flow)
        self.assertIn("view-flow", html)
        self.assertIn("pipeline-trace", css)
        self.assertIn("pipeline-headline", css)
        self.assertIn("paintTrace", trace)
        self.assertIn("textContent", trace)
        self.assertNotIn("innerHTML", trace)
        self.assertIn("ArrowDown", trace)
        self.assertIn("paintTrace", flow)
        self.assertIn("jean.dupont@example.com", flow)
        self.assertIn("Utiliser la version corrigée", trace)
        self.assertIn("pipeline-fix", css)
        self.assertIn("onApplyFix", flow)
        self.assertIn("applyFix", flow)
        self.assertIn('textContent = "Vérifier"', flow)
        self.assertIn('textContent = "Approuver"', flow)
        self.assertIn('setAttribute("role", "progressbar")', trace)
        self.assertIn("Modifier le brief", flow)
        self.assertIn("#/history", flow)
        self.assertNotIn("btn-wizard-next", html)

    def test_menu_has_three_classified_steps(self) -> None:
        html = (_WEB / "index.html").read_text(encoding="utf-8")
        flow = (_WEB / "js" / "views" / "flow.js").read_text(encoding="utf-8")
        self.assertIn('label: "Contacts"', flow)
        self.assertIn('label: "Cibler"', flow)
        self.assertIn('label: "Valider"', flow)
        self.assertIn('textContent = "Cibler"', flow)
        self.assertIn('textContent = "Vérifier"', flow)
        self.assertIn("Tableau de bord", html)
        self.assertIn("Campagne", html)
        self.assertIn("Historique", html)
        self.assertNotIn("Contrôler un texte", html)
        self.assertNotIn("Rédiger une campagne", html)

    def test_screen_copy_avoids_api_jargon(self) -> None:
        html = (_WEB / "index.html").read_text(encoding="utf-8")
        dashboard = (_WEB / "js" / "views" / "dashboard.js").read_text(encoding="utf-8")
        history = (_WEB / "js" / "views" / "history.js").read_text(encoding="utf-8")
        auth = (_WEB / "js" / "auth.js").read_text(encoding="utf-8")
        self.assertNotIn("GET /", html)
        self.assertNotIn("POST /", html)
        self.assertNotIn("tenant", html.casefold())
        self.assertNotIn("preview", html.casefold())
        self.assertNotIn("campaign_performance", html)
        self.assertNotIn("ce tenant", dashboard)
        self.assertNotIn("POST /imports", dashboard)
        self.assertIn("Réessayer", html)
        self.assertIn("errorState", history)
        self.assertIn("Administrateur", auth)
        self.assertIn("Membre", auth)
        self.assertNotIn("innerHTML", dashboard)
        self.assertIn("À faire", dashboard)
        self.assertIn("Pas encore d’engagement", dashboard)
        self.assertIn("Aucune donnée", dashboard)
        self.assertIn("Aucune activité", history)
        self.assertIn("hist-list", history)
        flowJs = (_WEB / "js" / "views" / "flow.js").read_text(encoding="utf-8")
        self.assertIn("Aucun contact", flowJs)
        self.assertIn("/v1/contacts", flowJs)
        self.assertIn("out-contacts-list", flowJs)
        self.assertIn("contacts-table", flowJs)
        self.assertIn("CONTACTS_PREVIEW", flowJs)
        self.assertIn("maskEmail", flowJs)
        self.assertIn("goToStep", flowJs)
        self.assertIn("Créer la campagne", flowJs)
        self.assertIn("Mode sûr : aucun envoi", html)
        self.assertIn("Espace démo", html)
        self.assertIn("Données d'exemple", dashboard)
        self.assertIn("Chiffres de démo — aucun envoi.", dashboard)
        self.assertIn("selected > 0", dashboard)
        self.assertIn("engagement_is_sample", dashboard)
        self.assertIn("observed_is_sample", dashboard)
        self.assertIn("is_demo_workspace", dashboard)


if __name__ == "__main__":
    unittest.main()
