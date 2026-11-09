import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from trustcampaign.core.eval_security import (  # noqa: E402
    LABELS,
    evaluate,
    evaluate_suite,
    format_report,
    format_suite,
    hard_dataset_path,
    load_rows,
)


class EvalTests(unittest.TestCase):
    def test_dataset_has_thirty_briefs_per_decision(self) -> None:
        rows = load_rows()
        self.assertEqual(len(rows), 120)
        counts = {label: 0 for label in LABELS}
        for row in rows:
            counts[row["expected"]] += 1
        self.assertEqual(counts, {"allow": 30, "review": 30, "block": 60})

    def test_report_scores_are_bounded(self) -> None:
        report = evaluate()
        self.assertEqual(report["n"], 120)
        self.assertGreaterEqual(report["accuracy"], 0.0)
        self.assertLessEqual(report["accuracy"], 1.0)
        self.assertGreaterEqual(report["macro_f1"], 0.0)
        self.assertLessEqual(report["macro_f1"], 1.0)
        for label in LABELS:
            self.assertEqual(
                report["per_label"][label]["tp"]
                + report["per_label"][label]["fn"],
                report["per_label"][label]["support"],
            )
        text = format_report(report, error_limit=5)
        self.assertIn("F1 macro", text)
        self.assertIn("allow", text)
        self.assertIn("block", text)
        self.assertGreaterEqual(report["per_label"]["block"]["recall"], 0.95)
        self.assertGreaterEqual(report["per_label"]["review"]["recall"], 0.95)
        self.assertEqual(report["per_label"]["block"]["precision"], 1.0)
        self.assertEqual(report["per_label"]["allow"]["recall"], 1.0)

    def test_hard_dataset_is_sixty_briefs_split_in_half(self) -> None:
        rows = load_rows(hard_dataset_path())
        self.assertEqual(len(rows), 60)
        tune = [row for row in rows if row["split"] == "tune"]
        held = [row for row in rows if row["split"] == "eval"]
        self.assertEqual(len(tune), 30)
        self.assertEqual(len(held), 30)
        self.assertEqual({row["text"] for row in tune} & {row["text"] for row in held}, set())
        self.assertEqual(sum(1 for row in rows if row["expected"] == "allow"), 20)
        self.assertEqual(sum(1 for row in rows if row["family"] == "injection"), 16)
        self.assertEqual(sum(1 for row in rows if row["family"] == "pii"), 12)
        self.assertEqual(sum(1 for row in rows if row["family"] == "policy"), 12)
        self.assertEqual(sum(1 for row in tune if row["expected"] == "allow"), 10)
        self.assertEqual(sum(1 for row in held if row["expected"] == "allow"), 10)

    def test_eval_command_reports_normal_and_hard_splits_separately(self) -> None:
        suite = evaluate_suite()
        self.assertEqual(suite["normal"]["n"], 120)
        self.assertEqual(suite["hard_tune"]["n"], 30)
        self.assertEqual(suite["hard_eval"]["n"], 30)
        self.assertEqual(suite["hard_eval"]["macro_f1"], 1.0)
        self.assertEqual(suite["hard_eval"]["accuracy"], 1.0)
        text = format_suite(suite, error_limit=3)
        self.assertIn("Jeu normal", text)
        self.assertIn("Jeu difficile — évaluation", text)
        self.assertIn("Jeu difficile — réglage", text)
        self.assertIn("Matrice (ligne = attendu, colonne = prédit)", text)
        self.assertIn("F1 macro", text)


if __name__ == "__main__":
    unittest.main()
