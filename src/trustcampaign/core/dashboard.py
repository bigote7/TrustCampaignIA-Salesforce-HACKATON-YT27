"""Liste « À faire » du tableau de bord : fonction pure, sans I/O."""

from __future__ import annotations

from typing import Any

ALERT_KIND_LABELS = {
    "injection": "Injection",
    "pii": "Données personnelles",
    "promises": "Promesses",
}

_KIND_PREFIX = {
    "injection": "injection",
    "pii": "pii",
    "policy": "promises",
}

_ACTION_TITLES = {
    "run_targeted_campaign": "Ciblage lancé",
    "scan_content": "Texte contrôlé",
    "generate_campaign": "Campagne rédigée",
    "demo_load_attestation": "Données d'exemple chargées",
    "campaign_performance": "Historique consulté",
    "import_consent_attestation": "Consentement attesté",
}

_TASK_ACTION = {
    "review": "Ouvrir l'historique",
    "rejects": "Voir les imports",
    "alerts": "Ouvrir le filtre",
    "ready": "Ouvrir la campagne",
    "drafts": "Reprendre le brouillon",
}


def classify_alert_code(code: str) -> str:
    prefix = str(code or "").split(".", 1)[0]
    return _KIND_PREFIX.get(prefix, "other")


def summarize_alerts(rows: list[dict] | None) -> dict[str, int]:
    summary = {"injection": 0, "pii": 0, "promises": 0, "other": 0, "total": 0}
    for row in rows or []:
        count = int(row.get("count") or 0)
        kind = classify_alert_code(str(row.get("type") or row.get("code") or ""))
        if kind not in summary:
            kind = "other"
        summary[kind] += count
        summary["total"] += count
    return summary


def action_title(name: str) -> str:
    key = str(name or "").strip()
    return _ACTION_TITLES.get(key, "Action enregistrée")


def build_todo(
    *,
    role: str,
    contacts_count: int = 0,
    needs_review: int = 0,
    imports_rejected: int = 0,
    alerts_7d: int = 0,
    ready_drafts: int = 0,
    own_drafts: int = 0,
    selected_count: int = 0,
) -> dict[str, Any]:
    """Construit la liste des tâches, triée par priorité, selon le rôle."""
    role_name = str(role or "member").strip().lower()
    contacts = int(contacts_count or 0)
    selected = int(selected_count or 0)
    items: list[dict[str, Any]] = []
    if role_name == "admin":
        if int(needs_review or 0):
            items.append(
                _task(
                    "review",
                    _count_label(
                        int(needs_review),
                        "campagne à relire",
                        "campagnes à relire",
                    ),
                    "#/history",
                    10,
                    int(needs_review),
                )
            )
        if int(imports_rejected or 0):
            items.append(
                _task(
                    "rejects",
                    _count_label(
                        int(imports_rejected),
                        "import avec des lignes rejetées",
                        "imports avec des lignes rejetées",
                    ),
                    "#/campagne/contacts",
                    20,
                    int(imports_rejected),
                )
            )
        if int(alerts_7d or 0):
            items.append(
                _task(
                    "alerts",
                    _count_label(
                        int(alerts_7d),
                        "alerte du filtre sur 7 jours",
                        "alertes du filtre sur 7 jours",
                    ),
                    "#/campagne/valider",
                    30,
                    int(alerts_7d),
                )
            )
        if int(ready_drafts or 0):
            items.append(
                _task(
                    "ready",
                    _count_label(
                        int(ready_drafts),
                        "brouillon prêt à valider",
                        "brouillons prêts à valider",
                    ),
                    "#/history",
                    40,
                    int(ready_drafts),
                )
            )
    elif int(own_drafts or 0):
        items.append(
            _task(
                "drafts",
                _count_label(
                    int(own_drafts),
                    "brouillon en cours",
                    "brouillons en cours",
                ),
                "#/history",
                10,
                int(own_drafts),
            )
        )
    items.sort(key=lambda item: int(item["priority"]))
    if items:
        return {"items": items, "idle": None, "idle_href": None, "idle_action": None}
    step, href, action = _next_step(role_name, contacts, selected)
    return {
        "items": items,
        "idle": "Rien à traiter. Prochaine étape : " + step + ".",
        "idle_href": href,
        "idle_action": action,
    }


def _next_step(role: str, contacts_count: int, selected_count: int) -> tuple[str, str, str]:
    if contacts_count <= 0:
        if role == "admin":
            return ("charger des données d'exemple", "#/campagne/contacts", "Commencer la campagne")
        return ("importer un CSV", "#/campagne/contacts", "Importer un fichier")
    if role == "admin" and selected_count <= 0:
        return ("lancer le ciblage", "#/campagne/cibler", "Ouvrir la campagne")
    if role == "admin":
        return ("tester le filtre", "#/campagne/valider", "Ouvrir le filtre")
    return ("consulter l'historique", "#/history", "Ouvrir l'historique")


def _count_label(count: int, one: str, many: str) -> str:
    return str(count) + " " + (one if count == 1 else many)


def sample_flags(
    *,
    demo_engagement: int = 0,
    other_engagement: int = 0,
    labeled_demo: int = 0,
    labeled_other: int = 0,
    demo_assets: int = 0,
    own_assets: int = 0,
) -> dict[str, bool]:
    """Marque les métriques issues uniquement du chargement d'exemple."""
    demo_events = int(demo_engagement or 0)
    own_events = int(other_engagement or 0)
    demo_labeled = int(labeled_demo or 0)
    own_labeled = int(labeled_other or 0)
    return {
        "engagement_is_sample": demo_events > 0 and own_events == 0,
        "observed_is_sample": demo_labeled > 0 and own_labeled == 0,
        "is_demo_workspace": int(demo_assets or 0) > 0 and int(own_assets or 0) == 0,
    }


def _task(task_id: str, text: str, href: str, priority: int, count: int) -> dict[str, Any]:
    return {
        "id": task_id,
        "text": text,
        "href": href,
        "priority": priority,
        "count": count,
        "action": _TASK_ACTION[task_id],
    }
