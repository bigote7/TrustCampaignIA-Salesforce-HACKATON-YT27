"""Branche les ports du cœur sur SQLite, le LLM et le connecteur CRM."""

from __future__ import annotations

import os

from trustcampaign.core import runtime
from trustcampaign.infra.config import data_root, export_dir
from trustcampaign.infra.connectors import get_crm_connector
from trustcampaign.infra.llm import get_llm_client
from trustcampaign.infra.store import DEFAULT_TENANT, Database

_configured = False


def configure() -> None:
    global _configured
    runtime.resolve_audience = _resolve_audience
    runtime.save_campaign = _save_campaign
    runtime.list_contacts = _list_contacts
    runtime.llm_client = get_llm_client()
    runtime.crm_connector = get_crm_connector()
    runtime.campaign_performance = _campaign_performance
    runtime.save_targeting_run = _save_targeting_run
    runtime.targeting_snapshot = _targeting_snapshot
    runtime.exports_dir = export_dir
    runtime.models_dir = _models_dir
    _configured = True


def _tenant() -> str:
    scoped = runtime.current_tenant.get()
    if scoped:
        return scoped
    return os.environ.get("TRUSTCAMPAIGN_TENANT", DEFAULT_TENANT).strip() or DEFAULT_TENANT


def _resolve_audience(segment: str) -> dict:
    connector = runtime.require("crm_connector")
    return connector.audience(segment, tenant_id=_tenant())


def _save_campaign(**kwargs) -> None:
    tenant_id = kwargs.pop("tenant_id", None) or _tenant()
    Database().save_campaign(tenant_id, **kwargs)


def _campaign_performance() -> list:
    return runtime.require("crm_connector").performance(_tenant())


def _list_contacts() -> list[dict]:
    """Contacts du tenant via CRMConnector (SQLite local ou Salesforce)."""
    connector = runtime.require("crm_connector")
    return connector.list_contacts(_tenant())


def _save_targeting_run(target: dict) -> None:
    Database().save_targeting_run(_tenant(), target)


def _targeting_snapshot() -> dict | None:
    return Database().get_targeting_run(_tenant())


def _models_dir():
    return data_root() / "data" / "models"
