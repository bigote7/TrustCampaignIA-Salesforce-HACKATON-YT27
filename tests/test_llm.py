import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from trustcampaign.infra.llm import (  # noqa: E402
    FakeLLMClient,
    LLMClient,
    RealLLMClient,
    get_llm_client,
)


class LLMClientTests(unittest.TestCase):
    def test_fake_generate_is_deterministic_and_formatted(self) -> None:
        client = FakeLLMClient()
        context = {
            "channel": "email",
            "segment": "Clients fidèles",
            "intent": "nurture",
            "tone": "pédagogique",
        }
        first = client.generate("Proposer un guide pratique.", context)
        second = client.generate("Proposer un guide pratique.", context)
        self.assertEqual(first, second)
        self.assertIn("SUBJECT:", first)
        self.assertIn("CTA:", first)
        self.assertIn("BODY:", first)
        self.assertIn("{{UnsubscribeLink}}", first)
        self.assertEqual(client.engine, "fake")

    def test_default_provider_is_fake(self) -> None:
        previous = os.environ.pop("LLM_PROVIDER", None)
        try:
            client = get_llm_client()
            self.assertIsInstance(client, FakeLLMClient)
            self.assertIsInstance(client, LLMClient)
        finally:
            if previous is not None:
                os.environ["LLM_PROVIDER"] = previous

    def test_real_provider_selects_real_client_without_network(self) -> None:
        previous = os.environ.get("LLM_PROVIDER")
        os.environ["LLM_PROVIDER"] = "real"
        try:
            client = get_llm_client()
            self.assertIsInstance(client, RealLLMClient)
            self.assertTrue(callable(client.generate))
        finally:
            if previous is None:
                os.environ.pop("LLM_PROVIDER", None)
            else:
                os.environ["LLM_PROVIDER"] = previous

    def test_implementations_honor_the_abstract_contract(self) -> None:
        self.assertTrue(issubclass(FakeLLMClient, LLMClient))
        self.assertTrue(issubclass(RealLLMClient, LLMClient))
        self.assertIn("generate", LLMClient.__abstractmethods__)


if __name__ == "__main__":
    unittest.main()
