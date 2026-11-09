"""Classifieur d'intention : Naive Bayes contre la baseline par mots-clés.

Le modèle n'est conservé que s'il dépasse les mots-clés sur le jeu de test.
"""

from __future__ import annotations

import csv
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from trustcampaign.core.nlp import keyword_intent
from trustcampaign.core.runtime import project_root

INTENTS = ("acquisition", "nurture", "retention", "upsell", "winback")
_TOKEN = re.compile(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'-]*")
_ALPHA = 1.0


def dataset_path() -> Path:
    return project_root() / "data" / "eval_intents.csv"


def model_path() -> Path:
    return project_root() / "data" / "intent_nb.json"


@dataclass
class IntentModel:
    priors: dict[str, float]
    counts: dict[str, dict[str, int]]
    totals: dict[str, int]
    vocab: int

    def predict(self, text: str) -> str:
        tokens = _tokens(text)
        if not tokens or self.vocab == 0:
            return "unknown"
        known = _vocab_of(self)
        best_label = "unknown"
        best_score = -math.inf
        for label in INTENTS:
            prior = self.priors.get(label, 0.0)
            if prior <= 0:
                continue
            score = math.log(prior)
            total = self.totals[label]
            table = self.counts[label]
            for token in tokens:
                if token not in known:
                    continue
                score += math.log((table.get(token, 0) + _ALPHA) / (total + _ALPHA * self.vocab))
            if score > best_score:
                best_score = score
                best_label = label
        return best_label

    def to_dict(self) -> dict:
        return {
            "priors": self.priors,
            "counts": self.counts,
            "totals": self.totals,
            "vocab": self.vocab,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> IntentModel:
        return cls(
            priors={key: float(value) for key, value in payload["priors"].items()},
            counts={key: {token: int(count) for token, count in table.items()} for key, table in payload["counts"].items()},
            totals={key: int(value) for key, value in payload["totals"].items()},
            vocab=int(payload["vocab"]),
        )


def train(rows: list[dict[str, str]]) -> IntentModel:
    documents = [row for row in rows if row["intent"] in INTENTS and _tokens(row["text"])]
    if not documents:
        raise ValueError("Aucun brief d'entraînement.")
    counts = {label: {} for label in INTENTS}
    totals = {label: 0 for label in INTENTS}
    docs = {label: 0 for label in INTENTS}
    vocab: set[str] = set()
    for row in documents:
        docs[row["intent"]] += 1
        seen: dict[str, int] = {}
        for token in _tokens(row["text"]):
            seen[token] = seen.get(token, 0) + 1
        for token, count in seen.items():
            vocab.add(token)
            counts[row["intent"]][token] = counts[row["intent"]].get(token, 0) + count
            totals[row["intent"]] += count
    n_docs = sum(docs.values())
    priors = {label: docs[label] / n_docs for label in INTENTS}
    return IntentModel(priors=priors, counts=counts, totals=totals, vocab=len(vocab))


def load_rows(path: Path | None = None) -> list[dict[str, str]]:
    source = path or dataset_path()
    with source.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    cleaned: list[dict[str, str]] = []
    for index, row in enumerate(rows, start=2):
        text = (row.get("text") or "").strip()
        intent = (row.get("intent") or "").strip()
        split = (row.get("split") or "").strip()
        if not text or intent not in INTENTS or split not in {"train", "test", "holdout"}:
            raise ValueError(f"Ligne {index} invalide dans {source.name}")
        cleaned.append({"text": text, "intent": intent, "split": split})
    return cleaned


def score(rows: list[dict[str, str]], predict) -> dict:
    labels = list(INTENTS)
    per_label: dict[str, dict[str, float | int]] = {}
    predictions = [(row["intent"], predict(row["text"])) for row in rows]
    for label in labels:
        tp = sum(1 for expected, predicted in predictions if expected == label and predicted == label)
        fp = sum(1 for expected, predicted in predictions if expected != label and predicted == label)
        fn = sum(1 for expected, predicted in predictions if expected == label and predicted != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_label[label] = {"precision": precision, "recall": recall, "f1": f1, "support": tp + fn}
    correct = sum(1 for expected, predicted in predictions if expected == predicted)
    macro = sum(float(per_label[label]["f1"]) for label in labels) / len(labels)
    return {
        "n": len(predictions),
        "accuracy": correct / len(predictions) if predictions else 0.0,
        "macro_f1": macro,
        "per_label": per_label,
    }


def compare_and_adopt(rows: list[dict[str, str]] | None = None) -> dict:
    samples = rows if rows is not None else load_rows()
    train_rows = [row for row in samples if row["split"] == "train"]
    test_rows = [row for row in samples if row["split"] == "test"]
    holdout_rows = [row for row in samples if row["split"] == "holdout"]
    model = train(train_rows)
    baseline = score(test_rows, keyword_intent)
    learned = score(test_rows, model.predict)
    holdout = score(holdout_rows, model.predict) if holdout_rows else None
    holdout_baseline = score(holdout_rows, keyword_intent) if holdout_rows else None
    kept = learned["macro_f1"] > baseline["macro_f1"]
    path = model_path()
    if kept:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(model.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    elif path.exists():
        path.unlink()
    return {
        "train": len(train_rows),
        "test": len(test_rows),
        "baseline": baseline,
        "model": learned,
        "holdout": holdout,
        "holdout_baseline": holdout_baseline,
        "kept": kept,
    }


def predict_saved(text: str) -> str | None:
    path = model_path()
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    return IntentModel.from_dict(payload).predict(text)


def format_intent_report(report: dict) -> str:
    lines = [
        "Intention : mots-clés vs Naive Bayes",
        f"Train : {report['train']}    test : {report['test']}",
        "",
        f"{'Modèle':<16} {'F1 macro':>10} {'Exactitude':>12}",
        f"{'mots-clés':<16} {report['baseline']['macro_f1']:>10.3f} {report['baseline']['accuracy']:>12.3f}",
        f"{'naive bayes':<16} {report['model']['macro_f1']:>10.3f} {report['model']['accuracy']:>12.3f}",
        "",
        "Naive Bayes retenu." if report["kept"] else "Mots-clés conservés.",
        "",
    ]
    if report.get("holdout") and report.get("holdout_baseline"):
        lines.append(
            "Phrases nouvelles (hors entraînement) : "
            f"mots-clés {report['holdout_baseline']['macro_f1']:.3f}    "
            f"naive bayes {report['holdout']['macro_f1']:.3f}"
        )
        lines.append("")
    lines.append(f"{'Intention':<14} {'F1 mots-clés':>13} {'F1 modèle':>10}")
    for label in INTENTS:
        lines.append(
            f"{label:<14} {report['baseline']['per_label'][label]['f1']:>13.3f} "
            f"{report['model']['per_label'][label]['f1']:>10.3f}"
        )
    return "\n".join(lines)


def _tokens(text: str) -> list[str]:
    return [token.casefold() for token in _TOKEN.findall(text or "") if len(token) >= 3]


def _vocab_of(model: IntentModel) -> set[str]:
    vocab: set[str] = set()
    for table in model.counts.values():
        vocab.update(table)
    return vocab
