"""Chemins du projet et ports I/O. Les ports sont branchés par infra.wiring."""

from __future__ import annotations

from contextvars import ContextVar
from pathlib import Path
from typing import Any, Callable

current_tenant: ContextVar[str | None] = ContextVar("current_tenant", default=None)


def project_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "sql" / "schema.sql").exists():
            return parent
    raise FileNotFoundError("sql/schema.sql est introuvable depuis le package.")


resolve_audience: Callable[[str], dict] | None = None
save_campaign: Callable[..., None] | None = None
list_contacts: Callable[[], list[dict]] | None = None
llm_client: Any = None
crm_connector: Any = None
campaign_performance: Callable[[], list] | None = None
save_targeting_run: Callable[[dict], None] | None = None
targeting_snapshot: Callable[[], dict | None] | None = None
exports_dir: Callable[[], Path] | None = None
models_dir: Callable[[], Path] | None = None


def require(name: str):
    value = globals()[name]
    if value is None:
        raise RuntimeError(
            f"Port {name} non branché. Appelez trustcampaign.infra.wiring.configure()."
        )
    return value


def exports() -> Path:
    getter = exports_dir
    if getter is not None:
        return getter()
    return project_root() / "exports"


def models() -> Path:
    getter = models_dir
    if getter is not None:
        return getter()
    return project_root() / "data" / "models"
