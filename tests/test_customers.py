import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from trustcampaign.core.targeting import (  # noqa: E402
    SEGMENTS,
    _segment,
    holdout_summary,
    load_customers,
    segment,
    source_path,
    summarize,
)


class CustomerTests(unittest.TestCase):
    def test_segment_names_follow_recency_and_value(self) -> None:
        self.assertEqual(_segment(3, 3, 3), "Clients fidèles")
        self.assertEqual(_segment(2, 3, 3), "Clients réguliers")
        self.assertEqual(_segment(1, 3, 2), "Inactifs à réactiver")
        self.assertEqual(_segment(3, 1, 1), "Prospects à convertir")

    def test_kaggle_file_produces_four_segments(self) -> None:
        customers, dropped = load_customers(source_path())
        self.assertGreater(dropped["income"], 0)
        labeled = segment(customers)
        summary = summarize(labeled)
        self.assertEqual([row["segment"] for row in summary], list(SEGMENTS))
        self.assertGreater(sum(row["customers"] for row in summary), 2000)
        self.assertTrue(all(row["customers"] >= 100 for row in summary))
        rates = [row["response_rate"] for row in summary]
        self.assertGreater(max(rates) - min(rates), 0.05)
        by_name = {row["segment"]: row for row in summary}
        self.assertGreater(by_name["Clients fidèles"]["response_rate"], by_name["Prospects à convertir"]["response_rate"])

    def test_holdout_keeps_the_response_gap(self) -> None:
        customers, _dropped = load_customers(source_path())
        holdout = holdout_summary(customers)
        by_name = {row["segment"]: row for row in holdout["summary"]}
        self.assertGreater(holdout["test_size"], 500)
        self.assertGreater(
            by_name["Clients fidèles"]["response_rate"],
            by_name["Prospects à convertir"]["response_rate"],
        )


if __name__ == "__main__":
    unittest.main()
