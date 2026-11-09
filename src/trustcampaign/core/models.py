"""Objets métier partagés par le pipeline, l'API et le stockage."""

from __future__ import annotations

from dataclasses import dataclass, field


SEVERITY_WEIGHTS = {"info": 5, "warning": 15, "critical": 40}
CHANNELS = ("email", "sms", "social")
STATUSES = ("approved", "needs_review", "blocked")


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str
    message: str
    source: str
    span: tuple[int, int] | None = None

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "severity": self.severity,
            "message": self.message,
            "source": self.source,
            "span": list(self.span) if self.span else None,
        }


@dataclass
class SecurityReport:
    findings: list[Finding]
    risk_score: int
    decision: str

    def to_dict(self) -> dict:
        return {
            "risk_score": self.risk_score,
            "decision": self.decision,
            "findings": [item.to_dict() for item in self.findings],
        }


@dataclass(frozen=True)
class NlpProfile:
    language: str
    intent: str
    tone: str
    keywords: list[str]
    readability: float

    def to_dict(self) -> dict:
        return {
            "language": self.language,
            "intent": self.intent,
            "tone": self.tone,
            "keywords": self.keywords,
            "readability": self.readability,
        }


@dataclass(frozen=True)
class CopyRequest:
    brief: str
    segment: str
    channel: str
    intent: str
    tone: str


@dataclass(frozen=True)
class CampaignDraft:
    subject: str
    body: str
    cta: str
    engine: str


@dataclass
class CampaignResult:
    campaign_id: str
    name: str
    segment: str
    channel: str
    intent: str
    tone: str
    language: str
    keywords: list[str]
    readability: float
    status: str
    risk_score: int
    subject: str
    body: str
    cta: str
    engine: str
    audience: dict
    findings: list[Finding] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "campaign_id": self.campaign_id,
            "name": self.name,
            "segment": self.segment,
            "channel": self.channel,
            "intent": self.intent,
            "tone": self.tone,
            "language": self.language,
            "keywords": self.keywords,
            "readability": self.readability,
            "status": self.status,
            "risk_score": self.risk_score,
            "subject": self.subject,
            "body": self.body,
            "cta": self.cta,
            "engine": self.engine,
            "audience": self.audience,
            "findings": [item.to_dict() for item in self.findings],
        }
