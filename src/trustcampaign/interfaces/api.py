"""API FastAPI : auth JWT, puis toutes les autres routes filtrées par le tenant du jeton."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import uvicorn

from trustcampaign import __version__
from trustcampaign.core import runtime
from trustcampaign.core.auth import TokenError, decode_token, jwt_secret
from trustcampaign.infra.config import code_root
from trustcampaign.infra.store import Database, export_power_bi
from trustcampaign.infra.wiring import configure
from trustcampaign.core.dashboard import build_todo
from trustcampaign.core.pipeline import preview_campaign
from trustcampaign.interfaces.agentforce import catalog, invoke
from trustcampaign.interfaces.auth_routes import router as auth_router
from trustcampaign.interfaces.import_routes import build_router as build_import_router

_bearer = HTTPBearer(auto_error=False)
CurrentUser = tuple[str, str, str]
_ADMIN_ACTIONS = frozenset({"generate_campaign", "run_targeted_campaign"})


class NoCacheStaticFiles(StaticFiles):
    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-store"
        return response


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> CurrentUser:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Jeton manquant.")
    try:
        claims = decode_token(credentials.credentials)
    except TokenError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    return (str(claims["user_id"]), str(claims["tenant_id"]), str(claims["role"]))


def require_role(*allowed: str):
    """Le rôle vient uniquement du JWT, jamais du corps de requête."""
    accepted = frozenset(allowed)

    def _check(user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
        role = user[2]
        if role not in accepted:
            raise HTTPException(status_code=403, detail="Droits insuffisants.")
        return user

    return _check


def create_app() -> FastAPI:
    jwt_secret()
    configure()
    app = FastAPI(title="TrustCampaign AI", version=__version__)
    app.include_router(auth_router)
    app.include_router(build_import_router(get_current_user, require_role("admin")))

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok", "service": "trustcampaign", "version": __version__}

    @app.get("/")
    def cockpit() -> FileResponse:
        path = code_root() / "web" / "index.html"
        if not path.is_file():
            raise HTTPException(status_code=500, detail="Cockpit introuvable (web/index.html).")
        return FileResponse(
            path,
            media_type="text/html; charset=utf-8",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/v1/agentforce/catalog")
    def agentforce_catalog(_user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict:
        configure()
        return {"actions": catalog()}

    @app.get("/v1/analytics/campaigns")
    def analytics_campaigns(user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict:
        configure()
        _user_id, tenant_id, _role = user
        return invoke("campaign_performance", {}, tenant_id=tenant_id)

    @app.get("/dashboard")
    def dashboard(user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict:
        configure()
        user_id, tenant_id, role = user
        payload = Database().dashboard(tenant_id, user_id=user_id)
        counts = payload.pop("todo_counts", {})
        connector = runtime.require("crm_connector")
        source = str(getattr(connector, "source", "sqlite") or "sqlite")
        payload["crm_source"] = source
        if source == "salesforce":
            try:
                crm_count = len(connector.list_contacts(tenant_id))
            except RuntimeError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from exc
            payload["contacts_count"] = crm_count
            counts["contacts_count"] = crm_count
            campaign_total = sum(int(value or 0) for value in (payload.get("campaigns_by_status") or {}).values())
            payload["is_empty"] = crm_count == 0 and campaign_total == 0
        payload["todo"] = build_todo(role=role, **counts)
        return payload

    @app.post("/demo/load")
    def demo_load(user: Annotated[CurrentUser, Depends(require_role("admin"))]) -> dict:
        _user_id, tenant_id, _role = user
        return Database().load_demo(tenant_id)

    @app.get("/v1/contacts")
    def list_contacts(user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict:
        configure()
        _user_id, tenant_id, _role = user
        connector = runtime.require("crm_connector")
        try:
            contacts = connector.list_contacts(tenant_id)
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return {"contacts": contacts, "source": getattr(connector, "source", "crm")}

    @app.get("/v1/contacts/{contact_id}")
    def get_contact(contact_id: str, user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict:
        configure()
        _user_id, tenant_id, _role = user
        connector = runtime.require("crm_connector")
        try:
            contact = connector.get_contact(tenant_id, contact_id)
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if contact is None:
            raise HTTPException(status_code=404, detail="Contact introuvable.")
        return contact

    @app.get("/v1/campaigns/{campaign_id}")
    def get_campaign(campaign_id: str, user: Annotated[CurrentUser, Depends(get_current_user)]) -> dict:
        _user_id, tenant_id, _role = user
        campaign = Database().get_campaign(tenant_id, campaign_id)
        if campaign is None:
            raise HTTPException(status_code=404, detail="Campagne introuvable.")
        return campaign

    @app.post("/v1/security/scan")
    async def security_scan(
        request: Request,
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> dict:
        configure()
        _user_id, tenant_id, _role = user
        payload = _json_body(await request.json() if await _has_body(request) else {})
        return invoke("scan_content", payload, tenant_id=tenant_id)

    @app.get("/v1/users")
    def list_users(user: Annotated[CurrentUser, Depends(require_role("admin"))]) -> dict:
        _user_id, tenant_id, _role = user
        return {"users": [_public_user(item) for item in Database().list_users(tenant_id)]}

    @app.post("/v1/users")
    async def create_user(
        request: Request,
        user: Annotated[CurrentUser, Depends(require_role("admin"))],
    ) -> dict:
        _user_id, tenant_id, _role = user
        payload = _json_body(await request.json() if await _has_body(request) else {})
        email = str(payload.get("email") or "")
        password = str(payload.get("password") or "")
        new_role = str(payload.get("role") or "member")
        try:
            created = Database().create_user(tenant_id, email, password, role=new_role)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return _public_user(created)

    @app.get("/campaigns/drafts")
    def list_campaign_drafts(
        user: Annotated[CurrentUser, Depends(require_role("admin"))],
        status: str = "ready",
        limit: int = 20,
        offset: int = 0,
    ) -> dict:
        """Lecture seule : brouillons du tenant du JWT (admin)."""
        _user_id, tenant_id, _role = user
        status = str(status or "ready").strip().lower()
        if status not in {"draft", "ready"}:
            raise HTTPException(status_code=400, detail="status doit être draft ou ready.")
        try:
            limit_n = max(1, min(int(limit), 50))
            offset_n = max(0, int(offset))
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail="limit/offset invalides.") from exc
        drafts = Database().list_campaign_drafts(
            tenant_id,
            status=status,
            limit=limit_n,
            offset=offset_n,
        )
        return {"drafts": drafts}

    @app.get("/campaigns/drafts/{draft_id}")
    def get_campaign_draft_route(
        draft_id: str,
        user: Annotated[CurrentUser, Depends(require_role("admin"))],
    ) -> dict:
        """Lecture seule d'un brouillon du tenant courant ; 404 hors tenant."""
        _user_id, tenant_id, _role = user
        draft = Database().get_campaign_draft(tenant_id, draft_id)
        if draft is None:
            raise HTTPException(status_code=404, detail="Brouillon introuvable.")
        return draft

    @app.post("/campaigns/preview")
    async def campaigns_preview(
        request: Request,
        user: Annotated[CurrentUser, Depends(require_role("admin"))],
    ) -> dict:
        configure()
        user_id, tenant_id, _role = user
        payload = _json_body(await request.json() if await _has_body(request) else {})
        brief = str(payload.get("brief") or "")
        segment = str(payload.get("segment") or "")
        channel = str(payload.get("channel") or "email")
        compose_copy = bool(payload.get("compose", False))
        step = int(payload.get("step") or 1)
        draft_id = str(payload.get("draft_id") or "") or None
        status = str(payload.get("status") or "draft")
        token = runtime.current_tenant.set(tenant_id)
        try:
            preview = preview_campaign(brief, segment, channel, compose_copy=compose_copy)
            # Approuver envoie compose=false : ne pas écraser les versions déjà générées.
            if not compose_copy and draft_id:
                existing = Database().get_campaign_draft(tenant_id, draft_id)
                previous = (existing or {}).get("payload") if isinstance(existing, dict) else None
                if isinstance(previous, dict) and previous.get("versions") and not preview.get("versions"):
                    preview["versions"] = previous["versions"]
                    if preview.get("status") is None and previous.get("status") is not None:
                        preview["status"] = previous.get("status")
                    if previous.get("guard") and (
                        not preview.get("guard")
                        or preview.get("guard", {}).get("status") in (None, "info")
                    ):
                        preview["guard"] = previous["guard"]
            stored = Database().upsert_campaign_draft(
                tenant_id,
                draft_id=draft_id,
                created_by=user_id,
                brief=brief,
                segment=segment,
                channel=channel,
                step=step,
                payload=preview,
                status=status if status in {"draft", "ready"} else "draft",
            )
        except ValueError as exc:
            detail = str(exc)
            code = 404 if "introuvable" in detail.casefold() else 400
            raise HTTPException(status_code=code, detail=detail) from exc
        finally:
            runtime.current_tenant.reset(token)
        preview["draft_id"] = stored["id"]
        preview["step"] = stored["step"]
        preview["draft_status"] = stored["status"]
        return preview

    @app.post("/v1/campaigns/generate")
    async def campaigns_generate(
        request: Request,
        user: Annotated[CurrentUser, Depends(require_role("admin"))],
    ) -> dict:
        configure()
        _user_id, tenant_id, _role = user
        payload = _json_body(await request.json() if await _has_body(request) else {})
        try:
            return invoke("generate_campaign", payload, tenant_id=tenant_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/v1/crm/push-approved")
    async def push_approved_to_crm(
        request: Request,
        user: Annotated[CurrentUser, Depends(require_role("admin"))],
    ) -> dict:
        """Après validation humaine : crée des Tasks Salesforce (pas d'e-mail auto)."""
        configure()
        _user_id, tenant_id, _role = user
        payload = _json_body(await request.json() if await _has_body(request) else {})
        draft_id = str(payload.get("draft_id") or "").strip()
        subject = str(payload.get("subject") or "").strip()
        body = str(payload.get("body") or "").strip()
        raw_ids = payload.get("contact_ids")
        contact_ids = None
        if isinstance(raw_ids, list):
            contact_ids = [str(item).strip() for item in raw_ids if str(item).strip()]
        if draft_id:
            draft = Database().get_campaign_draft(tenant_id, draft_id)
            if draft is None:
                raise HTTPException(status_code=404, detail="Brouillon introuvable.")
            if str(draft.get("status") or "") != "ready":
                raise HTTPException(
                    status_code=400,
                    detail="Approuvez d'abord le brouillon avant de pousser vers Salesforce.",
                )
            draft_payload = draft.get("payload") if isinstance(draft.get("payload"), dict) else {}
            versions = draft_payload.get("versions") if isinstance(draft_payload.get("versions"), list) else []
            version = versions[0] if versions and isinstance(versions[0], dict) else {}
            if not subject:
                subject = str(version.get("subject") or draft.get("brief") or "").strip()
            if not body:
                body = str(version.get("body") or "").strip()
        if not subject or not body:
            raise HTTPException(status_code=400, detail="Objet et corps du message requis.")
        connector = runtime.require("crm_connector")
        try:
            result = connector.push_approved_message(
                tenant_id,
                subject=subject,
                body=body,
                contact_ids=contact_ids,
            )
        except RuntimeError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        if draft_id:
            draft = Database().get_campaign_draft(tenant_id, draft_id) or {}
            draft_payload = draft.get("payload") if isinstance(draft.get("payload"), dict) else {}
            draft_payload = dict(draft_payload)
            draft_payload["salesforce_push"] = result
            Database().upsert_campaign_draft(
                tenant_id,
                draft_id=draft_id,
                created_by=str(draft.get("created_by") or _user_id),
                brief=str(draft.get("brief") or ""),
                segment=str(draft.get("segment") or ""),
                channel=str(draft.get("channel") or "email"),
                step=int(draft.get("step") or 3),
                payload=draft_payload,
                status="ready",
            )
        return result

    @app.post("/v1/analytics/export")
    async def analytics_export(
        request: Request,
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> dict:
        _user_id, tenant_id, _role = user
        if await _has_body(request):
            _json_body(await request.json())
        return {"files": [str(path) for path in export_power_bi(tenant_id)]}

    @app.post("/v1/agentforce/invoke")
    async def agentforce_invoke(
        request: Request,
        user: Annotated[CurrentUser, Depends(get_current_user)],
    ) -> Any:
        configure()
        _user_id, tenant_id, role = user
        payload = _json_body(await request.json() if await _has_body(request) else {})
        payload.pop("role", None)
        action = payload.get("action")
        if not isinstance(action, str) or not action.strip():
            raise HTTPException(status_code=400, detail="Le champ action est obligatoire.")
        raw_input = payload.get("input") or {}
        if not isinstance(raw_input, dict):
            raise HTTPException(status_code=400, detail="Le champ input doit être un objet.")
        raw_input = {key: value for key, value in raw_input.items() if key != "role"}
        if action in _ADMIN_ACTIONS and role != "admin":
            raise HTTPException(status_code=403, detail="Droits insuffisants.")
        try:
            return invoke(action, raw_input, tenant_id=tenant_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except KeyError:
            raise HTTPException(status_code=404, detail="Action inconnue.") from None

    web = code_root() / "web"
    app.mount("/css", NoCacheStaticFiles(directory=str(web / "css")), name="css")
    app.mount("/js", NoCacheStaticFiles(directory=str(web / "js")), name="js")
    return app


def serve(host: str = "127.0.0.1", port: int = 8080) -> None:
    try:
        app = create_app()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"TrustCampaign AI écoute sur http://{host}:{port}")
    print(f"Cockpit : http://{host}:{port}/")
    uvicorn.run(app, host=host, port=port, log_level="info")


def _json_body(payload: object) -> dict:
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Le JSON doit être un objet.")
    return {key: value for key, value in payload.items() if key != "tenant_id"}


async def _has_body(request: Request) -> bool:
    length = request.headers.get("content-length")
    return bool(length and length != "0")


def _public_user(user: dict) -> dict:
    return {
        "id": user["id"],
        "tenant_id": user["tenant_id"],
        "email": user["email"],
        "role": user["role"],
        "created_at": user["created_at"],
    }
