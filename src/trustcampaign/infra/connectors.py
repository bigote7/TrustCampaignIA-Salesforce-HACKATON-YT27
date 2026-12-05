"""Connecteurs CRM. Les actions Agentforce passent par CRMConnector, jamais par Salesforce directement."""

from __future__ import annotations

import json
import os
import re
from abc import ABC, abstractmethod
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from trustcampaign.infra.store import DEFAULT_TENANT, Database

_SOQL_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SOQL_CONTROL = re.compile(r"[\x00-\x1f]")


def soql_identifier(name: str) -> str:
    """Liste blanche d'identifiants SOQL (objet / champ)."""
    if not isinstance(name, str) or not _SOQL_IDENT.fullmatch(name):
        raise ValueError("Identifiant SOQL non autorisé.")
    return name


def escape_soql_string(value: str) -> str:
    """Échappe une valeur de chaîne SOQL (anti-injection)."""
    if not isinstance(value, str):
        raise ValueError("Valeur SOQL invalide.")
    if _SOQL_CONTROL.search(value):
        raise ValueError("Valeur SOQL invalide.")
    return value.replace("\\", "\\\\").replace("'", "\\'")


def contact_first_name(item: dict | None) -> str:
    """Prénom du destinataire : FirstName Salesforce, sinon premier mot du nom."""
    row = item or {}
    first = str(row.get("first_name") or "").strip()
    if first:
        return first.split()[0]
    full = str(row.get("full_name") or "").strip()
    if full:
        return full.split()[0]
    return ""


def personalize_message(text: str, first_name: str) -> str:
    """Remplace {{FirstName}} par le prénom du contact (Task Salesforce)."""
    name = str(first_name or "").strip() or "vous"
    return str(text or "").replace("{{FirstName}}", name)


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

    def push_approved_message(
        self,
        tenant_id: str,
        *,
        subject: str,
        body: str,
        contact_ids: list[str] | None = None,
    ) -> dict:
        """Pousse un brouillon approuvé vers le CRM (ex. Task Salesforce)."""
        raise RuntimeError(
            "Pousser vers Salesforce nécessite CRM_PROVIDER=salesforce et des identifiants valides."
        )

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
        # HasOptedOutOfEmail absent sur certaines orgs : on retombe sur « e-mail non vide ».
        soql = "SELECT Id, FirstName, Name, Email, Trust_Segment__c, HasOptedOutOfEmail FROM Contact"
        try:
            records = self._query(soql)
        except RuntimeError as exc:
            if not _opt_out_field_missing(exc):
                raise
            records = self._query("SELECT Id, FirstName, Name, Email, Trust_Segment__c FROM Contact")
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

    def push_approved_message(
        self,
        tenant_id: str,
        *,
        subject: str,
        body: str,
        contact_ids: list[str] | None = None,
    ) -> dict:
        """Crée une Task Salesforce par contact (après validation humaine). Pas d'e-mail auto."""
        self._require()
        clean_subject = " ".join(str(subject or "").split()).strip() or "TrustCampaign — brouillon approuvé"
        clean_subject = clean_subject[:255]
        clean_body = str(body or "").strip()
        if len(clean_body) > 30000:
            clean_body = clean_body[:29997] + "..."
        contacts = self.list_contacts(tenant_id)
        wanted = {str(item).strip() for item in (contact_ids or []) if str(item).strip()}
        targets = []
        for item in contacts:
            if not item.get("marketing_consent"):
                continue
            cid = str(item.get("contact_id") or item.get("salesforce_id") or "")
            if not cid:
                continue
            if wanted and cid not in wanted:
                continue
            targets.append(item)
            if len(targets) >= 25:
                break
        if not targets:
            raise RuntimeError("Aucun contact Salesforce éligible à pousser (e-mail requis).")
        created: list[dict] = []
        errors: list[dict] = []
        for item in targets:
            who_id = str(item.get("contact_id") or "")
            first = contact_first_name(item)
            subject = personalize_message(clean_subject, first)[:255]
            body = personalize_message(clean_body, first)
            description = (
                "TrustCampaign AI — brouillon approuvé par un humain.\n"
                "Aucun envoi e-mail automatique : Task créée dans Salesforce.\n\n"
                f"Objet : {subject}\n\n{body}"
            )
            try:
                result = self._post(
                    f"{self.instance}/services/data/v61.0/sobjects/Task",
                    {
                        "Subject": subject,
                        "Description": description,
                        "WhoId": who_id,
                        "Status": "Completed",
                        "Priority": "Normal",
                    },
                )
                task_id = str(result.get("id") or "")
                created.append(
                    {
                        "contact_id": who_id,
                        "full_name": item.get("full_name") or "",
                        "email": item.get("email") or "",
                        "task_id": task_id,
                    }
                )
            except RuntimeError as exc:
                errors.append({"contact_id": who_id, "error": str(exc)})
        payload = {
            "source": self.source,
            "mode": "salesforce_task",
            "subject": clean_subject,
            "pushed": len(created),
            "failed": len(errors),
            "tasks": created,
            "errors": errors,
            "note": "Tasks créées après validation humaine. Pas d'envoi e-mail automatique.",
        }
        self.log_action(tenant_id, {"name": "push_approved_salesforce", **payload})
        if not created:
            raise RuntimeError(errors[0]["error"] if errors else "Échec du push Salesforce.")
        return payload

    def audience(self, segment: str, tenant_id: str = DEFAULT_TENANT) -> dict:
        self._require()
        field = soql_identifier("Trust_Segment__c")
        safe_segment = escape_soql_string(segment)
        base = f"{field} = '{safe_segment}'"
        total = self._count(base)
        try:
            eligible = self._count(
                f"{base} AND Email != null AND HasOptedOutOfEmail = false"
            )
        except RuntimeError as exc:
            if not _opt_out_field_missing(exc):
                raise
            eligible = self._count(f"{base} AND Email != null")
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
        table = soql_identifier("Contact")
        payload = self._get(
            f"{self.instance}/services/data/v61.0/query?q={quote(f'SELECT COUNT() FROM {table} WHERE {where}')}"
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
        return self._request(url, method="GET")

    def _post(self, url: str, payload: dict) -> dict:
        return self._request(url, method="POST", payload=payload)

    def _request(self, url: str, *, method: str = "GET", payload: dict | None = None) -> dict:
        data = None
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/json",
        }
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode("utf-8")
        request = Request(url, data=data, headers=headers, method=method)
        try:
            with urlopen(request, timeout=20) as response:
                body = json.load(response)
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")[:500]
            raise RuntimeError(f"Salesforce a répondu {exc.code} : {detail}") from exc
        except URLError as exc:
            raise RuntimeError(f"Salesforce injoignable : {exc.reason}") from exc
        if not isinstance(body, dict):
            raise RuntimeError("Réponse Salesforce inattendue.")
        return body

    def _contact(self, record: dict) -> dict:
        email = str(record.get("Email") or "")
        identifier = str(record.get("Id") or "")
        first_name = str(record.get("FirstName") or "").strip()
        full_name = str(record.get("Name") or "")
        if not first_name:
            first_name = contact_first_name({"full_name": full_name})
        # Champs numériques absents côté SF → estimation (modèle démo) au ciblage.
        return {
            "contact_id": identifier,
            "first_name": first_name,
            "full_name": full_name,
            "email": email,
            "segment": str(record.get("Trust_Segment__c") or ""),
            "marketing_consent": _salesforce_consent(email, record.get("HasOptedOutOfEmail")),
            "lifecycle_stage": "Lead",
            "salesforce_id": identifier,
            "revenu": None,
            "depenses": None,
            "dernier_achat": None,
            "a_repondu": None,
            "source": self.source,
        }


def _salesforce_consent(email: str, opted_out: object) -> bool:
    """Consentement marketing : e-mail présent, et pas de retrait Email Opt Out."""
    if not str(email or "").strip():
        return False
    if opted_out is True:
        return False
    if isinstance(opted_out, str) and opted_out.strip().casefold() in {"true", "1", "yes"}:
        return False
    return True


def _opt_out_field_missing(exc: BaseException) -> bool:
    text = str(exc)
    return "HasOptedOutOfEmail" in text and (
        "INVALID_FIELD" in text or "No such column" in text or "not found" in text.casefold()
    )


def get_crm_connector() -> CRMConnector:
    provider = os.environ.get("CRM_PROVIDER", "").strip().lower()
    if provider in {"sqlite", "fake", "local"}:
        return SQLiteConnector()
    if provider in {"salesforce", "sf"}:
        return SalesforceConnector()
    if SalesforceConnector.configured():
        return SalesforceConnector()
    return SQLiteConnector()
