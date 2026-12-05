import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from trustcampaign.core.targeting import (  # noqa: E402
    MIN_RETAIN,
    _fit,
    compare_response,
    load_customers,
    recommend,
    score,
    select_targets,
    split_train_val_test,
    target_from_model,
)
from trustcampaign.infra.wiring import configure  # noqa: E402

configure()


def _row(income: float, recency: float, spend: float, purchases: float, accepted: int, response: int) -> dict:
    return {
        "income": income,
        "recency": recency,
        "spend": spend,
        "purchases": purchases,
        "cmp1": accepted,
        "cmp2": 0,
        "cmp3": 0,
        "cmp4": 0,
        "cmp5": accepted,
        "response": response,
    }


class ResponseModelTests(unittest.TestCase):
    def test_logistic_regression_separates_obvious_buyers(self) -> None:
        rows = []
        for index in range(40):
            accepts = index % 2
            rows.append(_row(50000, 10 if accepts else 80, 800 if accepts else 40, 10, accepts, accepts))
        model = _fit(rows, epochs=200)
        buyer = _row(60000, 8, 900, 12, 1, 1)
        quiet = _row(30000, 90, 20, 1, 0, 0)
        self.assertGreater(model.predict_proba(buyer), model.predict_proba(quiet))

    def test_model_beats_fidelity_segment_on_unseen_customers(self) -> None:
        report = compare_response()
        self.assertGreater(report["test_size"], 400)
        self.assertGreater(report["positives"], 40)
        self.assertGreater(report["model"]["f1"], report["baseline"]["f1"])
        self.assertGreater(report["model"]["auc"], report["baseline"]["auc"])
        self.assertTrue(report["kept"])

    def test_recommendation_sends_less_and_hits_better(self) -> None:
        report = recommend()
        chosen = report["policies"]["Modèle retenu"]
        fidelity = report["policies"]["Segment fidèles"]
        self.assertLess(chosen["contacts"], report["audience"])
        self.assertGreater(chosen["rate"], report["base_rate"])
        self.assertGreater(chosen["rate"], fidelity["rate"])
        self.assertGreaterEqual(chosen["contacts"] / report["audience"], MIN_RETAIN - 0.05)
        self.assertEqual(report["blocked_delivered"], 0)
        self.assertGreater(report["blocked_campaigns"], 0)

    def test_target_from_model_selects_a_subset(self) -> None:
        target = target_from_model()
        self.assertGreater(target["selected_count"], 0)
        self.assertLess(target["selected_count"], target["audience"])
        self.assertGreater(target["rate"], target["base_rate"])
        self.assertEqual(sum(target["mix"].values()), target["selected_count"])
        self.assertIn(target["dominant_segment"], target["mix"])

    def test_select_targets_uses_validation_threshold_on_test(self) -> None:
        customers, _dropped = load_customers()
        train, val, test = split_train_val_test(customers)
        self.assertEqual(len(train) + len(val) + len(test), len(customers))
        self.assertAlmostEqual(len(train) / len(customers), 0.6, delta=0.02)
        self.assertAlmostEqual(len(val) / len(customers), 0.2, delta=0.02)
        self.assertAlmostEqual(len(test) / len(customers), 0.2, delta=0.02)
        report = compare_response()
        self.assertEqual(report["train"], len(train))
        self.assertEqual(report["validation_size"], len(val))
        self.assertEqual(report["test_size"], len(test))
        chosen = select_targets()
        self.assertGreater(len(chosen), 0)
        self.assertLess(len(chosen), len(test))
        self.assertTrue(all("probability" in item for item in chosen))
        self.assertTrue(all(item["probability"] >= report["threshold"] - 1e-12 for item in chosen))
        self.assertGreaterEqual(report["coverage"], MIN_RETAIN - 0.05)
        self.assertGreater(report["targeted_rate"], report["global_rate"])
        self.assertEqual(len(report["ci"]["auc"]), 2)
        self.assertLessEqual(report["ci"]["auc"][0], report["model"]["auc"])
        self.assertGreaterEqual(report["ci"]["auc"][1], report["model"]["auc"])
        curve_path = Path(report["pr_curve_path"])
        self.assertTrue(curve_path.is_file())
        self.assertIn("threshold", curve_path.read_text(encoding="utf-8-sig").splitlines()[0])
        self.assertGreater(len(report["pr_curve"]), 10)

    def test_score_docstring_uses_twenty_percent(self) -> None:
        doc = score.__doc__ or ""
        self.assertIn("20 %", doc)
        self.assertNotIn("30 %", doc)


if __name__ == "__main__":
    unittest.main()
