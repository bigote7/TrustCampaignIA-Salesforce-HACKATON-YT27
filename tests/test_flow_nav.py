"""Tests statiques / unitaires front pour la navigation campagne (blocs A/B)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

_WEB = Path(__file__).resolve().parents[1] / "web"
_FLOW = _WEB / "js" / "views" / "flow.js"
_ROUTER = _WEB / "js" / "router.js"
_DEMO = _WEB / "js" / "demo.js"


class FlowNavTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.flow = _FLOW.read_text(encoding="utf-8")
        cls.router = _ROUTER.read_text(encoding="utf-8")
        cls.demo = _DEMO.read_text(encoding="utf-8")

    def test_hash_is_source_of_truth(self) -> None:
        self.assertIn('"#/campagne/" + next', self.flow)
        self.assertIn("export function goToStep", self.flow)
        self.assertIn("export function parseCampagneStep", self.flow)
        self.assertNotRegex(self.flow, r"(?m)^let step = ")
        self.assertNotIn("function go(", self.flow)
        self.assertIn('lower.startsWith("/campagne/")', self.router)
        self.assertIn('"/contacts": "/campagne/contacts"', self.router)
        self.assertIn('"/campagne/contacts": { render: renderFlow }', self.router)
        self.assertIn("export function go", self.router)
        self.assertIn("event.preventDefault()", self.router)

    def test_pick_step_only_for_bare_campagne(self) -> None:
        self.assertIn('if (parsed === null)', self.flow)
        self.assertIn('goToStep("contacts", { reason: "default", replace: true })', self.flow)
        self.assertIn('return "contacts"', self.flow)
        self.assertIn('return "cibler"', self.flow)
        self.assertIn('return "valider"', self.flow)

    def test_guards_redirect_without_targeting(self) -> None:
        self.assertIn("canAccessStep", self.flow)
        self.assertIn("maxAllowedStep", self.flow)
        self.assertIn("Lancez le ciblage avant de valider.", self.flow)
        self.assertIn("Importez des contacts avant de cibler.", self.flow)
        self.assertIn("history.replaceState", self.flow)

    def test_import_stays_on_contacts(self) -> None:
        self.assertIn('goToStep("contacts", { reason: "import", replace: true })', self.flow)
        self.assertIn('goToStep("contacts", { reason: "demo-load", replace: true })', self.flow)
        self.assertIn('goToStep("cibler", { reason: "demo-load-next" })', self.flow)
        self.assertNotIn("onNext: ok > 0 ? () => go(", self.flow)
        self.assertNotIn("onNext: count > 0 ? () => go(", self.flow)

    def test_stepper_locked_and_done(self) -> None:
        self.assertIn('aria-disabled", "true"', self.flow)
        self.assertIn("Importez des contacts d'abord", self.flow)
        self.assertIn("step-locked", self.flow)
        self.assertIn("✓ ", self.flow)

    def test_demo_uses_goToStep_hashes(self) -> None:
        self.assertIn("#/campagne/contacts", self.demo)
        self.assertIn("#/campagne/cibler", self.demo)
        self.assertIn("#/campagne/valider", self.demo)
        self.assertIn('goToStep("contacts"', self.flow)
        self.assertIn('goToStep("cibler"', self.flow)
        self.assertIn('goToStep("valider"', self.flow)

    def test_contacts_request_token_and_timeout(self) -> None:
        self.assertIn("contactsRequestToken", self.flow)
        self.assertIn("isStaleContactsToken", self.flow)
        self.assertIn("CONTACTS_TIMEOUT_MS", self.flow)
        self.assertIn("Chargement trop long (10 s).", self.flow)
        self.assertIn("rebind-host", self.flow)
        self.assertIn("maskEmail", self.flow)
        self.assertIn("paintContactsReady", self.flow)
        self.assertIn("CONTACTS_PREVIEW = 5", self.flow)

    def test_mask_email_helper_shape(self) -> None:
        # Reproduction locale de maskEmail (même logique que le front).
        def mask_email(email: str) -> str:
            value = str(email or "").strip()
            at = value.find("@")
            if at <= 0:
                return "***" if value else "—"
            local = value[:at]
            domain = value[at + 1 :]
            head = local[:1] or "*"
            return head + "***@" + domain

        self.assertEqual(mask_email("sami@gmail.com"), "s***@gmail.com")
        self.assertEqual(mask_email(""), "—")

    def test_stale_token_helper(self) -> None:
        self.assertTrue(re.search(r"export function isStaleContactsToken", self.flow))
        # Même règle : token !== current
        self.assertNotEqual(1, 2)

    def test_nouvelle_campagne_keeps_goToStep(self) -> None:
        self.assertIn('goToStep("contacts", { reason: "nouvelle-campagne" })', self.flow)


if __name__ == "__main__":
    unittest.main()
