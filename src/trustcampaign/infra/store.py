"""SQLite : CRM local, campagnes, faits d'engagement et exports Power BI."""

from __future__ import annotations

import csv
import json
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from trustcampaign.core.auth import hash_password
from trustcampaign.core.dashboard import (
    ALERT_KIND_LABELS,
    action_title,
    classify_alert_code,
    sample_flags,
    summarize_alerts,
)
from trustcampaign.core.targeting import model_badge
from trustcampaign.infra.config import db_path, export_dir, schema_path

DEFAULT_TENANT = "demo"

_TENANTED_TABLES = (
    "dim_contact",
    "dim_campaign",
    "fact_engagement",
    "fact_security_finding",
    "fact_agent_action",
    "imports",
)

_IMPORT_STATUSES = frozenset({"pending", "done", "failed"})

_CONTACT_COLUMNS = (
    "tenant_id",
    "contact_id",
    "full_name",
    "email",
    "segment",
    "marketing_consent",
    "lifecycle_stage",
    "salesforce_id",
    "source_import_id",
    "income",
    "recency",
    "spend",
    "purchases",
    "accepted_campaigns",
    "response",
    "revenu",
    "depenses",
    "dernier_achat",
    "annee_naissance",
    "a_repondu",
    "date_derniere_reponse",
)
_CONTACT_FEATURE_COLUMNS = (
    "source_import_id",
    "income",
    "recency",
    "spend",
    "purchases",
    "accepted_campaigns",
    "response",
    "revenu",
    "depenses",
    "dernier_achat",
    "annee_naissance",
    "a_repondu",
    "date_derniere_reponse",
)

_CONTACTS = (
    ("C-001", "Amina Diop", "amina.diop@example.com", "Prospects chauds", 1, "Lead", "SF-C-001"),
    ("C-002", "Louis Martin", "louis.martin@example.com", "Prospects chauds", 1, "Lead", "SF-C-002"),
    ("C-003", "Sara Benali", "sara.benali@example.com", "Prospects chauds", 0, "Lead", "SF-C-003"),
    ("C-004", "Hugo Leroy", "hugo.leroy@example.com", "Prospects chauds", 1, "Lead", "SF-C-004"),
    ("C-005", "Chloé Bernard", "chloe.bernard@example.com", "Clients fidèles", 1, "Customer", "SF-C-005"),
    ("C-006", "Yanis Cohen", "yanis.cohen@example.com", "Clients fidèles", 1, "Customer", "SF-C-006"),
    ("C-007", "Inès Moreau", "ines.moreau@example.com", "Clients fidèles", 0, "Customer", "SF-C-007"),
    ("C-008", "Marc Dubois", "marc.dubois@example.com", "Clients fidèles", 1, "Customer", "SF-C-008"),
    ("C-009", "Léa Fontaine", "lea.fontaine@example.com", "Inactifs 90j", 1, "Customer", "SF-C-009"),
    ("C-010", "Omar Haddad", "omar.haddad@example.com", "Inactifs 90j", 1, "Customer", "SF-C-010"),
    ("C-011", "Julie Perrin", "julie.perrin@example.com", "Inactifs 90j", 0, "Customer", "SF-C-011"),
    ("C-012", "Nicolas Roy", "nicolas.roy@example.com", "Inactifs 90j", 1, "Customer", "SF-C-012"),
    ("C-013", "Camille Laurent", "camille.laurent@example.com", "Décideurs mid-market", 1, "Opportunity", "SF-C-013"),
    ("C-014", "Adam Traoré", "adam.traore@example.com", "Décideurs mid-market", 1, "Opportunity", "SF-C-014"),
    ("C-015", "Eva Schneider", "eva.schneider@example.com", "Décideurs mid-market", 0, "Opportunity", "SF-C-015"),
    ("C-016", "Paul Garnier", "paul.garnier@example.com", "Décideurs mid-market", 1, "Opportunity", "SF-C-016"),
)

_CAMPAIGNS = (
    ("TC-2026-001", "Relance essai 14 jours", "Prospects chauds", "email", "acquisition", "approved", 0, "2026-10-02T09:00:00+00:00", 4200, 4050, 1134, 243, 38, 12, 11400.0),
    ("TC-2026-002", "Onboarding J+7", "Clients fidèles", "email", "nurture", "approved", 0, "2026-10-06T09:00:00+00:00", 1800, 1760, 880, 210, 44, 4, 6600.0),
    ("TC-2026-003", "Passage offre Premium", "Clients fidèles", "email", "upsell", "needs_review", 15, "2026-10-09T09:00:00+00:00", 1800, 1740, 522, 96, 18, 15, 5400.0),
    ("TC-2026-004", "Vous nous manquez", "Inactifs 90j", "email", "winback", "approved", 5, "2026-10-13T09:00:00+00:00", 2600, 2400, 480, 72, 11, 28, 1650.0),
    ("TC-2026-005", "Webinar architecture CRM", "Décideurs mid-market", "social", "acquisition", "approved", 0, "2026-10-16T09:00:00+00:00", 8000, 8000, 960, 140, 16, 0, 4800.0),
    ("TC-2026-006", "SMS rendement garanti", "Prospects chauds", "sms", "upsell", "blocked", 80, "2026-10-20T09:00:00+00:00", 0, 0, 0, 0, 0, 0, 0.0),
    ("TC-2026-007", "Brief mensuel conseils", "Clients fidèles", "email", "nurture", "approved", 0, "2026-10-23T09:00:00+00:00", 1800, 1770, 708, 120, 9, 6, 900.0),
    ("TC-2026-008", "Étude de cas clients", "Décideurs mid-market", "social", "retention", "approved", 0, "2026-10-28T09:00:00+00:00", 3500, 3500, 630, 88, 7, 0, 2100.0),
)

_DEMO_CONTACT_IDS = tuple(item[0] for item in _CONTACTS)
_DEMO_CAMPAIGN_IDS = tuple(item[0] for item in _CAMPAIGNS)

_FINDINGS = (
    ("TC-2026-003", "output", "policy.absolute_superiority", "warning", "Supériorité absolue à faire relire."),
    ("TC-2026-004", "brief", "tone.urgency", "info", "Formulation d'urgence légère, laissée en relecture informative."),
    ("TC-2026-006", "output", "policy.guaranteed_return", "critical", "Promesse de rendement garanti, campagne non envoyée."),
    ("TC-2026-006", "output", "policy.no_risk", "critical", "Allégation « sans aucun risque », campagne non envoyée."),
)

_PERFORMANCE_COLUMNS = (
    "campaign_id",
    "campaign_name",
    "segment",
    "channel",
    "intent",
    "status",
    "risk_score",
    "created_at",
    "sends",
    "delivered",
    "opens",
    "clicks",
    "conversions",
    "unsubscribes",
    "revenue_eur",
    "open_rate",
    "ctr",
    "conversion_rate",
    "unsubscribe_rate",
    "revenue_per_send",
)


class Database:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or db_path()

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    @contextmanager
    def session(self):
        connection = self.connect()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def init(self) -> None:
        schema = schema_path().read_text(encoding="utf-8")
        with self.session() as connection:
            self._migrate_legacy(connection)
            connection.executescript(schema)
            rebuilt = self._rebuild_composite_keys(connection)
            if rebuilt:
                connection.executescript(schema)
            self._backfill_tenants(connection)
            self._seed(connection)

    def ensure_tenant(self, tenant_id: str, name: str | None = None) -> None:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            _ensure_tenant(connection, tenant_id, name)

    def create_user(
        self,
        tenant_id: str,
        email: str,
        password: str,
        role: str = "member",
    ) -> dict:
        tenant_id = _require_tenant(tenant_id)
        email = _require_email(email)
        role = _require_role(role)
        password_hash = hash_password(password)
        user_id = secrets.token_hex(12)
        created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        self.init()
        with self.session() as connection:
            _ensure_tenant(connection, tenant_id)
            try:
                connection.execute(
                    """
                    INSERT INTO users (id, tenant_id, email, password_hash, role, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, tenant_id, email, password_hash, role, created_at),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("Cet e-mail est déjà utilisé.") from exc
        user = self.get_user_by_email(email)
        if user is None:
            raise RuntimeError("Utilisateur introuvable après création.")
        return user

    def get_user_by_email(self, email: str) -> dict | None:
        email = _require_email(email)
        self.init()
        with self.session() as connection:
            row = connection.execute(
                """
                SELECT id, tenant_id, email, password_hash, role, created_at
                FROM users
                WHERE email = ?
                """,
                (email,),
            ).fetchone()
        return _row(row) if row is not None else None

    def list_users(self, tenant_id: str) -> list[dict]:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            rows = connection.execute(
                """
                SELECT id, tenant_id, email, password_hash, role, created_at
                FROM users
                WHERE tenant_id = ?
                ORDER BY email
                """,
                (tenant_id,),
            ).fetchall()
        return [_row(row) for row in rows]

    def get_tenant(self, tenant_id: str) -> dict | None:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            row = connection.execute(
                "SELECT id, name, created_at FROM tenants WHERE id = ?",
                (tenant_id,),
            ).fetchone()
        return _row(row) if row is not None else None

    def list_contacts(self, tenant_id: str) -> list[dict]:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            rows = connection.execute(
                f"""
                SELECT {", ".join(_CONTACT_COLUMNS)}
                FROM dim_contact
                WHERE tenant_id = ?
                ORDER BY contact_id
                """,
                (tenant_id,),
            ).fetchall()
        contacts = []
        for row in rows:
            contacts.append(_contact_row(row))
        return contacts

    def get_contact(self, tenant_id: str, contact_id: str) -> dict | None:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            row = connection.execute(
                f"""
                SELECT {", ".join(_CONTACT_COLUMNS)}
                FROM dim_contact
                WHERE tenant_id = ? AND (contact_id = ? OR salesforce_id = ?)
                """,
                (tenant_id, contact_id, contact_id),
            ).fetchone()
        if row is None:
            return None
        return _contact_row(row)

    def save_contact(
        self,
        tenant_id: str,
        *,
        contact_id: str,
        full_name: str,
        email: str,
        segment: str,
        marketing_consent: int | bool,
        lifecycle_stage: str = "Lead",
        salesforce_id: str | None = None,
        income: float | None = None,
        recency: float | None = None,
        spend: float | None = None,
        purchases: float | None = None,
        accepted_campaigns: int | None = None,
        response: int | None = None,
        revenu: float | None = None,
        depenses: float | None = None,
        dernier_achat: float | None = None,
        annee_naissance: int | None = None,
        a_repondu: int | bool | None = None,
        date_derniere_reponse: str | None = None,
    ) -> None:
        tenant_id = _require_tenant(tenant_id)
        features = _synced_features(
            income=income,
            recency=recency,
            spend=spend,
            purchases=purchases,
            accepted_campaigns=accepted_campaigns,
            response=response,
            revenu=revenu,
            depenses=depenses,
            dernier_achat=dernier_achat,
            annee_naissance=annee_naissance,
            a_repondu=a_repondu,
            date_derniere_reponse=date_derniere_reponse,
        )
        self.init()
        with self.session() as connection:
            _ensure_tenant(connection, tenant_id)
            connection.execute(
                """
                INSERT INTO dim_contact (
                    tenant_id, contact_id, full_name, email, segment,
                    marketing_consent, lifecycle_stage, salesforce_id,
                    income, recency, spend, purchases, accepted_campaigns, response,
                    revenu, depenses, dernier_achat, annee_naissance,
                    a_repondu, date_derniere_reponse
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (tenant_id, contact_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    email = excluded.email,
                    segment = excluded.segment,
                    marketing_consent = excluded.marketing_consent,
                    lifecycle_stage = excluded.lifecycle_stage,
                    salesforce_id = excluded.salesforce_id,
                    income = excluded.income,
                    recency = excluded.recency,
                    spend = excluded.spend,
                    purchases = excluded.purchases,
                    accepted_campaigns = excluded.accepted_campaigns,
                    response = excluded.response,
                    revenu = excluded.revenu,
                    depenses = excluded.depenses,
                    dernier_achat = excluded.dernier_achat,
                    annee_naissance = excluded.annee_naissance,
                    a_repondu = excluded.a_repondu,
                    date_derniere_reponse = excluded.date_derniere_reponse
                """,
                (
                    tenant_id,
                    contact_id,
                    full_name,
                    email,
                    segment,
                    1 if marketing_consent else 0,
                    lifecycle_stage,
                    salesforce_id,
                    features["income"],
                    features["recency"],
                    features["spend"],
                    features["purchases"],
                    features["accepted_campaigns"],
                    features["response"],
                    features["revenu"],
                    features["depenses"],
                    features["dernier_achat"],
                    features["annee_naissance"],
                    features["a_repondu"],
                    features["date_derniere_reponse"],
                ),
            )

    def create_import(
        self,
        tenant_id: str,
        *,
        filename: str,
        created_by: str | None = None,
    ) -> dict:
        tenant_id = _require_tenant(tenant_id)
        filename = str(filename or "").strip()
        if not filename:
            raise ValueError("Le nom de fichier est obligatoire.")
        import_id = secrets.token_hex(12)
        created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        self.init()
        with self.session() as connection:
            _ensure_tenant(connection, tenant_id)
            if created_by:
                owner = connection.execute(
                    "SELECT id FROM users WHERE id = ? AND tenant_id = ?",
                    (created_by, tenant_id),
                ).fetchone()
                if owner is None:
                    raise ValueError("Utilisateur introuvable.")
            connection.execute(
                """
                INSERT INTO imports (
                    id, tenant_id, filename, status, rows_total, rows_ok, rows_rejected,
                    error_report, created_by, created_at
                ) VALUES (?, ?, ?, 'pending', 0, 0, 0, NULL, ?, ?)
                """,
                (import_id, tenant_id, filename, created_by, created_at),
            )
        record = self.get_import(tenant_id, import_id)
        if record is None:
            raise RuntimeError("Import introuvable après création.")
        return record

    def get_import(self, tenant_id: str, import_id: str) -> dict | None:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            row = connection.execute(
                """
                SELECT id, tenant_id, filename, status, rows_total, rows_ok, rows_rejected,
                       error_report, created_by, created_at
                FROM imports
                WHERE tenant_id = ? AND id = ?
                """,
                (tenant_id, import_id),
            ).fetchone()
        return _row(row) if row is not None else None

    def list_imports(self, tenant_id: str) -> list[dict]:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            rows = connection.execute(
                """
                SELECT id, tenant_id, filename, status, rows_total, rows_ok, rows_rejected,
                       created_by, created_at
                FROM imports
                WHERE tenant_id = ?
                ORDER BY created_at DESC, id DESC
                """,
                (tenant_id,),
            ).fetchall()
        return [_row(row) for row in rows]

    def update_import(
        self,
        tenant_id: str,
        import_id: str,
        *,
        status: str | None = None,
        rows_total: int | None = None,
        rows_ok: int | None = None,
        rows_rejected: int | None = None,
        error_report: str | None = None,
    ) -> dict:
        tenant_id = _require_tenant(tenant_id)
        assignments: list[str] = []
        values: list[object] = []
        if status is not None:
            if status not in _IMPORT_STATUSES:
                raise ValueError("Le statut d'import doit être pending, done ou failed.")
            assignments.append("status = ?")
            values.append(status)
        if rows_total is not None:
            assignments.append("rows_total = ?")
            values.append(int(rows_total))
        if rows_ok is not None:
            assignments.append("rows_ok = ?")
            values.append(int(rows_ok))
        if rows_rejected is not None:
            assignments.append("rows_rejected = ?")
            values.append(int(rows_rejected))
        if error_report is not None:
            assignments.append("error_report = ?")
            values.append(error_report)
        if not assignments:
            record = self.get_import(tenant_id, import_id)
            if record is None:
                raise ValueError("Import introuvable.")
            return record
        self.init()
        with self.session() as connection:
            values.extend([tenant_id, import_id])
            updated = connection.execute(
                f"UPDATE imports SET {', '.join(assignments)} WHERE tenant_id = ? AND id = ?",
                values,
            ).rowcount
            if not updated:
                raise ValueError("Import introuvable.")
        record = self.get_import(tenant_id, import_id)
        if record is None:
            raise ValueError("Import introuvable.")
        return record

    def upsert_contacts(
        self,
        tenant_id: str,
        contacts: list[dict],
        import_id: str,
    ) -> dict:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        ok = 0
        rejected: list[dict] = []
        with self.session() as connection:
            _ensure_tenant(connection, tenant_id)
            owned = connection.execute(
                "SELECT id FROM imports WHERE tenant_id = ? AND id = ?",
                (tenant_id, import_id),
            ).fetchone()
            if owned is None:
                raise ValueError("Import introuvable.")
            for item in contacts:
                parsed, error = _parse_imported_contact(item)
                if parsed is None:
                    rejected.append({"email": str((item or {}).get("email") or ""), "reason": error})
                    continue
                existing = connection.execute(
                    "SELECT contact_id FROM dim_contact WHERE tenant_id = ? AND email = ?",
                    (tenant_id, parsed["email"]),
                ).fetchone()
                if existing:
                    connection.execute(
                        """
                        UPDATE dim_contact SET
                            full_name = ?, segment = ?, marketing_consent = ?,
                            lifecycle_stage = ?, salesforce_id = ?, source_import_id = ?,
                            revenu = ?, depenses = ?, dernier_achat = ?, annee_naissance = ?,
                            a_repondu = ?, date_derniere_reponse = ?,
                            income = ?, recency = ?, spend = ?, response = ?
                        WHERE tenant_id = ? AND email = ?
                        """,
                        (
                            parsed["full_name"],
                            parsed["segment"],
                            parsed["marketing_consent"],
                            parsed["lifecycle_stage"],
                            parsed["salesforce_id"],
                            import_id,
                            parsed["revenu"],
                            parsed["depenses"],
                            parsed["dernier_achat"],
                            parsed["annee_naissance"],
                            parsed["a_repondu"],
                            parsed["date_derniere_reponse"],
                            parsed["income"],
                            parsed["recency"],
                            parsed["spend"],
                            parsed["response"],
                            tenant_id,
                            parsed["email"],
                        ),
                    )
                else:
                    taken = connection.execute(
                        "SELECT 1 FROM dim_contact WHERE tenant_id = ? AND contact_id = ?",
                        (tenant_id, parsed["contact_id"]),
                    ).fetchone()
                    contact_id = parsed["contact_id"] if taken is None else f"IMP-{secrets.token_hex(6)}"
                    connection.execute(
                        """
                        INSERT INTO dim_contact (
                            tenant_id, contact_id, full_name, email, segment,
                            marketing_consent, lifecycle_stage, salesforce_id, source_import_id,
                            revenu, depenses, dernier_achat, annee_naissance,
                            a_repondu, date_derniere_reponse,
                            income, recency, spend, response
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            tenant_id,
                            contact_id,
                            parsed["full_name"],
                            parsed["email"],
                            parsed["segment"],
                            parsed["marketing_consent"],
                            parsed["lifecycle_stage"],
                            parsed["salesforce_id"],
                            import_id,
                            parsed["revenu"],
                            parsed["depenses"],
                            parsed["dernier_achat"],
                            parsed["annee_naissance"],
                            parsed["a_repondu"],
                            parsed["date_derniere_reponse"],
                            parsed["income"],
                            parsed["recency"],
                            parsed["spend"],
                            parsed["response"],
                        ),
                    )
                ok += 1
        return {"rows_ok": ok, "rows_rejected": len(rejected), "rejected": rejected}

    def log_action(self, tenant_id: str, action: str | dict) -> None:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        payload = action if isinstance(action, str) else json.dumps(action, ensure_ascii=False)
        created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        with self.session() as connection:
            _ensure_tenant(connection, tenant_id)
            connection.execute(
                """
                INSERT INTO fact_agent_action (tenant_id, action, created_at)
                VALUES (?, ?, ?)
                """,
                (tenant_id, payload, created_at),
            )

    def logged_actions(self, tenant_id: str) -> list[dict]:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            rows = connection.execute(
                """
                SELECT action_id, tenant_id, action, created_at
                FROM fact_agent_action
                WHERE tenant_id = ?
                ORDER BY action_id
                """,
                (tenant_id,),
            ).fetchall()
        return [_row(row) for row in rows]

    def audience(self, tenant_id: str, segment: str) -> dict:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            row = connection.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    COALESCE(SUM(marketing_consent), 0) AS eligible
                FROM dim_contact
                WHERE tenant_id = ? AND segment = ?
                """,
                (tenant_id, segment),
            ).fetchone()
        total = int(row["total"])
        eligible = int(row["eligible"])
        return {
            "segment": segment,
            "total": total,
            "eligible": eligible,
            "suppressed": total - eligible,
            "source": "sqlite",
        }

    def segments(self, tenant_id: str) -> list[dict]:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            rows = connection.execute(
                """
                SELECT
                    segment,
                    COUNT(*) AS total,
                    COALESCE(SUM(marketing_consent), 0) AS eligible
                FROM dim_contact
                WHERE tenant_id = ?
                GROUP BY segment
                ORDER BY segment
                """,
                (tenant_id,),
            ).fetchall()
        return [
            {
                "segment": row["segment"],
                "total": int(row["total"]),
                "eligible": int(row["eligible"]),
                "suppressed": int(row["total"]) - int(row["eligible"]),
            }
            for row in rows
        ]

    def save_campaign(
        self,
        tenant_id: str,
        *,
        campaign_id: str,
        name: str,
        segment: str,
        channel: str,
        intent: str,
        status: str,
        risk_score: int,
        subject: str,
        body: str,
        cta: str,
        created_at: str,
        sends: int,
        findings: list[dict],
    ) -> None:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            _ensure_tenant(connection, tenant_id)
            connection.execute(
                "DELETE FROM fact_security_finding WHERE tenant_id = ? AND campaign_id = ?",
                (tenant_id, campaign_id),
            )
            connection.execute(
                "DELETE FROM fact_engagement WHERE tenant_id = ? AND campaign_id = ?",
                (tenant_id, campaign_id),
            )
            connection.execute(
                "DELETE FROM dim_campaign WHERE tenant_id = ? AND campaign_id = ?",
                (tenant_id, campaign_id),
            )
            connection.execute(
                """
                INSERT INTO dim_campaign (
                    tenant_id, campaign_id, campaign_name, segment, channel, intent, status,
                    risk_score, subject, body, cta, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tenant_id, campaign_id, name, segment, channel, intent, status,
                    risk_score, subject, body, cta, created_at,
                ),
            )
            connection.execute(
                """
                INSERT INTO fact_engagement (
                    tenant_id, campaign_id, sends, delivered, opens, clicks, conversions, unsubscribes, revenue_eur
                ) VALUES (?, ?, ?, 0, 0, 0, 0, 0, 0)
                """,
                (tenant_id, campaign_id, sends),
            )
            connection.executemany(
                """
                INSERT INTO fact_security_finding (
                    tenant_id, campaign_id, source, code, severity, message, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        tenant_id,
                        campaign_id,
                        item["source"],
                        item["code"],
                        item["severity"],
                        item["message"],
                        created_at,
                    )
                    for item in findings
                ],
            )

    def get_campaign(self, tenant_id: str, campaign_id: str) -> dict | None:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            row = connection.execute(
                f"""
                SELECT {", ".join(_PERFORMANCE_COLUMNS)}
                FROM vw_campaign_performance
                WHERE tenant_id = ? AND campaign_id = ?
                """,
                (tenant_id, campaign_id),
            ).fetchone()
        return _row(row) if row is not None else None

    def performance(self, tenant_id: str) -> list[dict]:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            rows = connection.execute(
                f"""
                SELECT {", ".join(_PERFORMANCE_COLUMNS)}
                FROM vw_campaign_performance
                WHERE tenant_id = ?
                ORDER BY created_at DESC
                """,
                (tenant_id,),
            ).fetchall()
        return [_row(row) for row in rows]

    def findings(self, tenant_id: str) -> list[dict]:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            rows = connection.execute(
                """
                SELECT finding_id, tenant_id, campaign_id, source, code, severity, message, created_at
                FROM fact_security_finding
                WHERE tenant_id = ?
                ORDER BY created_at DESC, finding_id DESC
                """,
                (tenant_id,),
            ).fetchall()
        return [_row(row) for row in rows]

    def save_targeting_run(self, tenant_id: str, target: dict) -> None:
        tenant_id = _require_tenant(tenant_id)
        mix = target.get("mix") if isinstance(target.get("mix"), dict) else {}
        created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        self.init()
        with self.session() as connection:
            _ensure_tenant(connection, tenant_id)
            connection.execute(
                """
                INSERT INTO targeting_run (
                    tenant_id, audience, selected_count, hits, predicted_rate, observed_rate,
                    threshold, mix, source, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (tenant_id) DO UPDATE SET
                    audience = excluded.audience,
                    selected_count = excluded.selected_count,
                    hits = excluded.hits,
                    predicted_rate = excluded.predicted_rate,
                    observed_rate = excluded.observed_rate,
                    threshold = excluded.threshold,
                    mix = excluded.mix,
                    source = excluded.source,
                    created_at = excluded.created_at
                """,
                (
                    tenant_id,
                    int(target.get("audience") or 0),
                    int(target.get("selected_count") or 0),
                    int(target.get("hits") or 0),
                    float(target.get("rate") or 0.0),
                    float(target.get("base_rate") or 0.0),
                    float(target.get("threshold") or 0.0),
                    json.dumps(mix, ensure_ascii=False),
                    target.get("source"),
                    created_at,
                ),
            )

    def get_targeting_run(self, tenant_id: str) -> dict | None:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            row = connection.execute(
                """
                SELECT audience, selected_count, hits, predicted_rate, observed_rate,
                       threshold, mix, source, created_at
                FROM targeting_run
                WHERE tenant_id = ?
                """,
                (tenant_id,),
            ).fetchone()
        if row is None:
            return None
        mix: dict[str, int] = {}
        raw = row["mix"]
        if raw:
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                mix = {str(key): int(value) for key, value in loaded.items()}
        return {
            "audience": int(row["audience"]),
            "selected_count": int(row["selected_count"]),
            "hits": int(row["hits"]),
            "predicted_rate": float(row["predicted_rate"]),
            "observed_rate": float(row["observed_rate"]),
            "threshold": float(row["threshold"]),
            "mix": mix,
            "source": row["source"],
            "created_at": row["created_at"],
        }

    def upsert_campaign_draft(
        self,
        tenant_id: str,
        *,
        draft_id: str | None = None,
        created_by: str | None = None,
        brief: str = "",
        segment: str = "",
        channel: str = "email",
        step: int = 1,
        payload: dict | None = None,
        status: str = "draft",
    ) -> dict:
        tenant_id = _require_tenant(tenant_id)
        if status not in {"draft", "ready"}:
            raise ValueError("Le statut du brouillon doit être draft ou ready.")
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        blob = json.dumps(payload or {}, ensure_ascii=False)
        self.init()
        with self.session() as connection:
            _ensure_tenant(connection, tenant_id)
            if draft_id:
                owned = connection.execute(
                    "SELECT id FROM campaign_drafts WHERE tenant_id = ? AND id = ?",
                    (tenant_id, draft_id),
                ).fetchone()
                if owned is None:
                    raise ValueError("Brouillon introuvable.")
                connection.execute(
                    """
                    UPDATE campaign_drafts SET
                        brief = ?, segment = ?, channel = ?, step = ?, payload = ?,
                        status = ?, updated_at = ?
                    WHERE tenant_id = ? AND id = ?
                    """,
                    (brief, segment, channel, int(step), blob, status, now, tenant_id, draft_id),
                )
            else:
                draft_id = secrets.token_hex(12)
                connection.execute(
                    """
                    INSERT INTO campaign_drafts (
                        id, tenant_id, created_by, brief, segment, channel, step,
                        payload, status, updated_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        draft_id, tenant_id, created_by, brief, segment, channel,
                        int(step), blob, status, now, now,
                    ),
                )
        record = self.get_campaign_draft(tenant_id, draft_id)
        if record is None:
            raise RuntimeError("Brouillon introuvable après enregistrement.")
        return record

    def get_campaign_draft(self, tenant_id: str, draft_id: str) -> dict | None:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        with self.session() as connection:
            row = connection.execute(
                """
                SELECT d.id, d.tenant_id, d.created_by, d.brief, d.segment, d.channel, d.step,
                       d.payload, d.status, d.updated_at, d.created_at, u.email AS author_email
                FROM campaign_drafts d
                LEFT JOIN users u
                  ON u.id = d.created_by AND u.tenant_id = d.tenant_id
                WHERE d.tenant_id = ? AND d.id = ?
                """,
                (tenant_id, draft_id),
            ).fetchone()
        if row is None:
            return None
        item = _row(row)
        try:
            item["payload"] = json.loads(item["payload"] or "{}")
        except json.JSONDecodeError:
            item["payload"] = {}
        return item

    def list_campaign_drafts(
        self,
        tenant_id: str,
        *,
        status: str = "ready",
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:
        """Liste légère des brouillons d'un tenant (sans payload complet)."""
        tenant_id = _require_tenant(tenant_id)
        if status not in {"draft", "ready"}:
            raise ValueError("Le statut doit être draft ou ready.")
        limit = max(1, min(int(limit), 50))
        offset = max(0, int(offset))
        self.init()
        with self.session() as connection:
            rows = connection.execute(
                """
                SELECT d.id, d.segment, d.channel, d.status, d.payload,
                       d.created_at, d.updated_at, u.email AS author_email
                FROM campaign_drafts d
                LEFT JOIN users u
                  ON u.id = d.created_by AND u.tenant_id = d.tenant_id
                WHERE d.tenant_id = ? AND d.status = ?
                ORDER BY d.updated_at DESC
                LIMIT ? OFFSET ?
                """,
                (tenant_id, status, limit, offset),
            ).fetchall()
        items: list[dict] = []
        for row in rows:
            item = _row(row)
            payload_raw = item.pop("payload", "{}")
            try:
                payload = json.loads(payload_raw or "{}")
            except json.JSONDecodeError:
                payload = {}
            versions = payload.get("versions") if isinstance(payload, dict) else None
            subject = ""
            if isinstance(versions, list) and versions:
                first = versions[0] if isinstance(versions[0], dict) else {}
                subject = str(first.get("subject") or "")
            items.append(
                {
                    "id": item["id"],
                    "segment": item.get("segment") or "",
                    "channel": item.get("channel") or "",
                    "status": item.get("status") or "",
                    "subject": subject,
                    "created_at": item.get("created_at"),
                    "updated_at": item.get("updated_at"),
                    "author_email": item.get("author_email") or "",
                }
            )
        return items

    def dashboard(self, tenant_id: str, user_id: str | None = None) -> dict:
        tenant_id = _require_tenant(tenant_id)
        self.init()
        now = datetime.now(timezone.utc).replace(microsecond=0)
        cutoff = (now - timedelta(days=30)).isoformat()
        cutoff_7d = (now - timedelta(days=7)).isoformat()
        with self.session() as connection:
            contacts_count = int(
                connection.execute(
                    "SELECT COUNT(*) AS n FROM dim_contact WHERE tenant_id = ?",
                    (tenant_id,),
                ).fetchone()["n"]
            )
            labeled = connection.execute(
                """
                SELECT COUNT(*) AS n, COALESCE(AVG(CAST(a_repondu AS REAL)), 0) AS rate
                FROM dim_contact
                WHERE tenant_id = ? AND a_repondu IS NOT NULL
                """,
                (tenant_id,),
            ).fetchone()
            status_rows = connection.execute(
                """
                SELECT status, COUNT(*) AS n
                FROM dim_campaign
                WHERE tenant_id = ?
                GROUP BY status
                """,
                (tenant_id,),
            ).fetchall()
            imports = connection.execute(
                """
                SELECT id, filename, status, rows_ok, rows_rejected, created_at
                FROM imports
                WHERE tenant_id = ?
                ORDER BY created_at DESC, id DESC
                LIMIT 8
                """,
                (tenant_id,),
            ).fetchall()
            alerts = connection.execute(
                """
                SELECT
                    code AS type,
                    COUNT(*) AS count,
                    CASE
                        WHEN SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) > 0 THEN 'critical'
                        WHEN SUM(CASE WHEN severity = 'warning' THEN 1 ELSE 0 END) > 0 THEN 'warning'
                        ELSE 'info'
                    END AS severity
                FROM fact_security_finding
                WHERE tenant_id = ? AND created_at >= ?
                GROUP BY code
                ORDER BY count DESC, type
                """,
                (tenant_id, cutoff),
            ).fetchall()
            daily = connection.execute(
                """
                SELECT substr(created_at, 1, 10) AS day, COUNT(*) AS count
                FROM fact_security_finding
                WHERE tenant_id = ? AND created_at >= ?
                GROUP BY day
                ORDER BY day
                """,
                (tenant_id, cutoff),
            ).fetchall()
            targeting = connection.execute(
                """
                SELECT audience, selected_count, hits, predicted_rate, observed_rate,
                       threshold, mix, source, created_at
                FROM targeting_run
                WHERE tenant_id = ?
                """,
                (tenant_id,),
            ).fetchone()
            engagement = connection.execute(
                """
                SELECT
                    COALESCE(SUM(sends), 0) AS sends,
                    COALESCE(SUM(delivered), 0) AS delivered,
                    COALESCE(SUM(opens), 0) AS opens,
                    COALESCE(SUM(clicks), 0) AS clicks
                FROM fact_engagement
                WHERE tenant_id = ?
                """,
                (tenant_id,),
            ).fetchone()
            campaigns = connection.execute(
                """
                SELECT campaign_id, campaign_name, status, created_at
                FROM dim_campaign
                WHERE tenant_id = ?
                ORDER BY created_at DESC
                LIMIT 6
                """,
                (tenant_id,),
            ).fetchall()
            actions = connection.execute(
                """
                SELECT action, created_at
                FROM fact_agent_action
                WHERE tenant_id = ?
                ORDER BY action_id DESC
                LIMIT 6
                """,
                (tenant_id,),
            ).fetchall()
            alerts_7d = int(
                connection.execute(
                    """
                    SELECT COUNT(*) AS n
                    FROM fact_security_finding
                    WHERE tenant_id = ? AND created_at >= ?
                    """,
                    (tenant_id, cutoff_7d),
                ).fetchone()["n"]
            )
            imports_rejected = int(
                connection.execute(
                    """
                    SELECT COUNT(*) AS n
                    FROM imports
                    WHERE tenant_id = ? AND COALESCE(rows_rejected, 0) > 0
                    """,
                    (tenant_id,),
                ).fetchone()["n"]
            )
            ready_drafts = int(
                connection.execute(
                    """
                    SELECT COUNT(*) AS n
                    FROM campaign_drafts
                    WHERE tenant_id = ? AND status = 'ready'
                    """,
                    (tenant_id,),
                ).fetchone()["n"]
            )
            own_drafts = 0
            if user_id:
                own_drafts = int(
                    connection.execute(
                        """
                        SELECT COUNT(*) AS n
                        FROM campaign_drafts
                        WHERE tenant_id = ? AND created_by = ? AND status = 'draft'
                        """,
                        (tenant_id, user_id),
                    ).fetchone()["n"]
                )
            findings_recent = connection.execute(
                """
                SELECT code, created_at
                FROM fact_security_finding
                WHERE tenant_id = ?
                ORDER BY created_at DESC
                LIMIT 6
                """,
                (tenant_id,),
            ).fetchall()
            contact_placeholders = ", ".join("?" * len(_DEMO_CONTACT_IDS))
            campaign_placeholders = ", ".join("?" * len(_DEMO_CAMPAIGN_IDS))
            engagement_split = connection.execute(
                f"""
                SELECT
                    COALESCE(SUM(
                        CASE WHEN campaign_id IN ({campaign_placeholders})
                        THEN COALESCE(sends, 0) + COALESCE(delivered, 0)
                             + COALESCE(opens, 0) + COALESCE(clicks, 0)
                        ELSE 0 END
                    ), 0) AS demo_n,
                    COALESCE(SUM(
                        CASE WHEN campaign_id NOT IN ({campaign_placeholders})
                        THEN COALESCE(sends, 0) + COALESCE(delivered, 0)
                             + COALESCE(opens, 0) + COALESCE(clicks, 0)
                        ELSE 0 END
                    ), 0) AS other_n
                FROM fact_engagement
                WHERE tenant_id = ?
                """,
                (*_DEMO_CAMPAIGN_IDS, *_DEMO_CAMPAIGN_IDS, tenant_id),
            ).fetchone()
            labeled_split = connection.execute(
                f"""
                SELECT
                    COALESCE(SUM(CASE WHEN contact_id IN ({contact_placeholders}) THEN 1 ELSE 0 END), 0)
                        AS demo_n,
                    COALESCE(SUM(CASE WHEN contact_id NOT IN ({contact_placeholders}) THEN 1 ELSE 0 END), 0)
                        AS other_n
                FROM dim_contact
                WHERE tenant_id = ? AND a_repondu IS NOT NULL
                """,
                (*_DEMO_CONTACT_IDS, *_DEMO_CONTACT_IDS, tenant_id),
            ).fetchone()
            demo_contacts = int(
                connection.execute(
                    f"""
                    SELECT COUNT(*) AS n FROM dim_contact
                    WHERE tenant_id = ? AND contact_id IN ({contact_placeholders})
                    """,
                    (tenant_id, *_DEMO_CONTACT_IDS),
                ).fetchone()["n"]
            )
            own_contacts = int(
                connection.execute(
                    f"""
                    SELECT COUNT(*) AS n FROM dim_contact
                    WHERE tenant_id = ? AND contact_id NOT IN ({contact_placeholders})
                    """,
                    (tenant_id, *_DEMO_CONTACT_IDS),
                ).fetchone()["n"]
            )
            demo_campaigns = int(
                connection.execute(
                    f"""
                    SELECT COUNT(*) AS n FROM dim_campaign
                    WHERE tenant_id = ? AND campaign_id IN ({campaign_placeholders})
                    """,
                    (tenant_id, *_DEMO_CAMPAIGN_IDS),
                ).fetchone()["n"]
            )
            own_campaigns = int(
                connection.execute(
                    f"""
                    SELECT COUNT(*) AS n FROM dim_campaign
                    WHERE tenant_id = ? AND campaign_id NOT IN ({campaign_placeholders})
                    """,
                    (tenant_id, *_DEMO_CAMPAIGN_IDS),
                ).fetchone()["n"]
            )

        by_status = {"approved": 0, "needs_review": 0, "blocked": 0}
        for row in status_rows:
            status = str(row["status"])
            if status in by_status:
                by_status[status] = int(row["n"])

        mix: dict[str, int] = {}
        targeting_payload = {
            "selected_count": 0,
            "audience": 0,
            "hits": 0,
            "threshold": None,
            "mix": mix,
            "source": None,
            "created_at": None,
        }
        predicted = None
        if targeting is not None:
            raw_mix = targeting["mix"]
            if raw_mix:
                loaded = json.loads(raw_mix)
                if isinstance(loaded, dict):
                    mix = {str(key): int(value) for key, value in loaded.items()}
            targeting_payload = {
                "selected_count": int(targeting["selected_count"]),
                "audience": int(targeting["audience"]),
                "hits": int(targeting["hits"]),
                "threshold": float(targeting["threshold"]),
                "mix": mix,
                "source": targeting["source"],
                "created_at": targeting["created_at"],
            }
            predicted = float(targeting["predicted_rate"])

        counts_by_day = {row["day"]: int(row["count"]) for row in daily}
        series = []
        for offset in range(29, -1, -1):
            day = (now - timedelta(days=offset)).date().isoformat()
            series.append({"day": day, "count": counts_by_day.get(day, 0)})

        imports_recent = [_row(row) for row in imports]
        activity = _dashboard_activity(campaigns, imports_recent, actions, findings_recent)
        labeled_n = int(labeled["n"])
        badge = model_badge(tenant_id, labeled_n)
        targeting_payload["labeled_count"] = labeled_n
        targeting_payload["badge"] = badge["code"]
        targeting_payload["badge_label"] = badge["label"]
        campaign_total = sum(by_status.values())
        alerts_30d = [
            {"type": row["type"], "count": int(row["count"]), "severity": row["severity"]}
            for row in alerts
        ]
        flags = sample_flags(
            demo_engagement=int(engagement_split["demo_n"] or 0),
            other_engagement=int(engagement_split["other_n"] or 0),
            labeled_demo=int(labeled_split["demo_n"] or 0),
            labeled_other=int(labeled_split["other_n"] or 0),
            demo_assets=demo_contacts + demo_campaigns,
            own_assets=own_contacts + own_campaigns,
        )
        return {
            "contacts_count": contacts_count,
            "is_empty": contacts_count == 0 and campaign_total == 0,
            "imports_recent": imports_recent,
            "campaigns_by_status": by_status,
            "prepared_sends": int(engagement["sends"] or 0),
            "delivered": int(engagement["delivered"] or 0),
            "opens": int(engagement["opens"] or 0),
            "clicks": int(engagement["clicks"] or 0),
            "response": {
                "predicted": predicted,
                "observed": float(labeled["rate"]) if labeled_n else None,
                "labeled_contacts": labeled_n,
            },
            "security_alerts_30d": alerts_30d,
            "alerts_by_kind": summarize_alerts(alerts_30d),
            "targeting": targeting_payload,
            "alerts_by_day": series,
            "activity": activity,
            "todo_counts": {
                "contacts_count": contacts_count,
                "needs_review": by_status["needs_review"],
                "imports_rejected": imports_rejected,
                "alerts_7d": alerts_7d,
                "ready_drafts": ready_drafts,
                "own_drafts": own_drafts,
                "selected_count": int(targeting_payload["selected_count"] or 0),
            },
            "engagement_is_sample": flags["engagement_is_sample"],
            "observed_is_sample": flags["observed_is_sample"],
            "is_demo_workspace": flags["is_demo_workspace"],
        }

    def load_demo(self, tenant_id: str) -> dict:
        """Copie les contacts et campagnes d'exemple dans ce tenant, sans toucher aux autres."""
        tenant_id = _require_tenant(tenant_id)
        self.init()
        contact_ids = [item[0] for item in _CONTACTS]
        campaign_ids = [item[0] for item in _CAMPAIGNS]
        with self.session() as connection:
            _ensure_tenant(connection, tenant_id)
            before_contacts = _count_ids(connection, "dim_contact", "contact_id", tenant_id, contact_ids)
            before_campaigns = _count_ids(connection, "dim_campaign", "campaign_id", tenant_id, campaign_ids)
            _insert_demo(connection, tenant_id, force_consent=True)
            after_contacts = _count_ids(connection, "dim_contact", "contact_id", tenant_id, contact_ids)
            after_campaigns = _count_ids(connection, "dim_campaign", "campaign_id", tenant_id, campaign_ids)
            total_contacts = int(
                connection.execute(
                    "SELECT COUNT(*) AS n FROM dim_contact WHERE tenant_id = ?",
                    (tenant_id,),
                ).fetchone()["n"]
            )
            total_campaigns = int(
                connection.execute(
                    "SELECT COUNT(*) AS n FROM dim_campaign WHERE tenant_id = ?",
                    (tenant_id,),
                ).fetchone()["n"]
            )
        created = after_contacts > before_contacts or after_campaigns > before_campaigns
        if created:
            self.log_action(
                tenant_id,
                {
                    "name": "demo_load_attestation",
                    "contacts": len(_CONTACTS),
                    "campaigns": len(_CAMPAIGNS),
                },
            )
        return {
            "contacts": total_contacts,
            "campaigns": total_campaigns,
            "demo_contacts": len(_CONTACTS),
            "demo_campaigns": len(_CAMPAIGNS),
            "already_loaded": not created,
        }

    def _migrate_legacy(self, connection: sqlite3.Connection) -> None:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS tenants (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        _ensure_tenant(connection, DEFAULT_TENANT, "Démo")
        for table in _TENANTED_TABLES:
            if not _table_exists(connection, table):
                continue
            if "tenant_id" in _table_columns(connection, table):
                continue
            connection.execute(
                f"ALTER TABLE {table} ADD COLUMN tenant_id TEXT NOT NULL DEFAULT '{DEFAULT_TENANT}'"
            )
        if _table_exists(connection, "dim_contact"):
            columns = _table_columns(connection, "dim_contact")
            extras = {
                "source_import_id": "TEXT",
                "income": "REAL",
                "recency": "REAL",
                "spend": "REAL",
                "purchases": "REAL",
                "accepted_campaigns": "INTEGER",
                "response": "INTEGER",
                "revenu": "REAL",
                "depenses": "REAL",
                "dernier_achat": "REAL",
                "annee_naissance": "INTEGER",
                "a_repondu": "INTEGER",
                "date_derniere_reponse": "TEXT",
            }
            for name, kind in extras.items():
                if name not in columns:
                    connection.execute(f"ALTER TABLE dim_contact ADD COLUMN {name} {kind}")

    def _rebuild_composite_keys(self, connection: sqlite3.Connection) -> bool:
        """Passe les anciennes PK (campaign_id) à (tenant_id, campaign_id)."""
        changed = False
        connection.execute("PRAGMA foreign_keys = OFF")
        try:
            if _table_exists(connection, "dim_contact") and _primary_key_columns(
                connection, "dim_contact"
            ) != ["tenant_id", "contact_id"]:
                contact_cols = _table_columns(connection, "dim_contact")
                extra = {
                    name: name if name in contact_cols else "NULL"
                    for name in _CONTACT_FEATURE_COLUMNS
                }
                connection.executescript(
                    f"""
                    DROP TABLE IF EXISTS dim_contact_new;
                    CREATE TABLE dim_contact_new (
                        tenant_id TEXT NOT NULL,
                        contact_id TEXT NOT NULL,
                        full_name TEXT NOT NULL,
                        email TEXT NOT NULL,
                        segment TEXT NOT NULL,
                        marketing_consent INTEGER NOT NULL CHECK (marketing_consent IN (0, 1)),
                        lifecycle_stage TEXT NOT NULL,
                        salesforce_id TEXT,
                        source_import_id TEXT,
                        income REAL,
                        recency REAL,
                        spend REAL,
                        purchases REAL,
                        accepted_campaigns INTEGER,
                        response INTEGER,
                        revenu REAL,
                        depenses REAL,
                        dernier_achat REAL,
                        annee_naissance INTEGER,
                        a_repondu INTEGER,
                        date_derniere_reponse TEXT,
                        PRIMARY KEY (tenant_id, contact_id),
                        FOREIGN KEY (tenant_id) REFERENCES tenants (id),
                        FOREIGN KEY (source_import_id) REFERENCES imports (id)
                    );
                    INSERT INTO dim_contact_new (
                        tenant_id, contact_id, full_name, email, segment,
                        marketing_consent, lifecycle_stage, salesforce_id, source_import_id,
                        income, recency, spend, purchases, accepted_campaigns, response,
                        revenu, depenses, dernier_achat, annee_naissance,
                        a_repondu, date_derniere_reponse
                    )
                    SELECT tenant_id, contact_id, full_name, email, segment,
                           marketing_consent, lifecycle_stage, salesforce_id, {extra['source_import_id']},
                           {extra['income']}, {extra['recency']}, {extra['spend']}, {extra['purchases']},
                           {extra['accepted_campaigns']}, {extra['response']},
                           {extra['revenu']}, {extra['depenses']}, {extra['dernier_achat']},
                           {extra['annee_naissance']}, {extra['a_repondu']}, {extra['date_derniere_reponse']}
                    FROM dim_contact;
                    DROP TABLE dim_contact;
                    ALTER TABLE dim_contact_new RENAME TO dim_contact;
                    """
                )
                changed = True
            if _table_exists(connection, "dim_campaign") and _primary_key_columns(
                connection, "dim_campaign"
            ) != ["tenant_id", "campaign_id"]:
                connection.executescript(
                    """
                    DROP VIEW IF EXISTS vw_campaign_performance;
                    DROP TABLE IF EXISTS dim_campaign_new;
                    DROP TABLE IF EXISTS fact_engagement_new;
                    DROP TABLE IF EXISTS fact_security_finding_new;
                    CREATE TABLE dim_campaign_new (
                        tenant_id TEXT NOT NULL,
                        campaign_id TEXT NOT NULL,
                        campaign_name TEXT NOT NULL,
                        segment TEXT NOT NULL,
                        channel TEXT NOT NULL CHECK (channel IN ('email', 'sms', 'social')),
                        intent TEXT NOT NULL,
                        status TEXT NOT NULL CHECK (status IN ('approved', 'needs_review', 'blocked')),
                        risk_score INTEGER NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
                        subject TEXT NOT NULL DEFAULT '',
                        body TEXT NOT NULL DEFAULT '',
                        cta TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        PRIMARY KEY (tenant_id, campaign_id),
                        FOREIGN KEY (tenant_id) REFERENCES tenants (id)
                    );
                    INSERT INTO dim_campaign_new (
                        tenant_id, campaign_id, campaign_name, segment, channel, intent, status,
                        risk_score, subject, body, cta, created_at
                    )
                    SELECT tenant_id, campaign_id, campaign_name, segment, channel, intent, status,
                           risk_score, subject, body, cta, created_at
                    FROM dim_campaign;
                    CREATE TABLE fact_engagement_new (
                        tenant_id TEXT NOT NULL,
                        campaign_id TEXT NOT NULL,
                        sends INTEGER NOT NULL DEFAULT 0,
                        delivered INTEGER NOT NULL DEFAULT 0,
                        opens INTEGER NOT NULL DEFAULT 0,
                        clicks INTEGER NOT NULL DEFAULT 0,
                        conversions INTEGER NOT NULL DEFAULT 0,
                        unsubscribes INTEGER NOT NULL DEFAULT 0,
                        revenue_eur REAL NOT NULL DEFAULT 0,
                        PRIMARY KEY (tenant_id, campaign_id),
                        FOREIGN KEY (tenant_id, campaign_id)
                            REFERENCES dim_campaign_new (tenant_id, campaign_id)
                    );
                    INSERT INTO fact_engagement_new (
                        tenant_id, campaign_id, sends, delivered, opens, clicks,
                        conversions, unsubscribes, revenue_eur
                    )
                    SELECT tenant_id, campaign_id, sends, delivered, opens, clicks,
                           conversions, unsubscribes, revenue_eur
                    FROM fact_engagement;
                    CREATE TABLE fact_security_finding_new (
                        finding_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        tenant_id TEXT NOT NULL,
                        campaign_id TEXT,
                        source TEXT NOT NULL,
                        code TEXT NOT NULL,
                        severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
                        message TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        FOREIGN KEY (tenant_id) REFERENCES tenants (id),
                        FOREIGN KEY (tenant_id, campaign_id)
                            REFERENCES dim_campaign_new (tenant_id, campaign_id)
                    );
                    INSERT INTO fact_security_finding_new (
                        finding_id, tenant_id, campaign_id, source, code, severity, message, created_at
                    )
                    SELECT finding_id, tenant_id, campaign_id, source, code, severity, message, created_at
                    FROM fact_security_finding;
                    DROP TABLE fact_security_finding;
                    DROP TABLE fact_engagement;
                    DROP TABLE dim_campaign;
                    ALTER TABLE dim_campaign_new RENAME TO dim_campaign;
                    ALTER TABLE fact_engagement_new RENAME TO fact_engagement;
                    ALTER TABLE fact_security_finding_new RENAME TO fact_security_finding;
                    """
                )
                changed = True
        finally:
            connection.execute("PRAGMA foreign_keys = ON")
        return changed

    def _backfill_tenants(self, connection: sqlite3.Connection) -> None:
        _ensure_tenant(connection, DEFAULT_TENANT, "Démo")
        created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
        for table in _TENANTED_TABLES:
            if not _table_exists(connection, table):
                continue
            if "tenant_id" not in _table_columns(connection, table):
                continue
            connection.execute(
                f"""
                INSERT OR IGNORE INTO tenants (id, name, created_at)
                SELECT DISTINCT tenant_id, tenant_id, ?
                FROM {table}
                WHERE tenant_id IS NOT NULL AND tenant_id != ''
                """,
                (created_at,),
            )
            connection.execute(
                f"UPDATE {table} SET tenant_id = ? WHERE tenant_id IS NULL OR tenant_id = ''",
                (DEFAULT_TENANT,),
            )

    def _seed(self, connection: sqlite3.Connection) -> None:
        _ensure_tenant(connection, DEFAULT_TENANT, "Démo")
        existing = connection.execute(
            "SELECT COUNT(*) AS n FROM dim_campaign WHERE tenant_id = ?",
            (DEFAULT_TENANT,),
        ).fetchone()["n"]
        if existing:
            return
        _insert_demo(connection, DEFAULT_TENANT, force_consent=False)


def _count_ids(
    connection: sqlite3.Connection,
    table: str,
    column: str,
    tenant_id: str,
    ids: list[str],
) -> int:
    if not ids:
        return 0
    placeholders = ",".join("?" * len(ids))
    row = connection.execute(
        f"SELECT COUNT(*) AS n FROM {table} WHERE tenant_id = ? AND {column} IN ({placeholders})",
        (tenant_id, *ids),
    ).fetchone()
    return int(row["n"])


def _insert_demo(connection: sqlite3.Connection, tenant_id: str, *, force_consent: bool) -> dict:
    contacts_added = 0
    for item in _CONTACTS:
        consent = 1 if force_consent else item[4]
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO dim_contact (
                tenant_id, contact_id, full_name, email, segment, marketing_consent, lifecycle_stage, salesforce_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (tenant_id, item[0], item[1], item[2], item[3], consent, item[5], item[6]),
        )
        contacts_added += cursor.rowcount
    campaigns_added = 0
    for item in _CAMPAIGNS:
        (
            campaign_id, name, segment, channel, intent, status, score, created_at,
            sends, delivered, opens, clicks, conversions, unsubscribes, revenue,
        ) = item
        cursor = connection.execute(
            """
            INSERT OR IGNORE INTO dim_campaign (
                tenant_id, campaign_id, campaign_name, segment, channel, intent, status,
                risk_score, subject, body, cta, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', '', '', ?)
            """,
            (tenant_id, campaign_id, name, segment, channel, intent, status, score, created_at),
        )
        campaigns_added += cursor.rowcount
        connection.execute(
            """
            INSERT OR IGNORE INTO fact_engagement (
                tenant_id, campaign_id, sends, delivered, opens, clicks, conversions, unsubscribes, revenue_eur
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (tenant_id, campaign_id, sends, delivered, opens, clicks, conversions, unsubscribes, revenue),
        )
    for item in _FINDINGS:
        exists = connection.execute(
            """
            SELECT 1 FROM fact_security_finding
            WHERE tenant_id = ? AND campaign_id = ? AND code = ?
            """,
            (tenant_id, item[0], item[2]),
        ).fetchone()
        if exists:
            continue
        connection.execute(
            """
            INSERT INTO fact_security_finding (
                tenant_id, campaign_id, source, code, severity, message, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, '2026-10-20T09:00:00+00:00')
            """,
            (tenant_id, *item),
        )
    return {"contacts": contacts_added, "campaigns": campaigns_added}


def export_power_bi(tenant_id: str, target: Path | None = None) -> list[Path]:
    tenant_id = _require_tenant(tenant_id)
    database = Database()
    folder = target or export_dir()
    folder.mkdir(parents=True, exist_ok=True)
    performance_path = folder / "campaign_performance.csv"
    findings_path = folder / "security_findings.csv"
    _write_csv(performance_path, _PERFORMANCE_COLUMNS, database.performance(tenant_id))
    finding_columns = ("finding_id", "campaign_id", "source", "code", "severity", "message", "created_at")
    _write_csv(findings_path, finding_columns, database.findings(tenant_id))
    return [performance_path, findings_path]


def _require_tenant(tenant_id: str) -> str:
    if not isinstance(tenant_id, str) or not tenant_id.strip():
        raise ValueError("tenant_id est obligatoire.")
    return tenant_id.strip()


def _require_email(email: str) -> str:
    if not isinstance(email, str) or "@" not in email.strip():
        raise ValueError("L'e-mail est obligatoire.")
    return email.strip().casefold()


def _require_role(role: str) -> str:
    if role not in {"admin", "member"}:
        raise ValueError("Le rôle doit être admin ou member.")
    return role


def _parse_imported_contact(item: object) -> tuple[dict | None, str]:
    if not isinstance(item, dict):
        return None, "ligne invalide"
    email = str(item.get("email") or "").strip()
    if "@" not in email:
        return None, "e-mail manquant"
    full_name = str(item.get("full_name") or "").strip()
    if not full_name:
        return None, "nom manquant"
    contact_id = str(item.get("contact_id") or "").strip() or f"IMP-{secrets.token_hex(6)}"
    segment = str(item.get("segment") or "").strip() or "Prospects chauds"
    lifecycle = str(item.get("lifecycle_stage") or "").strip() or "Lead"
    salesforce = str(item.get("salesforce_id") or "").strip() or None
    features = _synced_features(
        income=item.get("income"),
        recency=item.get("recency"),
        spend=item.get("spend"),
        response=item.get("response"),
        revenu=item.get("revenu"),
        depenses=item.get("depenses"),
        dernier_achat=_first_present(item, "dernier_achat", "derniere_achat"),
        annee_naissance=item.get("annee_naissance"),
        a_repondu=item.get("a_repondu"),
        date_derniere_reponse=item.get("date_derniere_reponse"),
    )
    return {
        "contact_id": contact_id,
        "full_name": full_name,
        "email": email,
        "segment": segment,
        "marketing_consent": 1 if item.get("marketing_consent", 1) else 0,
        "lifecycle_stage": lifecycle,
        "salesforce_id": salesforce,
        **features,
    }, ""


def _first_present(item: dict, *keys: str) -> object:
    for key in keys:
        if key in item and item[key] not in (None, ""):
            return item[key]
    return None


def _synced_features(
    *,
    income: object = None,
    recency: object = None,
    spend: object = None,
    purchases: object = None,
    accepted_campaigns: object = None,
    response: object = None,
    revenu: object = None,
    depenses: object = None,
    dernier_achat: object = None,
    annee_naissance: object = None,
    a_repondu: object = None,
    date_derniere_reponse: object = None,
) -> dict:
    revenu_val = _optional_number(revenu if revenu not in (None, "") else income)
    depenses_val = _optional_number(depenses if depenses not in (None, "") else spend)
    dernier_val = _optional_number(dernier_achat if dernier_achat not in (None, "") else recency)
    year_val = _optional_int(annee_naissance)
    label = _optional_flag(a_repondu if a_repondu not in (None, "") else response)
    date_val = str(date_derniere_reponse).strip() if date_derniere_reponse not in (None, "") else None
    return {
        "income": revenu_val,
        "recency": dernier_val,
        "spend": depenses_val,
        "purchases": _optional_number(purchases),
        "accepted_campaigns": _optional_int(accepted_campaigns),
        "response": label,
        "revenu": revenu_val,
        "depenses": depenses_val,
        "dernier_achat": dernier_val,
        "annee_naissance": year_val,
        "a_repondu": label,
        "date_derniere_reponse": date_val or None,
    }


def _optional_number(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _optional_int(value: object) -> int | None:
    number = _optional_number(value)
    if number is None:
        return None
    return int(number)


def _optional_flag(value: object) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)) and value in (0, 1):
        return int(value)
    return None


def _ensure_tenant(connection: sqlite3.Connection, tenant_id: str, name: str | None = None) -> None:
    created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    connection.execute(
        "INSERT OR IGNORE INTO tenants (id, name, created_at) VALUES (?, ?, ?)",
        (tenant_id, name or tenant_id, created_at),
    )


def _table_exists(connection: sqlite3.Connection, table: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table,),
    ).fetchone()
    return row is not None


def _table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return {row["name"] for row in rows}


def _primary_key_columns(connection: sqlite3.Connection, table: str) -> list[str]:
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    keyed = [(int(row["pk"]), row["name"]) for row in rows if int(row["pk"]) > 0]
    keyed.sort()
    return [name for _, name in keyed]


def _write_csv(path: Path, columns: tuple[str, ...], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({column: _csv_value(row.get(column)) for column in columns})


def _csv_value(value: object) -> object:
    if isinstance(value, float):
        return f"{value:.6f}"
    if value is None:
        return ""
    return value


def _dashboard_activity(campaigns, imports: list[dict], actions, findings=None) -> list[dict]:
    items: list[dict] = []
    for row in campaigns:
        items.append(
            {
                "kind": "campaign",
                "title": row["campaign_name"],
                "status": row["status"],
                "at": row["created_at"],
            }
        )
    for item in imports:
        items.append(
            {
                "kind": "import",
                "title": item["filename"],
                "status": item["status"],
                "at": item["created_at"],
            }
        )
    for row in actions:
        label = row["action"]
        try:
            parsed = json.loads(label)
            if isinstance(parsed, dict) and parsed.get("name"):
                label = str(parsed["name"])
        except (TypeError, json.JSONDecodeError):
            pass
        items.append(
            {
                "kind": "action",
                "title": action_title(label),
                "status": None,
                "at": row["created_at"],
            }
        )
    for row in findings or []:
        kind_code = classify_alert_code(row["code"])
        items.append(
            {
                "kind": "alert",
                "title": ALERT_KIND_LABELS.get(kind_code, "Alerte"),
                "status": None,
                "at": row["created_at"],
            }
        )
    items.sort(key=lambda item: str(item.get("at") or ""), reverse=True)
    return items[:5]


def _row(row: sqlite3.Row) -> dict:
    return {key: row[key] for key in row.keys()}


def _contact_row(row: sqlite3.Row) -> dict:
    item = _row(row)
    item["marketing_consent"] = bool(item["marketing_consent"])
    label = item.get("a_repondu")
    if label is None:
        label = item.get("response")
    if label is not None:
        item["a_repondu"] = bool(int(label))
        item["response"] = int(label)
    if item.get("revenu") is None and item.get("income") is not None:
        item["revenu"] = item["income"]
    if item.get("depenses") is None and item.get("spend") is not None:
        item["depenses"] = item["spend"]
    if item.get("dernier_achat") is None and item.get("recency") is not None:
        item["dernier_achat"] = item["recency"]
    if item.get("annee_naissance") is not None:
        item["annee_naissance"] = int(item["annee_naissance"])
    return item
