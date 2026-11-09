"""Connecteurs CRM. Les actions Agentforce passent par CRMConnector, jamais par Salesforce directement."""

from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from trustcampaign.infra.store import DEFAULT_TENANT, Database


class CRMConnector(ABC):
    source = "crm"

    @abstractmethod
    def list_contacts(self, tenant_id: str) -> list[dict]:
        """Contacts du tenant."""

    @abstractmethod
    def get_contact(self, tenant_id: str, id: str) -> dict | None:
        """Un contact, ou None s'il n'existe pas."""

    @abstractmethod
    def log_action(self, tenant_id: str, action: str | dict) -> None:
        """Trace une action de l'agent."""

    def audience(self, segment: str, tenant_id: str = DEFAULT_TENANT) -> dict:
        matching = [item for item in self.list_contacts(tenant_id) if item.get("segment") == segment]
        total = len(matching)
        eligible = sum(1 for item in matching if item.get("marketing_consent"))
        return {
            "segment": segment,
            "total": total,
            "eligible": eligible,
            "suppressed": total - eligible,
            "source": self.source,
        }

    def performance(self, tenant_id: str) -> list[dict]:
        return Database().performance(tenant_id)


class SQLiteConnector(CRMConnector):
    """CRM local via store.py. Aucun réseau."""

    source = "sqlite"

    def __init__(self, database: Database | None = None) -> None:
        self.database = database or Database()

    def list_contacts(self, tenant_id: str) -> list[dict]:
        return self.database.list_contacts(tenant_id)

    def get_contact(self, tenant_id: str, id: str) -> dict | None:
        return self.database.get_contact(tenant_id, id)

    def log_action(self, tenant_id: str, action: str | dict) -> None:
        self.database.log_action(tenant_id, action)

    def performance(self, tenant_id: str) -> list[dict]:
        return self.database.performance(tenant_id)


class SalesforceConnector(CRMConnector):
    """API Salesforce derrière CRMConnector. Aucun autre module n'appelle Salesforce."""

    source = "salesforce"

    def __init__(self) -> None:
        self.instance = os.environ.get("SALESFORCE_INSTANCE_URL", "").rstrip("/")
        self.token = os.environ.get("SALESFORCE_ACCESS_TOKEN", "")

    @classmethod
    def configured(cls) -> bool:
        return bool(os.environ.get("SALESFORCE_INSTANCE_URL") and os.environ.get("SALESFORCE_ACCESS_TOKEN"))

    def list_contacts(self, tenant_id: str) -> list[dict]:
        records = self._query("SELECT Id, Name, Email, Trust_Segment__c, HasOptedOutOfEmail FROM Contact")
        return [{**self._contact(item), "tenant_id": tenant_id} for item in records]

    def get_contact(self, tenant_id: str, id: str) -> dict | None:
        self._require()
        url = f"{self.instance}/services/data/v61.0/sobjects/Contact/{quote(id)}"
        try:
            record = self._get(url)
        except RuntimeError as exc:
            if "404" in str(exc):
                return None
            raise
        return {**self._contact(record), "tenant_id": tenant_id}

    def log_action(self, tenant_id: str, action: str | dict) -> None:
        Database().log_action(tenant_id, action)

    def performance(self, tenant_id: str) -> list[dict]:
        return Database().performance(tenant_id)

    def audience(self, segment: str, tenant_id: str = DEFAULT_TENANT) -> dict:
        self._require()
        safe_segment = segment.replace("\\", "\\\\").replace("'", "\\'")
        total = self._count(f"Trust_Segment__c = '{safe_segment}'")
        eligible = self._count(
            f"Trust_Segment__c = '{safe_segment}' AND HasOptedOutOfEmail = false AND Email != null"
        )
        return {
            "segment": segment,
            "total": total,
            "eligible": eligible,
            "suppressed": max(total - eligible, 0),
            "source": self.source,
        }

    def _require(self) -> None:
        if not self.instance or not self.token:
            raise RuntimeError(
                "Salesforce n'est pas configuré. Renseignez SALESFORCE_INSTANCE_URL et SALESFORCE_ACCESS_TOKEN."
            )

    def _count(self, where: str) -> int:
        self._require()
        payload = self._get(
            f"{self.instance}/services/data/v61.0/query?q={quote(f'SELECT COUNT() FROM Contact WHERE {where}')}"
        )
        total = payload.get("totalSize")
        if not isinstance(total, int):
            raise RuntimeError("Réponse Salesforce inattendue pour le comptage d'audience.")
        return total

    def _query(self, soql: str) -> list[dict]:
        self._require()
        payload = self._get(f"{self.instance}/services/data/v61.0/query?q={quote(soql)}")
        records = list(payload.get("records") or [])
        next_url = payload.get("nextRecordsUrl")
        while next_url:
            payload = self._get(f"{self.instance}{next_url}")
            records.extend(payload.get("records") or [])
            next_url = payload.get("nextRecordsUrl")
        return records

    def _get(self, url: str) -> dict:
        request = Request(
            url,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=20) as response:
                payload = json.load(response)
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            raise RuntimeError(f"Salesforce a répondu {exc.code} : {detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"Salesforce injoignable : {exc.reason}") from exc
        if not isinstance(payload, dict):
            raise RuntimeError("Réponse Salesforce inattendue.")
        return payload

    def _contact(self, record: dict) -> dict:
        email = str(record.get("Email") or "")
        opted_out = bool(record.get("HasOptedOutOfEmail"))
        identifier = str(record.get("Id") or "")
        return {
            "contact_id": identifier,
            "full_name": str(record.get("Name") or ""),
            "email": email,
            "segment": str(record.get("Trust_Segment__c") or ""),
            "marketing_consent": bool(email) and not opted_out,
            "lifecycle_stage": "",
            "salesforce_id": identifier,
        }


def get_crm_connector() -> CRMConnector:
    provider = os.environ.get("CRM_PROVIDER", "").strip().lower()
    if provider in {"sqlite", "fake", "local"}:
        return SQLiteConnector()
    if provider in {"salesforce", "sf"}:
        return SalesforceConnector()
    if SalesforceConnector.configured():
        return SalesforceConnector()
    return SQLiteConnector()
