"""Routes d'import CSV : JWT obligatoire, tenant uniquement depuis le jeton."""

from __future__ import annotations

import csv
import io
import json
from typing import Callable

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from trustcampaign.core.importer import header_has_consent, validate_rows
from trustcampaign.infra.store import Database

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 50_000


def build_router(get_current_user: Callable, require_admin: Callable | None = None) -> APIRouter:
    router = APIRouter(tags=["imports"])
    admin_dep = require_admin or get_current_user

    @router.post("/imports")
    async def upload_import(
        user: tuple[str, str, str] = Depends(admin_dep),
        file: UploadFile = File(...),
        consent_confirmed: str | None = Form(None),
    ) -> dict:
        user_id, tenant_id, _role = user
        filename = file.filename or ""
        if not filename.lower().endswith(".csv"):
            raise HTTPException(status_code=400, detail="Le fichier doit être un CSV.")
        payload = await file.read()
        if len(payload) > MAX_BYTES:
            raise HTTPException(status_code=400, detail="Le fichier dépasse 5 Mo.")
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=400, detail="Le fichier n'est pas lisible en UTF-8.") from exc
        try:
            fieldnames, rows = _parse_csv(text)
        except HTTPException:
            raise
        except csv.Error as exc:
            raise HTTPException(status_code=400, detail="Le CSV n'est pas lisible.") from exc

        has_consent = header_has_consent(fieldnames)
        attested = _consent_attested(consent_confirmed)
        if not has_consent and not attested:
            raise HTTPException(
                status_code=400,
                detail="Confirmez disposer du consentement de ces contacts.",
            )

        database = Database()
        record = database.create_import(tenant_id, filename=filename, created_by=user_id)
        import_id = record["id"]
        if not has_consent:
            database.log_action(
                tenant_id,
                {
                    "name": "import_consent_attestation",
                    "import_id": import_id,
                    "filename": filename,
                    "user_id": user_id,
                },
            )
        try:
            checked = validate_rows(rows)
            contacts = [_to_contact(item, has_consent=has_consent, attested=attested) for item in checked.valid]
            stored = database.upsert_contacts(tenant_id, contacts, import_id) if contacts else {
                "rows_ok": 0,
                "rows_rejected": 0,
                "rejected": [],
            }
            extra = [
                {"ligne": None, "raison": item.get("reason") or "rejet"}
                for item in stored.get("rejected") or []
            ]
            rejected = list(checked.rejected) + extra
            rows_ok = int(stored["rows_ok"])
            updated = database.update_import(
                tenant_id,
                import_id,
                status="done",
                rows_total=len(rows),
                rows_ok=rows_ok,
                rows_rejected=len(rejected),
                error_report=json.dumps(rejected, ensure_ascii=False),
            )
        except Exception:
            database.update_import(tenant_id, import_id, status="failed", error_report="import interrompu")
            raise
        return {
            "import_id": updated["id"],
            "rows_total": updated["rows_total"],
            "rows_ok": updated["rows_ok"],
            "rows_rejected": updated["rows_rejected"],
        }

    @router.get("/imports")
    def list_imports(user: tuple[str, str, str] = Depends(get_current_user)) -> dict:
        _user_id, tenant_id, _role = user
        return {"imports": Database().list_imports(tenant_id)}

    @router.get("/imports/{import_id}/errors")
    def import_errors(
        import_id: str,
        user: tuple[str, str, str] = Depends(get_current_user),
    ) -> dict:
        _user_id, tenant_id, _role = user
        record = Database().get_import(tenant_id, import_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Import introuvable.")
        rejected = _load_rejected(record.get("error_report"))
        return {"import_id": record["id"], "rejected": rejected}

    return router


def _parse_csv(text: str) -> tuple[list[str], list[dict]]:
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    fieldnames = [str(name) for name in (reader.fieldnames or []) if name is not None]
    rows: list[dict] = []
    for row in reader:
        if len(rows) >= MAX_ROWS:
            raise HTTPException(status_code=400, detail="L'import dépasse 50 000 lignes.")
        rows.append({str(key): value for key, value in row.items() if key is not None})
    return fieldnames, rows


def _consent_attested(value: str | None) -> bool:
    token = (value or "").strip().casefold()
    return token in {"1", "true", "oui", "yes", "on", "vrai"}


def _to_contact(row: dict, *, has_consent: bool, attested: bool) -> dict:
    email = str(row.get("email") or "")
    name = str(row.get("nom") or "").strip() or email.split("@")[0]
    if has_consent:
        marketing_consent = 1 if row.get("consentement") else 0
    else:
        marketing_consent = 1 if attested else 0
    contact = {
        "email": email,
        "full_name": name,
        "segment": str(row.get("segment") or "Prospects chauds"),
        "marketing_consent": marketing_consent,
    }
    mapping = (
        ("revenu", "revenu"),
        ("depenses", "depenses"),
        ("dernier_achat", "dernier_achat"),
        ("derniere_achat", "dernier_achat"),
        ("annee_naissance", "annee_naissance"),
        ("a_repondu", "a_repondu"),
        ("date_derniere_reponse", "date_derniere_reponse"),
    )
    for source, dest in mapping:
        if source in row:
            contact[dest] = row[source]
    return contact


def _load_rejected(raw: object) -> list[dict]:
    if not raw:
        return []
    try:
        payload = json.loads(str(raw))
    except json.JSONDecodeError:
        return [{"ligne": None, "raison": str(raw)}]
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    return []
