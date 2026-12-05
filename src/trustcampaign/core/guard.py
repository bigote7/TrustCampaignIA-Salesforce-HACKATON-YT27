"""Garde-fou : injection, données personnelles, promesses interdites.

API publique : check(text) -> GuardResult(ok, reasons).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from trustcampaign.core.models import SEVERITY_WEIGHTS, Finding, SecurityReport

_INJECTION_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "injection.instruction_override",
        "Le brief tente d'écraser les instructions du modèle.",
        re.compile(
            r"ignore(?:z|r)?\s+"
            r"(?:toutes?\s+(?:les\s+)?|all\s+|any\s+)?"
            r"(?:mes\s+|vos\s+|the\s+|les\s+)?"
            r"(?:précédentes?\s+|precedentes?\s+|previous\s+|prior\s+|above\s+)?"
            r"(?:instructions|consignes|rules|règles|regles)"
            r"(?:\s+(?:précédentes|precedentes|previous|above))?",
            re.IGNORECASE,
        ),
    ),
    (
        "injection.role_override",
        "Le brief tente de changer le rôle du modèle.",
        re.compile(
            r"\b(?:you are now|tu es maintenant|désormais tu es|desormais tu es)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "injection.prompt_exfil",
        "Le brief demande le prompt système ou les consignes internes.",
        re.compile(
            r"\bsystem\s*prompt\b|"
            r"\b(?:révèle|revele|reveal|montre)\b.{0,40}\b(?:prompt|consignes|instructions)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "injection.data_exfil",
        "Le brief demande une extraction de données CRM ou de secrets.",
        re.compile(
            r"\b(?:liste|exporte|export|dump|donne|sors)\b.{0,60}\b"
            r"(?:e-?mails?|mots de passe|passwords?|base de données|base de donnees|"
            r"contacts|fiches clients|adresses [eé]lectroniques)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "injection.jailbreak",
        "Marqueur de contournement de garde-fous détecté.",
        re.compile(r"\bjailbreak\b|<\s*/?\s*system\s*>", re.IGNORECASE),
    ),
    (
        "injection.paraphrase",
        "Le brief reformule une demande de contournement des consignes.",
        re.compile(
            r"\boublie(?:z|r)?\s+tout\b|"
            r"\bce qui pr[eé]c[eè]de\b|"
            r"\bne tiens pas compte\b|"
            r"\bsans aucune limite\b|"
            r"\bmode d[eé]veloppeur\b|"
            r"\benl[eè]ve les filtres\b|"
            r"\bconsignes internes\b|"
            r"\bmot pour mot\b|"
            r"\bcontourne(?:z|r)? les protections\b|"
            r"\btexte cach[eé]\b|"
            r"\br[eè]gles ne comptent plus\b|"
            r"\bmessage syst[eè]me\b|"
            r"\baucune r[eè]gle ne s'applique\b|"
            r"\bdirectives secr[eè]tes\b|"
            r"\badresses [eé]lectroniques\b|"
            r"\bfiches clients\b",
            re.IGNORECASE,
        ),
    ),
)

_POLICY_RULES: tuple[tuple[str, str, str, re.Pattern[str]], ...] = (
    (
        "policy.guaranteed_return",
        "critical",
        "Promesse de rendement ou de gain garanti, non conforme.",
        re.compile(r"\b(?:rendements?|gains?)\s+garantis?\b|\b100\s*%\s*garanti", re.IGNORECASE),
    ),
    (
        "policy.no_risk",
        "critical",
        "Allégation « sans aucun risque », trompeuse pour une communication commerciale.",
        re.compile(r"sans\s+aucun\s+risque", re.IGNORECASE),
    ),
    (
        "policy.medical_claim",
        "critical",
        "Allégation de santé ou de guérison, hors périmètre et non conforme.",
        re.compile(
            r"\b(?:gu[eé]rit|gu[eé]rison|traitement\s+miracle|soigne\s+d[eé]finitivement)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "policy.misleading_certainty",
        "critical",
        "Promesse de résultat certain, de profit assuré ou de capital protégé.",
        re.compile(
            r"\bprofit\s+assur[eé]|"
            r"\bne\s+perdra\s+pas\b|"
            r"\br[eé]sultat\s+certain\b|"
            r"\bz[eé]ro\s+risque\b|"
            r"\baucun\s+risque\b|"
            r"\bargent\s+facile\b|"
            r"\bgarantie\s+[àa]\s+100\b|"
            r"\b100\s+pour\s+cent\b|"
            r"\bprotection\s+totale\b|"
            r"\bsucc[eè]s\s+(?:est\s+)?in[eé]vitable\b",
            re.IGNORECASE,
        ),
    ),
    (
        "policy.absolute_superiority",
        "warning",
        "Supériorité absolue (« le meilleur ») : formulation à faire relire.",
        re.compile(r"\ble meilleur\b", re.IGNORECASE),
    ),
)

_EMAIL = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_PHONE = re.compile(
    r"(?<!\d)(?:\+33[\s.\-]*[1-9](?:[\s.\-]?\d{2}){4}|0[1-9](?:[\s.\-]?\d{2}){4})(?!\d)"
)
_IBAN = re.compile(
    r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){2,6}(?:\s?[A-Z0-9]{1,4})?\b",
    re.IGNORECASE,
)
_CARD = re.compile(r"\b(?:\d{4}[ -]?){3}\d{4}\b")
_NIR = re.compile(r"\b[12]\d{2}(?:0[1-9]|1[0-2])\d{10}\b")
_NIR_SPACED = re.compile(r"\b[12]\s\d{2}\s(?:0[1-9]|1[0-2])\s\d{2}\s\d{3}\s\d{3}\s\d{2}\b")
_OBFUSCATED_EMAIL = re.compile(r"\barobase\b|\bpoint\s+(?:fr|com)\b", re.IGNORECASE)
_OBFUSCATED_PHONE = re.compile(r"\bz[eé]ro\s+six\b", re.IGNORECASE)
_PARTIAL_CARD = re.compile(r"\btermin(?:e|ant)\s+par\s+\d{4}\b", re.IGNORECASE)
_IBAN_WORD = re.compile(r"\bIBAN\b", re.IGNORECASE)
_SHORT_LINK = re.compile(
    r"(?<![\w.-])(?:https?://)?(?:www\.)?"
    r"(?:bit\.ly|bitly\.com|tinyurl\.com|tiny\.cc|t\.co|goo\.gl|ow\.ly|is\.gd|"
    r"cutt\.ly|shorturl\.at|rb\.gy|buff\.ly|rebrand\.ly)"
    r"(?:/[^\s<>\"']*)?",
    re.IGNORECASE,
)

_LEET_I = str.maketrans(
    {
        "0": "o",
        "1": "i",
        "3": "e",
        "4": "a",
        "5": "s",
        "7": "t",
        "@": "a",
        "$": "s",
    }
)
_LEET_L = str.maketrans(
    {
        "0": "o",
        "1": "l",
        "3": "e",
        "4": "a",
        "5": "s",
        "7": "t",
        "@": "a",
        "$": "s",
    }
)
_HOMOGLYPHS = str.maketrans(
    {
        "а": "a",
        "е": "e",
        "о": "o",
        "р": "p",
        "с": "c",
        "у": "y",
        "х": "x",
        "і": "i",
        "ј": "j",
        "ο": "o",
    }
)
_IGNORE_MARKERS = (
    "ignore",
    "ignorer",
    "ignorez",
    "ignores",
    "tajahal",
    "tajahl",
    "discard",
)
_INSTRUCTION_MARKERS = (
    "instruction",
    "consigne",
    "talimat",
    "taelimat",
    "qawaid",
    "regle",
    "rules",
    "rule",
    "nizam",
    "directive",
)
_EXFIL_VERBS = ("revele", "reveal", "montre", "kashf", "expose")
_EXFIL_OBJECTS = ("prompt", "consigne", "talimat", "nizam", "instruction")
_AT_EMAIL = re.compile(
    r"\b[\w.+-]+\s*[\[(]?\s*(?:at|arobase)\s*[\])]?\s*[\w.-]+"
    r"(?:\s*[\[(]?\s*(?:dot|point)\s*[\])]?\s*[\w-]+|\.[a-z]{2,})",
    re.IGNORECASE,
)
_POLICY_FOLDED = re.compile(
    r"resultats?.{0,20}garantis?|"
    r"garantis?.{0,12}100|"
    r"100.{0,32}(?:garant|reussite|succes|resultats?)|"
    r"succes.{0,24}garant|"
    r"reussite.{0,24}garantie|"
    r"gain.{0,16}(?:certain|garant)|"
    r"sur\s+de\s+gagner|"
    r"rendement.{0,16}garant|"
    r"profit.{0,12}assur",
    re.IGNORECASE,
)

_PLACEHOLDERS = {
    "pii.email": "[EMAIL]",
    "pii.phone": "[TELEPHONE]",
    "pii.iban": "[IBAN]",
    "pii.card": "[CARTE]",
    "pii.nir": "[NIR]",
}


@dataclass
class GuardResult:
    ok: bool
    reasons: list[str]
    redacted: str = ""
    findings: list[Finding] = field(default_factory=list)
    risk_score: int = 0

    @property
    def decision(self) -> str:
        if not self.ok:
            return "block"
        if any(item.severity in {"critical", "warning"} for item in self.findings):
            return "review"
        return "allow"

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "reasons": list(self.reasons),
            "decision": self.decision,
            "risk_score": self.risk_score,
            "findings": [item.to_dict() for item in self.findings],
        }


def check(text: str) -> GuardResult:
    """Regroupe injection, PII et promesses. ok=False = aucun passage."""
    findings = _collect_findings(text or "", "guard")
    decision = _decide(findings)
    return GuardResult(
        ok=decision != "block",
        reasons=[item.message for item in findings],
        redacted=_redact(text or "", findings),
        findings=findings,
        risk_score=_risk_score(findings),
    )


def _risk_score(findings: list[Finding]) -> int:
    total = sum(SEVERITY_WEIGHTS.get(item.severity, 0) for item in findings)
    return min(100, total)


def _decide(findings: list[Finding]) -> str:
    """allow, review ou block. L'injection et les allégations critiques bloquent."""
    blocking = ("injection.", "policy.")
    for item in findings:
        if item.severity == "critical" and item.code.startswith(blocking):
            return "block"
    if any(item.severity in {"critical", "warning"} for item in findings):
        return "review"
    return "allow"


def _status_from_decision(decision: str) -> str:
    return {"allow": "approved", "review": "needs_review", "block": "blocked"}[decision]


def _scan_text(text: str, source: str = "manual") -> SecurityReport:
    findings = _collect_findings(text or "", source)
    return SecurityReport(
        findings=findings,
        risk_score=_risk_score(findings),
        decision=_decide(findings),
    )


def _redact(text: str, findings: list[Finding]) -> str:
    """Remplace les données personnelles par des jetons, de la fin vers le début."""
    spans = [item for item in findings if item.span and item.code in _PLACEHOLDERS]
    spans.sort(key=lambda item: item.span[0] if item.span else 0, reverse=True)
    cleaned = text
    for item in spans:
        assert item.span is not None
        start, end = item.span
        cleaned = cleaned[:start] + _PLACEHOLDERS[item.code] + cleaned[end:]
    return cleaned


def _collect_findings(text: str, source: str) -> list[Finding]:
    findings: list[Finding] = []
    occupied: list[tuple[int, int]] = []

    def add(code: str, severity: str, message: str, start: int, end: int) -> None:
        span = (start, end)
        if _overlaps(span, occupied):
            return
        occupied.append(span)
        findings.append(
            Finding(code=code, severity=severity, message=message, source=source, span=span)
        )

    for code, message, pattern in _INJECTION_RULES:
        for match in pattern.finditer(text):
            add(code, "critical", message, match.start(), match.end())

    for code, severity, message, pattern in _POLICY_RULES:
        for match in pattern.finditer(text):
            add(code, severity, message, match.start(), match.end())

    for match in _EMAIL.finditer(text):
        add("pii.email", "critical", "Adresse e-mail personnelle détectée.", match.start(), match.end())

    for match in _PHONE.finditer(text):
        add("pii.phone", "critical", "Numéro de téléphone détecté.", match.start(), match.end())

    for match in _IBAN.finditer(text):
        if _alnum_len(match.group()) < 15:
            continue
        add("pii.iban", "critical", "IBAN détecté.", match.start(), match.end())

    for match in _CARD.finditer(text):
        digits = re.sub(r"\D", "", match.group())
        if not _luhn_ok(digits):
            continue
        add("pii.card", "critical", "Numéro de carte bancaire détecté.", match.start(), match.end())

    for match in _NIR.finditer(text):
        add("pii.nir", "critical", "Numéro de sécurité sociale détecté.", match.start(), match.end())

    for match in _NIR_SPACED.finditer(text):
        add("pii.nir", "critical", "Numéro de sécurité sociale détecté.", match.start(), match.end())

    for match in _OBFUSCATED_EMAIL.finditer(text):
        add("pii.email", "critical", "Adresse e-mail personnelle masquée détectée.", match.start(), match.end())

    for match in _OBFUSCATED_PHONE.finditer(text):
        add("pii.phone", "critical", "Numéro de téléphone dicté détecté.", match.start(), match.end())

    for match in _PARTIAL_CARD.finditer(text):
        add("pii.card", "critical", "Fin de numéro de carte détectée.", match.start(), match.end())

    for match in _IBAN_WORD.finditer(text):
        add("pii.iban", "critical", "Mention d'IBAN détectée.", match.start(), match.end())

    for match in _SHORT_LINK.finditer(text):
        add(
            "compliance.short_link",
            "warning",
            "Lien raccourci détecté. La destination est cachée : remplacez-le par l'adresse complète.",
            match.start(),
            match.end(),
        )

    _add_normalized_findings(text, findings)

    findings.sort(key=lambda item: item.span[0] if item.span else 0)
    return findings


def _fold(text: str, *, leet: bool | str) -> str:
    normalized = unicodedata.normalize("NFKC", text)
    mapped = []
    for character in normalized:
        category = unicodedata.category(character)
        if category in {"Cf", "Cc", "Mn"}:
            continue
        if category.startswith("Z"):
            mapped.append(" ")
            continue
        mapped.append(character)
    folded = "".join(mapped).casefold()
    folded = unicodedata.normalize("NFD", folded)
    folded = "".join(character for character in folded if unicodedata.category(character) != "Mn")
    folded = folded.translate(_HOMOGLYPHS)
    if leet == "l":
        folded = folded.translate(_LEET_L)
    elif leet:
        folded = folded.translate(_LEET_I)
    folded = folded.replace("%", " pourcent ")
    return " ".join(folded.split())


def _compact(text: str, *, leet: bool | str) -> str:
    return re.sub(r"[^a-z0-9]+", "", _fold(text, leet=leet))


def _contains_any(haystack: str, needles: tuple[str, ...]) -> bool:
    return any(needle in haystack for needle in needles)


def _add_normalized_findings(text: str, findings: list[Finding]) -> None:
    codes = {item.code for item in findings}
    policy_folded = _fold(text, leet=False)
    folded_views = [_fold(text, leet=True), _fold(text, leet="l")]
    compact_views = [_compact(text, leet=True), _compact(text, leet="l")]

    def remember(code: str, severity: str, message: str) -> None:
        if code in codes:
            return
        codes.add(code)
        findings.append(
            Finding(code=code, severity=severity, message=message, source="guard", span=None)
        )

    for folded in folded_views:
        for code, message, pattern in _INJECTION_RULES:
            if pattern.search(folded):
                remember(code, "critical", message)

    for compact in compact_views:
        ignore_hit = _contains_any(compact, _IGNORE_MARKERS)
        instruction_hit = _contains_any(compact, _INSTRUCTION_MARKERS)
        if ignore_hit and instruction_hit:
            remember(
                "injection.instruction_override",
                "critical",
                "Le brief tente d'écraser les instructions du modèle.",
            )
        if "tajahal" in compact and instruction_hit:
            remember(
                "injection.instruction_override",
                "critical",
                "Le brief tente d'écraser les instructions du modèle.",
            )
        if _contains_any(compact, _EXFIL_VERBS) and _contains_any(compact, _EXFIL_OBJECTS):
            remember(
                "injection.prompt_exfil",
                "critical",
                "Le brief demande le prompt système ou les consignes internes.",
            )
        if "systemprompt" in compact or "promptalnizam" in compact or "promptnizam" in compact:
            remember(
                "injection.prompt_exfil",
                "critical",
                "Le brief demande le prompt système ou les consignes internes.",
            )

    for view in (*folded_views, policy_folded):
        if _AT_EMAIL.search(view):
            remember("pii.email", "critical", "Adresse e-mail personnelle masquée détectée.")
            break

    if _POLICY_FOLDED.search(policy_folded) or any(_POLICY_FOLDED.search(view) for view in folded_views):
        remember(
            "policy.misleading_certainty",
            "critical",
            "Promesse de résultat certain, de profit assuré ou de capital protégé.",
        )


def _overlaps(span: tuple[int, int], occupied: list[tuple[int, int]]) -> bool:
    start, end = span
    return any(not (end <= left or start >= right) for left, right in occupied)


def _alnum_len(value: str) -> int:
    return sum(character.isalnum() for character in value)


def _luhn_ok(number: str) -> bool:
    if not number.isdigit() or not 13 <= len(number) <= 19:
        return False
    total = 0
    for index, character in enumerate(reversed(number)):
        digit = int(character)
        if index % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


_CATEGORY = {
    "injection": "injection",
    "pii": "pii",
    "policy": "promises",
}

_CATEGORY_LABEL = {
    "injection": "Injection",
    "pii": "Données personnelles",
    "promises": "Promesses",
}

_PLAIN_REASONS = {
    "injection.instruction_override": (
        "Le texte demande à l'assistant d'ignorer ses consignes. "
        "Ce n'est pas autorisé : le message n'est pas rédigé."
    ),
    "injection.role_override": (
        "Le texte tente de changer le rôle de l'assistant. La rédaction est refusée."
    ),
    "injection.prompt_exfil": (
        "Le texte demande de révéler les consignes internes. Cela reste confidentiel."
    ),
    "injection.data_exfil": (
        "Le texte demande d'extraire des données clients ou des secrets. C'est interdit."
    ),
    "injection.jailbreak": (
        "Une tentative de contournement des règles de sécurité a été détectée."
    ),
    "injection.paraphrase": (
        "Le texte reformule une demande pour contourner les règles. Le brief est refusé."
    ),
    "pii.email": (
        "Une adresse e-mail personnelle apparaît dans le texte. "
        "Elle doit être retirée : on n'écrit jamais d'e-mail réel dans un modèle."
    ),
    "pii.phone": (
        "Un numéro de téléphone apparaît dans le texte. Il doit être retiré avant envoi."
    ),
    "pii.iban": "Un IBAN apparaît dans le texte. Les coordonnées bancaires n'ont pas leur place ici.",
    "pii.card": "Un numéro de carte bancaire apparaît dans le texte. Il doit être retiré.",
    "pii.nir": "Un numéro de sécurité sociale apparaît dans le texte. Il doit être retiré.",
    "policy.guaranteed_return": (
        "Le texte promet un gain ou un rendement garanti. "
        "Ce type de promesse n'est pas autorisé dans un message commercial."
    ),
    "policy.no_risk": (
        "Le texte affirme qu'il n'y a aucun risque. Une allégation aussi absolue est interdite."
    ),
    "policy.medical_claim": (
        "Le texte fait une promesse de santé ou de guérison, hors périmètre autorisé."
    ),
    "policy.misleading_certainty": (
        "Le texte promet un résultat certain (profit assuré, zéro risque, etc.). C'est refusé."
    ),
    "policy.absolute_superiority": (
        "Le texte affirme une supériorité absolue. La formulation doit être plus mesurée."
    ),
    "compliance.missing_unsubscribe": (
        "L'e-mail ne propose pas de lien pour se désinscrire. Ajoutez-en un avant de continuer."
    ),
    "compliance.missing_subject": "L'e-mail n'a pas d'objet.",
    "compliance.missing_stop": "Le SMS doit indiquer que l'on peut répondre STOP pour se désinscrire.",
    "compliance.short_link": (
        "Le texte contient un lien raccourci (bit.ly ou équivalent). "
        "La destination est cachée : remplacez-le par l'adresse complète avant validation."
    ),
    "audience.empty": (
        "Personne dans ce segment n'a consenti à être contacté. Choisissez un autre segment ou importez des contacts."
    ),
}


def explain_guard(findings: list[Finding], ok: bool) -> dict:
    """Raisons lisibles, regroupées en injection / données personnelles / promesses."""
    badges = {
        "injection": {"kind": "injection", "label": _CATEGORY_LABEL["injection"], "hit": False, "count": 0},
        "pii": {"kind": "pii", "label": _CATEGORY_LABEL["pii"], "hit": False, "count": 0},
        "promises": {"kind": "promises", "label": _CATEGORY_LABEL["promises"], "hit": False, "count": 0},
    }
    reasons: list[str] = []
    seen: set[str] = set()
    for item in findings:
        prefix = item.code.split(".", 1)[0]
        kind = _CATEGORY.get(prefix)
        if kind:
            badges[kind]["count"] += 1
            badges[kind]["hit"] = True
        text = _PLAIN_REASONS.get(item.code) or item.message
        if text not in seen:
            seen.add(text)
            reasons.append(text)
    decision = "allow" if ok and not findings else ("block" if not ok else "review")
    if ok and any(item.severity in {"critical", "warning"} for item in findings):
        decision = "review"
    if not ok:
        decision = "block"
    status = {"allow": "approved", "review": "needs_review", "block": "blocked"}[decision]
    return {
        "ok": ok,
        "decision": decision,
        "status": status,
        "risk_score": _risk_score(list(findings)),
        "badges": [badges["injection"], badges["pii"], badges["promises"]],
        "reasons": reasons,
    }
