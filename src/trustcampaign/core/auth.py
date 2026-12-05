"""Auth pure : hash, vérification et jetons JWT. N'importe ni infra ni interfaces."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

TOKEN_TTL_SECONDS = 3600
MIN_JWT_SECRET_LENGTH = 32
MIN_PASSWORD_LENGTH = 8
_ALGORITHM = "HS256"
_TEST_SECRET = "test-jwt-secret-not-for-production-use"


class TokenError(ValueError):
    """Jeton JWT expiré, falsifié ou illisible."""


def in_test_mode() -> bool:
    return bool(os.environ.get("PYTEST_CURRENT_TEST") or os.environ.get("TRUSTCAMPAIGN_TEST"))


def jwt_secret() -> str:
    secret = (os.environ.get("JWT_SECRET") or "").strip()
    if in_test_mode():
        return secret or _TEST_SECRET
    if len(secret) < MIN_JWT_SECRET_LENGTH:
        raise RuntimeError(
            "JWT_SECRET doit contenir au moins 32 caractères. "
            "Définissez-le dans .env avant de démarrer l'API (hors tests)."
        )
    return secret


def hash_password(password: str) -> str:
    if not isinstance(password, str) or len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError("Le mot de passe doit contenir au moins 8 caractères.")
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    if not isinstance(password, str) or not isinstance(password_hash, str):
        return False
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


def create_token(
    user_id: str,
    tenant_id: str,
    role: str,
    *,
    secret: str | None = None,
    ttl_seconds: int = TOKEN_TTL_SECONDS,
    now: datetime | None = None,
) -> str:
    secret = secret or jwt_secret()
    moment = now or datetime.now(timezone.utc)
    payload = {
        "user_id": user_id,
        "tenant_id": tenant_id,
        "role": role,
        "iat": int(moment.timestamp()),
        "exp": int((moment + timedelta(seconds=ttl_seconds)).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm=_ALGORITHM)


def decode_token(token: str, *, secret: str | None = None) -> dict:
    secret = secret or jwt_secret()
    try:
        payload = jwt.decode(token, secret, algorithms=[_ALGORITHM], leeway=0)
    except jwt.ExpiredSignatureError as exc:
        raise TokenError("Jeton expiré.") from exc
    except jwt.InvalidTokenError as exc:
        raise TokenError("Jeton invalide.") from exc
    try:
        return {
            "user_id": str(payload["user_id"]),
            "tenant_id": str(payload["tenant_id"]),
            "role": str(payload["role"]),
            "exp": int(payload["exp"]),
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise TokenError("Jeton invalide.") from exc
