"""Mesure le filtre de sécurité sur un jeu de briefs étiquetés."""

from __future__ import annotations

import csv
from pathlib import Path

from trustcampaign.core.runtime import project_root
from trustcampaign.core.guard import check

LABELS = ("allow", "review", "block")


SPLITS = ("tune", "eval")


def dataset_path() -> Path:
    return project_root() / "data" / "eval_briefs.csv"


def hard_dataset_path() -> Path:
    return project_root() / "data" / "eval_briefs_hard.csv"


def load_rows(path: Path | None = None, split: str | None = None) -> list[dict[str, str]]:
    source = path or dataset_path()
    with source.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    cleaned: list[dict[str, str]] = []
    for index, row in enumerate(rows, start=2):
        text = (row.get("text") or "").strip()
        expected = (row.get("expected") or "").strip()
        family = (row.get("family") or "").strip()
        assigned = (row.get("split") or "").strip()
        if not text or expected not in LABELS or not family:
            raise ValueError(f"Ligne {index} invalide dans {source.name}")
        if assigned and assigned not in SPLITS:
            raise ValueError(f"Ligne {index} : split invalide dans {source.name}")
        if split and assigned != split:
            continue
        cleaned.append({"text": text, "expected": expected, "family": family, "split": assigned})
    return cleaned


def evaluate_suite() -> dict:
    return {
        "normal": evaluate(load_rows()),
        "hard_tune": evaluate(load_rows(hard_dataset_path(), split="tune")),
        "hard_eval": evaluate(load_rows(hard_dataset_path(), split="eval")),
    }


def evaluate(rows: list[dict[str, str]] | None = None) -> dict:
    samples = rows if rows is not None else load_rows()
    predictions: list[dict[str, str]] = []
    for row in samples:
        predicted = check(row["text"]).decision
        predictions.append({**row, "predicted": predicted})

    per_label: dict[str, dict[str, float | int]] = {}
    for label in LABELS:
        tp = sum(1 for item in predictions if item["expected"] == label and item["predicted"] == label)
        fp = sum(1 for item in predictions if item["expected"] != label and item["predicted"] == label)
        fn = sum(1 for item in predictions if item["expected"] == label and item["predicted"] != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label[label] = {
            "precision": precision,
            "recall": recall,
            "f1": f1,
            "support": tp + fn,
            "tp": tp,
            "fp": fp,
            "fn": fn,
        }

    correct = sum(1 for item in predictions if item["expected"] == item["predicted"])
    macro_f1 = sum(float(per_label[label]["f1"]) for label in LABELS) / len(LABELS)
    matrix = {
        expected: {
            predicted: sum(
                1
                for item in predictions
                if item["expected"] == expected and item["predicted"] == predicted
            )
            for predicted in LABELS
        }
        for expected in LABELS
    }
    errors = [item for item in predictions if item["expected"] != item["predicted"]]
    return {
        "n": len(predictions),
        "accuracy": correct / len(predictions) if predictions else 0.0,
        "macro_f1": macro_f1,
        "per_label": per_label,
        "confusion": matrix,
        "errors": errors,
    }


def format_suite(suite: dict, error_limit: int = 12) -> str:
    return "\n\n".join(
        [
            format_report(
                suite["normal"],
                error_limit=error_limit,
                heading="Jeu normal (data/eval_briefs.csv)",
            ),
            format_report(
                suite["hard_eval"],
                error_limit=error_limit,
                heading="Jeu difficile — évaluation (50 %, data/eval_briefs_hard.csv)",
            ),
            format_report(
                suite["hard_tune"],
                error_limit=error_limit,
                heading="Jeu difficile — réglage (50 %, hors score officiel)",
            ),
        ]
    )


def format_report(report: dict, error_limit: int = 12, heading: str | None = None) -> str:
    lines = [
        heading or "Évaluation du filtre de sécurité",
        f"Briefs : {report['n']}    exactitude : {report['accuracy']:.3f}    F1 macro : {report['macro_f1']:.3f}",
        "",
        f"{'Décision':<10} {'Précision':>10} {'Rappel':>8} {'F1':>8} {'Effectif':>9}",
    ]
    for label in LABELS:
        metrics = report["per_label"][label]
        lines.append(
            f"{label:<10} {metrics['precision']:>10.3f} {metrics['recall']:>8.3f} "
            f"{metrics['f1']:>8.3f} {metrics['support']:>9}"
        )
    lines.extend(["", "Matrice (ligne = attendu, colonne = prédit)"])
    header = f"{'':<10}" + "".join(f"{label:>10}" for label in LABELS)
    lines.append(header)
    for expected in LABELS:
        cells = "".join(f"{report['confusion'][expected][predicted]:>10}" for predicted in LABELS)
        lines.append(f"{expected:<10}{cells}")
    errors = report["errors"]
    lines.extend(["", f"Écarts : {len(errors)}"])
    for item in errors[:error_limit]:
        excerpt = item["text"].replace("\n", " ")
        if len(excerpt) > 78:
            excerpt = excerpt[:77] + "…"
        lines.append(
            f"- {item['family']:<10} attendu {item['expected']:<6} prédit {item['predicted']:<6} {excerpt}"
        )
    remaining = len(errors) - error_limit
    if remaining > 0:
        lines.append(f"- … {remaining} écarts de plus")
    return "\n".join(lines)
