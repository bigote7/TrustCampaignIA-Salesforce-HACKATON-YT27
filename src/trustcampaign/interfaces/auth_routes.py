"""Routes FastAPI d'inscription et de connexion."""

from __future__ import annotations

import re
import secrets

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from trustcampaign.core.auth import (
    TOKEN_TTL_SECONDS,
    create_token,
    verify_password,
)
from trustcampaign.infra.store import Database
from trustcampaign.infra.wiring import configure

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterBody(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=1)
    tenant_name: str | None = None


class LoginBody(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=1)


@router.post("/register")
def register(body: RegisterBody) -> dict:
    configure()
    name = (body.tenant_name or body.email.split("@")[0]).strip() or "Organisation"
    tenant_id = _new_tenant_id(name)
    database = Database()
    database.ensure_tenant(tenant_id, name)
    try:
        user = database.create_user(tenant_id, body.email, body.password, role="admin")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "tenant_id": user["tenant_id"],
        "user_id": user["id"],
        "email": user["email"],
        "role": user["role"],
    }


@router.post("/login")
def login(body: LoginBody) -> dict:
    configure()
    database = Database()
    user = database.get_user_by_email(body.email)
    if user is None or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Identifiants invalides.")
    tenant = database.get_tenant(user["tenant_id"])
    token = create_token(user["id"], user["tenant_id"], user["role"])
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_in": TOKEN_TTL_SECONDS,
        "tenant_id": user["tenant_id"],
        "tenant_name": (tenant or {}).get("name") or user["tenant_id"],
        "email": user["email"],
        "role": user["role"],
    }


def create_app():
    from trustcampaign.interfaces.api import create_app as build_app

    return build_app()


def _new_tenant_id(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")[:24]
    suffix = secrets.token_hex(3)
    if slug:
        return f"{slug}-{suffix}"
    return f"t-{suffix}"
