"""Actions invocables par un agent Salesforce Agentforce, via CRMConnector."""

from __future__ import annotations

import os

from trustcampaign.core import runtime
from trustcampaign.core.guard import check
from trustcampaign.core.pipeline import generate_campaign, run_targeted
from trustcampaign.infra.store import DEFAULT_TENANT
from trustcampaign.infra.wiring import configure


def catalog() -> list[dict]:
    return [
        {
            "name": "generate_campaign",
            "description": "Rédige un message, applique la sécurité IA et enregistre la campagne.",
            "input": {
                "brief": "string",
                "segment": "string",
                "channel": "email | sms | social",
            },
        },
        {
            "name": "scan_content",
            "description": "Contrôle un texte sans créer de campagne.",
            "input": {"text": "string", "source": "string"},
        },
        {
            "name": "campaign_performance",
            "description": "Retourne les indicateurs de la vue SQL vw_campaign_performance.",
            "input": {},
        },
        {
            "name": "audience_eligibility",
            "description": "Compte les contacts du segment et exclut ceux sans consentement.",
            "input": {"segment": "string"},
        },
        {
            "name": "run_targeted_campaign",
            "description": "Cible les contacts du tenant, rédige un brief sûr, puis teste un brief dangereux.",
            "input": {"brief": "string (optionnel)", "channel": "email | sms | social"},
        },
    ]


def invoke(action: str, payload: dict | None = None, *, crm=None, tenant_id: str | None = None) -> dict:
    configure()
    data = payload or {}
    connector = crm if crm is not None else runtime.require("crm_connector")
    runtime.crm_connector = connector
    data = {key: value for key, value in data.items() if key != "tenant_id"}
    if isinstance(data.get("input"), dict):
        data["input"] = {key: value for key, value in data["input"].items() if key != "tenant_id"}
    tenant = str(tenant_id or os.environ.get("TRUSTCAMPAIGN_TENANT") or DEFAULT_TENANT)
    token = runtime.current_tenant.set(tenant)
    try:
        result = _dispatch(action, data, connector, tenant)
        connector.log_action(tenant, {"name": action})
        return result
    finally:
        runtime.current_tenant.reset(token)


def _dispatch(action: str, data: dict, connector, tenant: str) -> dict:
    if action == "generate_campaign":
        brief = str(data.get("brief", ""))
        segment = str(data.get("segment", ""))
        if not brief.strip() or not segment.strip():
            raise ValueError("Les champs brief et segment sont obligatoires.")
        return generate_campaign(brief, segment, str(data.get("channel") or "email")).to_dict()
    if action == "scan_content":
        text = data.get("text", "")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Le champ text est obligatoire.")
        return check(text).to_dict()
    if action == "campaign_performance":
        return {"campaigns": connector.performance(tenant)}
    if action == "audience_eligibility":
        segment = str(data.get("segment", ""))
        if not segment.strip():
            raise ValueError("Le champ segment est obligatoire.")
        contacts = connector.list_contacts(tenant)
        matching = [item for item in contacts if item.get("segment") == segment]
        total = len(matching)
        eligible = sum(1 for item in matching if item.get("marketing_consent"))
        return {
            "segment": segment,
            "total": total,
            "eligible": eligible,
            "suppressed": total - eligible,
            "source": getattr(connector, "source", "crm"),
        }
    if action == "run_targeted_campaign":
        report = run_targeted(
            str(data["brief"]) if data.get("brief") else None,
            str(data.get("channel") or "email"),
        )
        return {
            "target": report["target"],
            "campaigns": {
                key: item.to_dict() for key, item in report["campaigns"].items()
            },
        }
    raise KeyError(action)
