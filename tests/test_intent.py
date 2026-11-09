import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from trustcampaign.core.intent_model import INTENTS, compare_and_adopt, load_rows, train  # noqa: E402
from trustcampaign.core.nlp import analyze  # noqa: E402


class IntentTests(unittest.TestCase):
    def test_dataset_is_balanced(self) -> None:
        rows = load_rows()
        self.assertEqual(len(rows), 140)
        for label in INTENTS:
            train_n = sum(1 for row in rows if row["intent"] == label and row["split"] == "train")
            test_n = sum(1 for row in rows if row["intent"] == label and row["split"] == "test")
            holdout_n = sum(1 for row in rows if row["intent"] == label and row["split"] == "holdout")
            self.assertEqual(train_n, 12)
            self.assertEqual(test_n, 8)
            self.assertEqual(holdout_n, 8)

    def test_naive_bayes_separates_two_obvious_classes(self) -> None:
        rows = [
            {"text": "tutoriel formation apprendre", "intent": "nurture"},
            {"text": "formation tutoriel explication", "intent": "nurture"},
            {"text": "bienvenue prospect accueil", "intent": "acquisition"},
            {"text": "prospect bienvenue échange", "intent": "acquisition"},
        ]
        model = train(rows)
        self.assertEqual(model.predict("nouveau tutoriel de formation"), "nurture")
        self.assertEqual(model.predict("message de bienvenue au prospect"), "acquisition")

    def test_model_beats_keywords_and_is_used(self) -> None:
        report = compare_and_adopt()
        self.assertGreater(report["model"]["macro_f1"], report["baseline"]["macro_f1"])
        self.assertGreater(report["holdout"]["macro_f1"], report["holdout_baseline"]["macro_f1"])
        self.assertGreaterEqual(report["holdout"]["macro_f1"], 0.75)
        self.assertTrue(report["kept"])
        profile = analyze("Envoyer le tutoriel aux personnes en formation.")
        self.assertEqual(profile.intent, "nurture")


if __name__ == "__main__":
    unittest.main()
