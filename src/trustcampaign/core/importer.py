"""Validation d'import contacts, sans fichier ni base.

API : validate_rows(rows) -> ImportResult(valid, rejected).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from trustcampaign.core.guard import check

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_FORMULA_PREFIX = frozenset("=+-@")
_MAX_TEXT = 200
_ACCENTS = str.maketrans("àâäéèêëïîôöùûüç", "aaaeeeeiioouuuc")

_ALIASES = {
    "email": "email",
    "e-mail": "email",
    "mail": "email",
    "nom": "nom",
    "name": "nom",
    "full_name": "nom",
    "fullname": "nom",
    "age": "age",
    "annee_de_naissance": "annee_naissance",
    "annee_naissance": "annee_naissance",
    "year_birth": "annee_naissance",
    "year_of_birth": "annee_naissance",
    "revenu": "revenu",
    "income": "revenu",
    "depenses": "depenses",
    "spend": "depenses",
    "dernier_achat": "dernier_achat",
    "derniere_achat": "dernier_achat",
    "last_purchase": "dernier_achat",
    "recency": "dernier_achat",
    "segment": "segment",
    "a_repondu": "a_repondu",
    "repondu": "a_repondu",
    "response": "a_repondu",
    "responded": "a_repondu",
    "date_derniere_reponse": "date_derniere_reponse",
    "last_response": "date_derniere_reponse",
    "last_response_date": "date_derniere_reponse",
    "consentement": "consentement",
    "consent": "consentement",
    "marketing_consent": "consentement",
}

_NUMERIC = {
    "age": "âge",
    "annee_naissance": "année de naissance",
    "revenu": "revenu",
    "depenses": "dépenses",
    "dernier_achat": "dernier_achat",
}
_BOOLEAN = {"a_repondu": "a_répondu", "consentement": "consentement"}
_TRUE = frozenset({"1", "oui", "true", "yes", "vrai"})
_FALSE = frozenset({"0", "non", "false", "no", "faux"})
_TEXT = ("nom", "segment", "email", "date_derniere_reponse")


@dataclass
class ImportResult:
    valid: list[dict] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)


def header_has_consent(fieldnames: list[str] | None) -> bool:
    """Vrai si une colonne d'en-tête correspond à consentement."""
    return any(_ALIASES.get(_normalize_key(name)) == "consentement" for name in (fieldnames or []))


def validate_rows(rows: list[dict]) -> ImportResult:
    """Filtre les lignes : email obligatoire, le reste optionnel et reconnu."""
    result = ImportResult()
    seen: set[str] = set()
    for index, row in enumerate(rows or [], start=1):
        parsed, reason = _validate_row(row if isinstance(row, dict) else {}, seen)
        if parsed is None:
            result.rejected.append({"ligne": index, "raison": reason})
            continue
        seen.add(parsed["email"])
        result.valid.append(parsed)
    return result


def _validate_row(row: dict, seen: set[str]) -> tuple[dict | None, str]:
    mapped = _map_row(row)
    raw_email = mapped.get("email")
    if raw_email is None or str(raw_email).strip() == "":
        return None, "email manquant"

    cleaned: dict[str, object] = {}
    for field in _TEXT:
        if field not in mapped or mapped[field] is None:
            continue
        text = _prepare_text(mapped[field])
        if not text:
            continue
        if _has_prompt_injection(text):
            return None, "injection de prompt"
        cleaned[field] = text

    email = str(cleaned.get("email") or "").casefold()
    if not _EMAIL.fullmatch(email):
        return None, "email invalide"
    cleaned["email"] = email
    if email in seen:
        return None, "email en double"

    for field, label in _NUMERIC.items():
        if field not in mapped or mapped[field] is None or str(mapped[field]).strip() == "":
            continue
        number = _parse_number(mapped[field])
        if number is None:
            return None, f"{label} invalide"
        cleaned[field] = number

    for field, label in _BOOLEAN.items():
        if field not in mapped or mapped[field] is None or str(mapped[field]).strip() == "":
            continue
        flag = _parse_bool(mapped[field])
        if flag is None:
            return None, f"{label} invalide"
        cleaned[field] = flag
    return cleaned, ""


def _map_row(row: dict) -> dict[str, object]:
    mapped: dict[str, object] = {}
    for key, value in row.items():
        field = _ALIASES.get(_normalize_key(key))
        if field is None:
            continue
        mapped[field] = value
    return mapped


def _normalize_key(key: object) -> str:
    text = str(key or "").strip().casefold().translate(_ACCENTS)
    return "_".join(text.replace("-", " ").split())


def _prepare_text(value: object) -> str:
    text = str(value).strip()
    if text and text[0] in _FORMULA_PREFIX:
        text = "'" + text
    return text[:_MAX_TEXT]


def _has_prompt_injection(text: str) -> bool:
    return any(item.code.startswith("injection.") for item in check(text).findings)


def _parse_number(value: object) -> int | float | None:
    text = _prepare_text(value)
    if text.startswith("'"):
        return None
    compact = text.replace(" ", "").replace(",", ".")
    try:
        number = float(compact)
    except ValueError:
        return None
    if number.is_integer():
        return int(number)
    return number


def _parse_bool(value: object) -> int | None:
    text = _prepare_text(value)
    if text.startswith("'"):
        return None
    token = text.casefold().translate(_ACCENTS)
    if token in _TRUE:
        return 1
    if token in _FALSE:
        return 0
    return None
