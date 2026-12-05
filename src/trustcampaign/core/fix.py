"""Corrige un brief signalé par le garde, sans appeler l'infrastructure."""

from __future__ import annotations

import re

from trustcampaign.core.guard import check
from trustcampaign.core.models import Finding

_PII_VARS = {
    "pii.email": "{{Prenom}}",
    "pii.phone": "{{Telephone}}",
    "pii.iban": "{{Rib}}",
    "pii.card": "{{Carte}}",
    "pii.nir": "{{NIR}}",
}
_POLICY_FIX = {
    "policy.guaranteed_return": "accompagnement sans promesse chiffrée",
    "policy.no_risk": "en rappelant qu'un risque existe",
    "policy.medical_claim": "accompagnement",
    "policy.misleading_certainty": "sans garantie de résultat",
    "policy.absolute_superiority": "un accompagnement adapté",
    "compliance.short_link": "l'adresse complète du site",
}
_CONNECTORS = re.compile(
    r"(?:^|(?<=[.!?]\s))(?:and|et|puis|then)\s+(?=[.!?)]|$)",
    re.IGNORECASE,
)


def suggest_fix(text: str, findings: list) -> dict:
    """Retire ou remplace les passages signalés. Ne rappelle pas le garde."""
    source = text or ""
    jobs = _jobs(source, findings or [])
    changes = [f"remplacé : {snippet} → {repl}" for _start, _end, snippet, repl in jobs]
    cleaned = source
    for start, end, _snippet, repl in sorted(jobs, key=lambda item: item[0], reverse=True):
        cleaned = cleaned[:start] + repl + cleaned[end:]
    return {"text": _tidy(cleaned), "changes": changes}


def propose_fix(text: str, findings: list | None = None) -> dict | None:
    """Version corrigée uniquement si le garde ne la bloque plus."""
    source = text or ""
    scanned = check(source)
    if scanned.decision == "allow":
        return None
    proposal = suggest_fix(source, findings if findings is not None else scanned.findings)
    cleaned = (proposal.get("text") or "").strip()
    if not proposal["changes"] or not cleaned:
        return None
    again = check(cleaned)
    if again.decision == "block":
        return None
    return {
        "text": cleaned,
        "changes": proposal["changes"],
        "decision": again.decision,
    }


def _jobs(text: str, findings: list) -> list[tuple[int, int, str, str]]:
    pending: list[tuple[int, int, str]] = []
    for item in findings:
        code = _code_of(item)
        span = _span_of(item)
        repl = _replacement(code)
        if span is None or repl is None:
            continue
        start, end = span
        if start < 0 or end > len(text) or start >= end:
            continue
        pending.append((start, end, repl))
    pending.sort(key=lambda row: row[0])
    collected: list[tuple[int, int, str, str]] = []
    occupied: list[tuple[int, int]] = []
    for start, end, repl in pending:
        if _overlaps((start, end), occupied):
            continue
        snippet = text[start:end]
        if snippet == repl:
            continue
        occupied.append((start, end))
        collected.append((start, end, snippet, repl))
    return collected


def _code_of(item) -> str:
    if isinstance(item, Finding):
        return item.code
    if isinstance(item, dict):
        return str(item.get("code") or "")
    return ""


def _span_of(item) -> tuple[int, int] | None:
    span = item.span if isinstance(item, Finding) else (item.get("span") if isinstance(item, dict) else None)
    if not span or len(span) != 2:
        return None
    return int(span[0]), int(span[1])


def _replacement(code: str) -> str | None:
    if code.startswith("injection."):
        return ""
    if code in _PII_VARS:
        return _PII_VARS[code]
    if code in _POLICY_FIX:
        return _POLICY_FIX[code]
    return None


def _overlaps(span: tuple[int, int], occupied: list[tuple[int, int]]) -> bool:
    start, end = span
    return any(not (end <= left or start >= right) for left, right in occupied)


def _tidy(text: str) -> str:
    cleaned = re.sub(r"[ \t]+", " ", text or "")
    cleaned = re.sub(r" *\n+ *", "\n", cleaned)
    cleaned = _CONNECTORS.sub("", cleaned)
    cleaned = re.sub(r"\s+([.,;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"([.,;:!?])(?:\s*\1)+", r"\1", cleaned)
    cleaned = re.sub(r"(?:^|\s)[.,;:](?=\s|$)", " ", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    return cleaned.strip(" \t\n-–—")
