"""Ciblage : segments Kaggle et probabilité de réponse.

API : segment(df), score(df), select_targets(df, seuil).
"""

from __future__ import annotations

import csv
import json
import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from trustcampaign.core.runtime import exports, models, project_root, require

_SPEND = (
    "MntWines",
    "MntFruits",
    "MntMeatProducts",
    "MntFishProducts",
    "MntSweetProducts",
    "MntGoldProds",
)
_PURCHASES = ("NumWebPurchases", "NumCatalogPurchases", "NumStorePurchases")
_CAMPAIGNS = ("AcceptedCmp1", "AcceptedCmp2", "AcceptedCmp3", "AcceptedCmp4", "AcceptedCmp5")

SEGMENTS = (
    "Clients fidèles",
    "Clients réguliers",
    "Inactifs à réactiver",
    "Prospects à convertir",
)
SPLIT_SEED = 7
TRAIN_FRACTION = 0.6
VAL_FRACTION = 0.2
MIN_RETAIN = 0.10
BOOTSTRAP_DRAWS = 1000
BOOTSTRAP_SEED = 7


def source_path() -> Path:
    return project_root() / "data" / "marketing_campaign.csv"


def load_customers(path: Path | None = None) -> tuple[list[dict], dict[str, int]]:
    source = path or source_path()
    with source.open(encoding="utf-8", newline="") as handle:
        sample = handle.read(400)
        handle.seek(0)
        delimiter = "\t" if sample.count("\t") > sample.count(",") else ","
        rows = list(csv.DictReader(handle, delimiter=delimiter))
    kept: list[dict] = []
    dropped = {"income": 0, "age": 0}
    for row in rows:
        income = _number(row.get("Income"))
        year = _number(row.get("Year_Birth"))
        if income is None:
            dropped["income"] += 1
            continue
        if year is None or year < 1940:
            dropped["age"] += 1
            continue
        kept.append(
            {
                "customer_id": (row.get("ID") or "").strip(),
                "income": income,
                "recency": _number(row.get("Recency")) or 0,
                "spend": sum(_number(row.get(column)) or 0 for column in _SPEND),
                "purchases": sum(_number(row.get(column)) or 0 for column in _PURCHASES),
                "accepted_campaigns": sum(int(_number(row.get(column)) or 0) for column in _CAMPAIGNS),
                "cmp1": int(_number(row.get("AcceptedCmp1")) or 0),
                "cmp2": int(_number(row.get("AcceptedCmp2")) or 0),
                "cmp3": int(_number(row.get("AcceptedCmp3")) or 0),
                "cmp4": int(_number(row.get("AcceptedCmp4")) or 0),
                "cmp5": int(_number(row.get("AcceptedCmp5")) or 0),
                "response": int(_number(row.get("Response")) or 0),
            }
        )
    return kept, dropped


def assign_segments(customers: list[dict]) -> list[dict]:
    if not customers:
        return []
    return _apply(customers, _cuts(customers))


def segment(df: list[dict]) -> list[dict]:
    """Ajoute le segment RFM. N'utilise pas la colonne Response."""
    return assign_segments(df)


def split_customers(
    customers: list[dict],
    fraction: float = 0.7,
    seed: int = SPLIT_SEED,
) -> tuple[list[dict], list[dict]]:
    """Découpe stable : la première partie sert à apprendre, la seconde à mesurer."""
    shuffled = list(customers)
    random.Random(seed).shuffle(shuffled)
    cut = max(1, int(len(shuffled) * fraction))
    return shuffled[:cut], shuffled[cut:]


def split_train_val_test(
    customers: list[dict],
    seed: int = SPLIT_SEED,
    train_fraction: float = TRAIN_FRACTION,
    val_fraction: float = VAL_FRACTION,
) -> tuple[list[dict], list[dict], list[dict]]:
    """Train 60 %, validation 20 %, test 20 %, graine fixe."""
    shuffled = list(customers)
    random.Random(seed).shuffle(shuffled)
    total = len(shuffled)
    if total < 3:
        return shuffled, [], []
    n_train = max(1, int(total * train_fraction))
    n_val = max(1, int(total * val_fraction))
    if n_train + n_val >= total:
        n_val = max(1, total - n_train - 1)
    train = shuffled[:n_train]
    val = shuffled[n_train : n_train + n_val]
    test = shuffled[n_train + n_val :]
    return train, val, test


def holdout_summary(customers: list[dict], fraction: float = 0.7, seed: int = 7) -> dict:
    """Seuils appris sur une partie des clients, taux de réponse mesuré sur le reste."""
    train, test = split_customers(customers, fraction, seed)
    labeled = _apply(test, _cuts(train))
    return {"test_size": len(test), "summary": summarize(labeled)}


def summarize(customers: list[dict]) -> list[dict]:
    rows = []
    for segment in SEGMENTS:
        group = [item for item in customers if item["segment"] == segment]
        size = len(group)
        responded = sum(item["response"] for item in group)
        rows.append(
            {
                "segment": segment,
                "customers": size,
                "responded": responded,
                "response_rate": responded / size if size else 0.0,
                "avg_income": _mean(item["income"] for item in group),
                "avg_spend": _mean(item["spend"] for item in group),
                "avg_recency": _mean(item["recency"] for item in group),
                "avg_purchases": _mean(item["purchases"] for item in group),
            }
        )
    return rows


def export_segments(customers: list[dict], summary: list[dict], folder: Path | None = None) -> list[Path]:
    target = folder or exports()
    target.mkdir(parents=True, exist_ok=True)
    customers_path = target / "customers_segmented.csv"
    summary_path = target / "segment_performance.csv"
    _write(
        customers_path,
        (
            "customer_id",
            "segment",
            "income",
            "recency",
            "spend",
            "purchases",
            "accepted_campaigns",
            "response",
        ),
        customers,
    )
    _write(
        summary_path,
        (
            "segment",
            "customers",
            "responded",
            "response_rate",
            "avg_income",
            "avg_spend",
            "avg_recency",
            "avg_purchases",
        ),
        summary,
    )
    return [summary_path, customers_path]


def build_report(path: Path | None = None) -> dict:
    customers, dropped = load_customers(path)
    labeled = assign_segments(customers)
    summary = summarize(labeled)
    files = export_segments(labeled, summary)
    return {
        "kept": len(labeled),
        "dropped": dropped,
        "summary": summary,
        "holdout": holdout_summary(customers),
        "files": files,
    }


def format_customer_report(report: dict) -> str:
    dropped = report["dropped"]
    lines = [
        "Clients Kaggle — qui répond à une campagne",
        (
            f"Retenus : {report['kept']}    "
            f"revenu manquant : {dropped['income']}    âge aberrant : {dropped['age']}"
        ),
        "",
        f"{'Segment':<24} {'Clients':>8} {'Réponse':>9} {'Dépense':>10} {'Récence':>8}",
    ]
    for row in report["summary"]:
        lines.append(
            f"{row['segment']:<24} {row['customers']:>8} {row['response_rate'] * 100:>8.1f}% "
            f"{row['avg_spend']:>10.0f} {row['avg_recency']:>8.0f}"
        )
    lines.extend(["", "Contrôle sur 30 % de clients non utilisés pour les seuils"])
    for row in report["holdout"]["summary"]:
        lines.append(
            f"{row['segment']:<24} {row['customers']:>8} {row['response_rate'] * 100:>8.1f}%"
        )
    lines.extend(["", "Exports Power BI"])
    lines.extend(f"  {path}" for path in report["files"])
    return "\n".join(lines)


def _cuts(customers: list[dict]) -> dict[str, tuple[float, float]]:
    return {
        "recency": (
            _percentile([item["recency"] for item in customers], 0.33),
            _percentile([item["recency"] for item in customers], 0.66),
        ),
        "purchases": (
            _percentile([item["purchases"] for item in customers], 0.33),
            _percentile([item["purchases"] for item in customers], 0.66),
        ),
        "spend": (
            _percentile([item["spend"] for item in customers], 0.33),
            _percentile([item["spend"] for item in customers], 0.66),
        ),
    }


def _apply(customers: list[dict], cuts: dict[str, tuple[float, float]]) -> list[dict]:
    labeled = []
    for item in customers:
        recency_score = _rfm_band(item["recency"], *cuts["recency"], higher_is_better=False)
        frequency_score = _rfm_band(item["purchases"], *cuts["purchases"], higher_is_better=True)
        monetary_score = _rfm_band(item["spend"], *cuts["spend"], higher_is_better=True)
        labeled.append({**item, "segment": _segment(recency_score, frequency_score, monetary_score)})
    return labeled


def _segment(recency: int, frequency: int, monetary: int) -> str:
    engaged = frequency >= 2 and monetary >= 2
    if engaged and recency == 3:
        return "Clients fidèles"
    if engaged and recency == 2:
        return "Clients réguliers"
    if recency == 1 and (frequency >= 2 or monetary >= 2):
        return "Inactifs à réactiver"
    return "Prospects à convertir"


def _rfm_band(value: float, low: float, high: float, higher_is_better: bool) -> int:
    if higher_is_better:
        if value >= high:
            return 3
        if value >= low:
            return 2
        return 1
    if value <= low:
        return 3
    if value <= high:
        return 2
    return 1


def _percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _number(value: object) -> float | None:
    text = str(value or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _mean(values) -> float:
    items = list(values)
    if not items:
        return 0.0
    return sum(items) / len(items)


def _write(path: Path, columns: tuple[str, ...], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: _csv(row.get(column)) for column in columns})


def _csv(value: object) -> object:
    if isinstance(value, float):
        return f"{value:.6f}" if not float(value).is_integer() else f"{value:.0f}"
    return value


FEATURES = ("income", "recency", "spend", "purchases", "cmp1", "cmp2", "cmp3", "cmp4", "cmp5")
TENANT_FEATURES = (
    "revenu",
    "depenses",
    "dernier_achat",
    "annee_naissance",
    "segment_code",
    "jours_depuis_reponse",
)
_FIDELITY = "Clients fidèles"
DEMO_TENANT = "demo"
MIN_LABELED = 200
ESTIMATION_NOTE = "estimation sur données de démonstration"
BADGE_KAGGLE = "Benchmark Kaggle"
BADGE_ESTIMATION = "Estimation, modèle de démonstration"
BADGE_TENANT = "Modèle de votre organisation"


def model_badge(tenant_id: str, labeled_count: int = 0) -> dict:
    """Libellé permanent du modèle de ciblage pour ce tenant."""
    tenant = (tenant_id or "").strip() or DEMO_TENANT
    if tenant == DEMO_TENANT:
        return {"code": "kaggle", "label": BADGE_KAGGLE}
    if int(labeled_count or 0) >= MIN_LABELED:
        return {"code": "tenant", "label": BADGE_TENANT}
    return {"code": "estimation", "label": BADGE_ESTIMATION}
_KAGGLE_BUNDLE: dict | None = None
_KNOWN_SEGMENTS = SEGMENTS + ("Prospects chauds", "Inactifs 90j", "Décideurs mid-market")

def score(df: list[dict] | None = None) -> list[float]:
    """Probabilités de réponse sur les 20 % de clients non vus."""
    return list(_score_holdout(df)["model_scores"])


def select_targets(df: list[dict] | None = None, seuil: float | None = None) -> list[dict]:
    """Contacts du test dont p >= seuil (seuil choisi sur la validation)."""
    scored = _score_holdout(df)
    threshold = scored["threshold"] if seuil is None else seuil
    return [
        {**item, "probability": probability}
        for item, probability in zip(scored["labeled"], scored["model_scores"])
        if probability >= threshold
    ]



@dataclass
class ResponseModel:
    means: list[float]
    stds: list[float]
    weights: list[float]
    threshold: float
    features: tuple[str, ...] = field(default_factory=lambda: FEATURES)

    def predict_proba(self, customer: dict) -> float:
        total = self.weights[0]
        for index, name in enumerate(self.features):
            scaled = (float(customer[name]) - self.means[index]) / self.stds[index]
            total += self.weights[index + 1] * scaled
        return _sigmoid(total)

    def predict(self, customer: dict) -> int:
        return 1 if self.predict_proba(customer) >= self.threshold else 0

    def to_dict(self) -> dict:
        return {
            "features": list(self.features),
            "means": self.means,
            "stds": self.stds,
            "weights": self.weights,
            "threshold": self.threshold,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> ResponseModel:
        names = payload.get("features") or FEATURES
        return cls(
            means=[float(value) for value in payload["means"]],
            stds=[float(value) for value in payload["stds"]],
            weights=[float(value) for value in payload["weights"]],
            threshold=float(payload["threshold"]),
            features=tuple(str(name) for name in names),
        )


def compare_response(customers: list[dict] | None = None) -> dict:
    scored = _score_holdout(customers)
    actual = scored["actual"]
    scores = scored["model_scores"]
    predicted = scored["model_pred"]
    baseline = _metrics(actual, scored["baseline_pred"], scored["baseline_scores"])
    learned = _metrics(actual, predicted, scores)
    kept = learned["f1"] > baseline["f1"]
    path = project_root() / "data" / "response_model.json"
    if kept:
        path.write_text(json.dumps(scored["model"].to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
    elif path.exists():
        path.unlink()
    everyone = _policy(actual, [1] * len(actual))
    targeted = _policy(actual, predicted)
    curve = _precision_recall_curve(actual, scores)
    curve_path = _export_precision_recall(curve)
    intervals = _bootstrap_metrics(actual, scores, scored["threshold"])
    return {
        "train": scored["train"],
        "validation_size": scored["validation_size"],
        "test_size": len(actual),
        "positives": sum(actual),
        "baseline": baseline,
        "model": learned,
        "kept": kept,
        "threshold": scored["threshold"],
        "global_rate": everyone["rate"],
        "targeted_rate": targeted["rate"],
        "targeted_contacts": targeted["contacts"],
        "targeted_hits": targeted["hits"],
        "coverage": targeted["contacts"] / len(actual) if actual else 0.0,
        "pr_curve": curve,
        "pr_curve_path": str(curve_path),
        "ci": intervals,
    }


def recommend(customers: list[dict] | None = None) -> dict:
    """Décision de ciblage sur les clients non vus, plus le verrou des campagnes bloquées."""
    scored = _score_holdout(customers)
    actual = scored["actual"]
    audience = len(actual)
    responders = sum(actual)
    policies = {
        "Écrire à tous": _policy(actual, [1] * audience),
        "Segment fidèles": _policy(actual, scored["baseline_pred"]),
        "Modèle retenu": _policy(actual, scored["model_pred"]),
    }
    chosen = policies["Modèle retenu"]
    fidelity = policies["Segment fidèles"]
    everyone = policies["Écrire à tous"]
    blocked = _blocked_campaigns()
    report = {
        "audience": audience,
        "responders": responders,
        "base_rate": responders / audience if audience else 0.0,
        "threshold": scored["threshold"],
        "policies": policies,
        "contacts_saved_vs_all": everyone["contacts"] - chosen["contacts"],
        "contacts_saved_vs_fidelity": fidelity["contacts"] - chosen["contacts"],
        "extra_hits_vs_fidelity": chosen["hits"] - fidelity["hits"],
        "lift_vs_base": (chosen["rate"] / everyone["rate"]) if everyone["rate"] else 0.0,
        "blocked_campaigns": blocked["count"],
        "blocked_delivered": blocked["delivered"],
    }
    _export_recommendation(report)
    return report


def format_recommendation(report: dict) -> str:
    chosen = report["policies"]["Modèle retenu"]
    fidelity = report["policies"]["Segment fidèles"]
    lines = [
        "Recommandation TrustCampaign",
        (
            f"Audience non vue : {report['audience']} clients, "
            f"{report['responders']} réponses ({report['base_rate'] * 100:.1f} %)."
        ),
        f"Décision : contacter seulement les clients dont la note dépasse {report['threshold']:.2f}.",
        "",
        f"{'Politique':<22} {'Envois':>8} {'Réponses':>10} {'Taux':>8}",
    ]
    for name, policy in report["policies"].items():
        lines.append(
            f"{name:<22} {policy['contacts']:>8} {policy['hits']:>10} {policy['rate'] * 100:>7.1f} %"
        )
    lines.extend(
        [
            "",
            (
                f"Par rapport à écrire à tous : {report['contacts_saved_vs_all']} envois en moins, "
                f"taux de réponse x{report['lift_vs_base']:.1f}."
            ),
            (
                f"Par rapport au segment fidèles : {report['contacts_saved_vs_fidelity']} envois en moins, "
                f"{report['extra_hits_vs_fidelity']} réponses justes en plus "
                f"({chosen['hits']} contre {fidelity['hits']})."
            ),
            (
                f"Contrôle : {report['blocked_campaigns']} campagne(s) bloquée(s), "
                f"{report['blocked_delivered']} message parti. Une note haute ne fait pas partir un message refusé."
            ),
            "",
            f"Export : {exports() / 'recommendation.csv'}",
        ]
    )
    return "\n".join(lines)


def target_from_model(customers: list[dict] | None = None) -> dict:
    """Clients non vus que le modèle retient, avec le segment dominant."""
    return _selection_from_scored(_score_holdout(customers))


def target_tenant(tenant_id: str | None = None, contacts: list[dict] | None = None) -> dict:
    """Cible les contacts du tenant, ou le jeu Kaggle pour le tenant démo."""
    from trustcampaign.core import runtime

    tenant = (tenant_id or runtime.current_tenant.get() or DEMO_TENANT).strip() or DEMO_TENANT
    if tenant == DEMO_TENANT:
        report = target_from_model()
        badge = model_badge(tenant, 0)
        report.update({
            "source": "kaggle-model",
            "estimation": False,
            "note": None,
            "tenant_id": tenant,
            "badge": badge["code"],
            "badge_label": badge["label"],
        })
        return report

    rows = contacts if contacts is not None else runtime.require("list_contacts")()
    rows, consent_excluded = _without_withdrawn_consent(rows)
    labeled_count = sum(1 for item in rows if _contact_label(item) is not None)
    if labeled_count < MIN_LABELED:
        mapped = [_from_store_contact(item) for item in rows]
        report = _select_with_demo_model(mapped)
        badge = model_badge(tenant, labeled_count)
        report.update(
            {
                "source": "demo-model",
                "estimation": True,
                "note": ESTIMATION_NOTE,
                "tenant_id": tenant,
                "labeled_count": labeled_count,
                "badge": badge["code"],
                "badge_label": badge["label"],
                "consent_excluded": consent_excluded,
            }
        )
        return report

    mapped = [_tenant_row(item) for item in rows]
    labeled = [item for item in mapped if item.get("response") is not None]
    report = _select_with_tenant_model(tenant, labeled, mapped)
    badge = model_badge(tenant, labeled_count)
    report.update(
        {
            "source": "tenant-model",
            "estimation": False,
            "note": None,
            "tenant_id": tenant,
            "labeled_count": labeled_count,
            "badge": badge["code"],
            "badge_label": badge["label"],
            "consent_excluded": consent_excluded,
        }
    )
    return report


def _score_holdout(customers: list[dict] | None) -> dict:
    global _KAGGLE_BUNDLE
    if customers is None:
        if _KAGGLE_BUNDLE is None:
            _KAGGLE_BUNDLE = _compute_holdout(load_customers()[0])
        return _KAGGLE_BUNDLE
    return _compute_holdout(customers)


def _compute_holdout(rows: list[dict]) -> dict:
    train, val, test = split_train_val_test(rows)
    model = _fit(train)
    val_scores = [model.predict_proba(item) for item in val]
    val_actual = [int(item["response"]) for item in val]
    threshold = _threshold_by_response_gain(val_actual, val_scores)
    model.threshold = threshold
    labeled = _apply(test, _cuts(train))
    actual = [int(item["response"]) for item in test]
    baseline_scores = [1.0 if item["segment"] == _FIDELITY else 0.0 for item in labeled]
    model_scores = [model.predict_proba(item) for item in test]
    return {
        "train": len(train),
        "validation_size": len(val),
        "train_rows": train,
        "model": model,
        "cuts": _cuts(train),
        "threshold": threshold,
        "labeled": labeled,
        "actual": actual,
        "baseline_scores": baseline_scores,
        "baseline_pred": [int(score) for score in baseline_scores],
        "model_scores": model_scores,
        "model_pred": [1 if score >= threshold else 0 for score in model_scores],
    }


def _selection_from_scored(scored: dict, audience: list[dict] | None = None) -> dict:
    selected = [
        item
        for item, chosen in zip(scored["labeled"], scored["model_pred"])
        if chosen
    ]
    mix: dict[str, int] = {}
    for item in selected:
        mix[item["segment"]] = mix.get(item["segment"], 0) + 1
    dominant = max(mix, key=mix.get) if mix else _FIDELITY
    hits = sum(int(item.get("response") or 0) for item in selected)
    pool = audience if audience is not None else scored["labeled"]
    responders = sum(int(item.get("response") or 0) for item in pool if item.get("response") is not None)
    return {
        "audience": len(pool),
        "responders": responders,
        "base_rate": responders / len(pool) if pool else 0.0,
        "selected_count": len(selected),
        "hits": hits,
        "rate": hits / len(selected) if selected else 0.0,
        "threshold": scored["threshold"],
        "mix": mix,
        "dominant_segment": dominant,
    }


def _select_with_demo_model(contacts: list[dict]) -> dict:
    if not contacts:
        return {
            "audience": 0,
            "responders": 0,
            "base_rate": 0.0,
            "selected_count": 0,
            "hits": 0,
            "rate": 0.0,
            "threshold": 0.6,
            "mix": {},
            "dominant_segment": _FIDELITY,
        }
    bundle = _score_holdout(None)
    return _score_contacts(contacts, bundle["model"], bundle["cuts"])


def _select_with_tenant_model(tenant_id: str, labeled: list[dict], contacts: list[dict]) -> dict:
    cv = _cross_validate(labeled, features=TENANT_FEATURES)
    model = _fit(labeled, features=TENANT_FEATURES)
    folder = models() / tenant_id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "response_model.json").write_text(
        json.dumps(model.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (folder / "cv.json").write_text(json.dumps(cv, ensure_ascii=False, indent=2), encoding="utf-8")
    report = _score_contacts(contacts, model, {}, resegment=False)
    report["cv"] = cv
    return report


def _score_contacts(
    contacts: list[dict],
    model: ResponseModel,
    cuts: dict,
    resegment: bool = True,
) -> dict:
    ready = [_with_features(item, model) for item in contacts]
    labeled = _apply(ready, cuts) if resegment and cuts else ready
    scores = [model.predict_proba(item) for item in labeled]
    predicted = [1 if score >= model.threshold else 0 for score in scores]
    if labeled and not any(predicted):
        keep_n = max(1, len(scores) // 5)
        order = sorted(range(len(scores)), key=lambda index: scores[index], reverse=True)
        predicted = [0] * len(scores)
        for index in order[:keep_n]:
            predicted[index] = 1
    return _selection_from_scored(
        {
            "labeled": labeled,
            "model_pred": predicted,
            "threshold": model.threshold,
            "actual": [int(item["response"] or 0) for item in labeled],
        },
        audience=labeled,
    )


def _without_withdrawn_consent(rows: list[dict]) -> tuple[list[dict], int]:
    """Retire les contacts qui ont un consentement explicitement retiré."""
    kept: list[dict] = []
    excluded = 0
    for item in rows:
        if "marketing_consent" in item and not item.get("marketing_consent"):
            excluded += 1
            continue
        kept.append(item)
    return kept, excluded


def _contact_label(item: dict) -> int | None:
    for key in ("a_repondu", "response"):
        value = item.get(key)
        if value is None or str(value) == "":
            continue
        if isinstance(value, bool):
            return int(value)
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
    return None


def _first_number(item: dict, *keys: str) -> float:
    for key in keys:
        value = item.get(key)
        if value in (None, ""):
            continue
        try:
            return float(value)
        except (TypeError, ValueError):
            continue
    return 0.0


def _segment_code(segment: str) -> float:
    if segment in _KNOWN_SEGMENTS:
        return float(_KNOWN_SEGMENTS.index(segment) + 1)
    return 0.0


def _days_since(value: object) -> float:
    text = str(value or "").strip()
    if not text:
        return 0.0
    parsed = None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                parsed = datetime.strptime(text[:10], fmt)
                break
            except ValueError:
                continue
    if parsed is None:
        return 0.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return max(0.0, float((datetime.now(timezone.utc) - parsed).days))


def _tenant_row(item: dict) -> dict:
    segment = str(item.get("segment") or "")
    label = _contact_label(item)
    return {
        "customer_id": str(item.get("contact_id") or item.get("customer_id") or ""),
        "revenu": _first_number(item, "revenu", "income"),
        "depenses": _first_number(item, "depenses", "spend"),
        "dernier_achat": _first_number(item, "dernier_achat", "derniere_achat", "recency"),
        "annee_naissance": _first_number(item, "annee_naissance"),
        "segment": segment,
        "segment_code": _segment_code(segment),
        "date_derniere_reponse": item.get("date_derniere_reponse"),
        "jours_depuis_reponse": _days_since(item.get("date_derniere_reponse")),
        "a_repondu": label,
        "response": label,
    }


def _from_store_contact(item: dict) -> dict:
    accepted = int(item.get("accepted_campaigns") or item.get("cmp1") or 0)
    return {
        "customer_id": str(item.get("contact_id") or item.get("customer_id") or ""),
        "income": _first_number(item, "income", "revenu"),
        "recency": _first_number(item, "recency", "dernier_achat", "derniere_achat"),
        "spend": _first_number(item, "spend", "depenses"),
        "purchases": _first_number(item, "purchases"),
        "accepted_campaigns": accepted,
        "cmp1": int(item.get("cmp1") or accepted),
        "cmp2": int(item.get("cmp2") or 0),
        "cmp3": int(item.get("cmp3") or 0),
        "cmp4": int(item.get("cmp4") or 0),
        "cmp5": int(item.get("cmp5") or 0),
        "response": _contact_label(item),
        "segment": str(item.get("segment") or ""),
    }


def _with_features(item: dict, model: ResponseModel) -> dict:
    filled = dict(item)
    for index, name in enumerate(model.features):
        if filled.get(name) in (None, ""):
            filled[name] = model.means[index]
    return filled


def _cross_validate(
    customers: list[dict],
    folds: int = 5,
    seed: int = 7,
    features: tuple[str, ...] = FEATURES,
) -> dict:
    shuffled = list(customers)
    random.Random(seed).shuffle(shuffled)
    fold_count = min(folds, len(shuffled)) if shuffled else 0
    if fold_count < 2:
        return {"folds": 0, "f1": 0.0, "auc": 0.0}
    fold_size = max(1, len(shuffled) // fold_count)
    metrics: list[dict[str, float]] = []
    for index in range(fold_count):
        start = index * fold_size
        end = len(shuffled) if index == fold_count - 1 else start + fold_size
        test = shuffled[start:end]
        train = shuffled[:start] + shuffled[end:]
        if not train or not test:
            continue
        if not any(int(item["response"]) for item in train) or not any(not int(item["response"]) for item in train):
            continue
        model = _fit(train, features=features)
        scores = [model.predict_proba(item) for item in test]
        predicted = [1 if score >= model.threshold else 0 for score in scores]
        actual = [int(item["response"]) for item in test]
        metrics.append(_metrics(actual, predicted, scores))
    if not metrics:
        return {"folds": 0, "f1": 0.0, "auc": 0.0}
    return {
        "folds": len(metrics),
        "f1": sum(item["f1"] for item in metrics) / len(metrics),
        "auc": sum(item["auc"] for item in metrics) / len(metrics),
        "precision": sum(item["precision"] for item in metrics) / len(metrics),
        "recall": sum(item["recall"] for item in metrics) / len(metrics),
    }


def _policy(actual: list[int], selected: list[int]) -> dict[str, float | int]:
    contacts = sum(selected)
    hits = sum(1 for truth, chosen in zip(actual, selected) if truth == 1 and chosen == 1)
    return {
        "contacts": contacts,
        "hits": hits,
        "rate": hits / contacts if contacts else 0.0,
    }


def _blocked_campaigns() -> dict[str, int]:
    rows = require("campaign_performance")()
    blocked = [row for row in rows if row["status"] == "blocked"]
    return {
        "count": len(blocked),
        "delivered": sum(int(row["delivered"] or 0) for row in blocked),
    }


def _export_recommendation(report: dict) -> None:
    folder = exports()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "recommendation.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("policy", "contacts", "hits", "rate"))
        writer.writeheader()
        for name, policy in report["policies"].items():
            writer.writerow(
                {
                    "policy": name,
                    "contacts": policy["contacts"],
                    "hits": policy["hits"],
                    "rate": f"{policy['rate']:.6f}",
                }
            )


def format_response_report(report: dict) -> str:
    ci = report.get("ci") or {}
    lines = [
        "Prédiction de la réponse campagne",
        (
            f"Train : {report['train']}    validation : {report.get('validation_size', 0)}    "
            f"test : {report['test_size']}    réponses oui dans le test : {report['positives']}"
        ),
        "",
        f"{'Modèle':<22} {'Précision':>10} {'Rappel':>8} {'F1':>8} {'AUC':>8}",
        _metric_line("segment fidèles", report["baseline"]),
        _metric_line("régression logistique", report["model"]),
        "",
        (
            f"Seuil (choisi sur la validation, ≥ {MIN_RETAIN:.0%} retenus) : {report['threshold']:.2f}. "
            + ("Modèle retenu." if report["kept"] else "Segment fidèles conservé.")
        ),
        (
            f"Taux de réponse global (test) : {report.get('global_rate', 0.0) * 100:.1f} % "
            f"{_format_ci(ci.get('global_rate'))}."
        ),
        (
            f"Taux de réponse ciblé (test) : {report.get('targeted_rate', 0.0) * 100:.1f} % "
            f"({report.get('targeted_hits', 0)} / {report.get('targeted_contacts', 0)}) "
            f"{_format_ci(ci.get('targeted_rate'))}."
        ),
        (
            f"F1 test : {report['model']['f1']:.3f} {_format_ci(ci.get('f1'))}    "
            f"AUC test : {report['model']['auc']:.3f} {_format_ci(ci.get('auc'))}."
        ),
        f"Courbe précision/rappel : {report.get('pr_curve_path') or (exports() / 'precision_recall.csv')}",
    ]
    return "\n".join(lines)


def _format_ci(bounds: object) -> str:
    if not isinstance(bounds, (tuple, list)) or len(bounds) != 2:
        return ""
    low, high = float(bounds[0]), float(bounds[1])
    return f"(IC 95 % [{low:.3f}, {high:.3f}])"


def _threshold_by_response_gain(
    actual: list[int],
    scores: list[float],
    min_retain: float = MIN_RETAIN,
) -> float:
    size = len(actual)
    if size == 0 or not scores:
        return 0.5
    base_rate = sum(actual) / size
    candidates = sorted({round(score, 2) for score in scores} | {step / 100 for step in range(5, 96, 5)})
    best_threshold = 0.5
    best_gain = float("-inf")
    best_retained = -1
    floor = min_retain * size
    for threshold in candidates:
        retained = sum(1 for score in scores if score >= threshold)
        if retained < floor:
            continue
        hits = sum(1 for truth, score in zip(actual, scores) if truth == 1 and score >= threshold)
        gain = (hits / retained) - base_rate
        if gain > best_gain + 1e-12 or (abs(gain - best_gain) <= 1e-12 and retained > best_retained):
            best_gain = gain
            best_retained = retained
            best_threshold = threshold
    if best_gain == float("-inf"):
        return min(scores)
    return best_threshold


def _precision_recall_curve(actual: list[int], scores: list[float]) -> list[dict]:
    steps = sorted({round(step / 100, 2) for step in range(0, 101)} | {round(score, 2) for score in scores})
    rows = []
    for threshold in steps:
        predicted = [1 if score >= threshold else 0 for score in scores]
        metrics = _metrics(actual, predicted, scores)
        selected = sum(predicted)
        hits = sum(1 for truth, guess in zip(actual, predicted) if truth == 1 and guess == 1)
        rows.append(
            {
                "threshold": threshold,
                "precision": metrics["precision"],
                "recall": metrics["recall"],
                "f1": metrics["f1"],
                "selected": selected,
                "hits": hits,
            }
        )
    return rows


def _export_precision_recall(rows: list[dict]) -> Path:
    folder = exports()
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "precision_recall.csv"
    columns = ("threshold", "precision", "recall", "f1", "selected", "hits")
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    "threshold": f"{row['threshold']:.2f}",
                    "precision": f"{row['precision']:.6f}",
                    "recall": f"{row['recall']:.6f}",
                    "f1": f"{row['f1']:.6f}",
                    "selected": row["selected"],
                    "hits": row["hits"],
                }
            )
    return path


def _bootstrap_metrics(
    actual: list[int],
    scores: list[float],
    threshold: float,
    draws: int = BOOTSTRAP_DRAWS,
    seed: int = BOOTSTRAP_SEED,
) -> dict[str, tuple[float, float]]:
    size = len(actual)
    if size == 0:
        empty = (0.0, 0.0)
        return {"auc": empty, "f1": empty, "global_rate": empty, "targeted_rate": empty}
    rng = random.Random(seed)
    aucs: list[float] = []
    f1s: list[float] = []
    globals_: list[float] = []
    targeted: list[float] = []
    for _ in range(draws):
        indexes = [rng.randrange(size) for _ in range(size)]
        sample_actual = [actual[index] for index in indexes]
        sample_scores = [scores[index] for index in indexes]
        predicted = [1 if score >= threshold else 0 for score in sample_scores]
        metrics = _metrics(sample_actual, predicted, sample_scores)
        aucs.append(metrics["auc"])
        f1s.append(metrics["f1"])
        globals_.append(sum(sample_actual) / size)
        selected = sum(predicted)
        hits = sum(1 for truth, guess in zip(sample_actual, predicted) if truth == 1 and guess == 1)
        targeted.append(hits / selected if selected else 0.0)
    return {
        "auc": (_percentile(aucs, 0.025), _percentile(aucs, 0.975)),
        "f1": (_percentile(f1s, 0.025), _percentile(f1s, 0.975)),
        "global_rate": (_percentile(globals_, 0.025), _percentile(globals_, 0.975)),
        "targeted_rate": (_percentile(targeted, 0.025), _percentile(targeted, 0.975)),
    }


def _fit(
    customers: list[dict],
    epochs: int = 500,
    learning_rate: float = 0.2,
    penalty: float = 0.01,
    features: tuple[str, ...] = FEATURES,
) -> ResponseModel:
    matrix = [[float(item[name]) for name in features] for item in customers]
    labels = [int(item["response"]) for item in customers]
    means, stds = _scale_stats(matrix)
    scaled = [_scale(row, means, stds) for row in matrix]
    positives = sum(labels)
    negatives = len(labels) - positives
    weight_for = {
        1: len(labels) / (2 * positives) if positives else 1.0,
        0: len(labels) / (2 * negatives) if negatives else 1.0,
    }
    weights = [0.0] * (len(features) + 1)
    for _epoch in range(epochs):
        gradient = [0.0] * len(weights)
        for row, label in zip(scaled, labels):
            probability = _sigmoid(weights[0] + sum(weight * value for weight, value in zip(weights[1:], row)))
            error = (probability - label) * weight_for[label]
            gradient[0] += error
            for index, value in enumerate(row):
                gradient[index + 1] += error * value
        scale = len(labels)
        for index in range(len(weights)):
            regularized = penalty * weights[index] if index else 0.0
            weights[index] -= learning_rate * (gradient[index] / scale + regularized)
    train_scores = [
        _sigmoid(weights[0] + sum(weight * value for weight, value in zip(weights[1:], row)))
        for row in scaled
    ]
    threshold = _best_threshold(labels, train_scores)
    return ResponseModel(means=means, stds=stds, weights=weights, threshold=threshold, features=features)


def _metrics(actual: list[int], predicted: list[int], scores: list[float]) -> dict[str, float]:
    tp = sum(1 for truth, guess in zip(actual, predicted) if truth == 1 and guess == 1)
    fp = sum(1 for truth, guess in zip(actual, predicted) if truth == 0 and guess == 1)
    fn = sum(1 for truth, guess in zip(actual, predicted) if truth == 1 and guess == 0)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1, "auc": _auc(actual, scores)}


def _best_threshold(actual: list[int], scores: list[float]) -> float:
    best_threshold = 0.5
    best_f1 = -1.0
    for step in range(5, 96, 5):
        threshold = step / 100
        predicted = [1 if score >= threshold else 0 for score in scores]
        f1 = _metrics(actual, predicted, scores)["f1"]
        if f1 > best_f1:
            best_f1 = f1
            best_threshold = threshold
    return best_threshold


def _auc(actual: list[int], scores: list[float]) -> float:
    positives = sum(actual)
    negatives = len(actual) - positives
    if positives == 0 or negatives == 0:
        return 0.5
    order = sorted(range(len(actual)), key=lambda index: scores[index])
    ranks = [0.0] * len(actual)
    cursor = 0
    while cursor < len(order):
        end = cursor
        while end + 1 < len(order) and scores[order[end + 1]] == scores[order[cursor]]:
            end += 1
        average_rank = (cursor + end) / 2 + 1
        for position in range(cursor, end + 1):
            ranks[order[position]] = average_rank
        cursor = end + 1
    positive_ranks = sum(ranks[index] for index, label in enumerate(actual) if label == 1)
    return (positive_ranks - positives * (positives + 1) / 2) / (positives * negatives)


def _scale_stats(matrix: list[list[float]]) -> tuple[list[float], list[float]]:
    width = len(matrix[0])
    means = []
    stds = []
    for index in range(width):
        column = [row[index] for row in matrix]
        mean = sum(column) / len(column)
        variance = sum((value - mean) ** 2 for value in column) / len(column)
        means.append(mean)
        stds.append(math.sqrt(variance) or 1.0)
    return means, stds


def _scale(row: list[float], means: list[float], stds: list[float]) -> list[float]:
    return [(value - mean) / std for value, mean, std in zip(row, means, stds)]


def _sigmoid(value: float) -> float:
    if value >= 0:
        return 1 / (1 + math.exp(-value))
    exponential = math.exp(value)
    return exponential / (1 + exponential)


def _metric_line(name: str, metrics: dict[str, float]) -> str:
    return (
        f"{name:<22} {metrics['precision']:>10.3f} {metrics['recall']:>8.3f} "
        f"{metrics['f1']:>8.3f} {metrics['auc']:>8.3f}"
    )
