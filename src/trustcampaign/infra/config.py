"""Chemins du projet. Les données peuvent être déplacées via TRUSTCAMPAIGN_HOME."""

from __future__ import annotations

import os
from pathlib import Path

from trustcampaign.core.runtime import project_root as code_root


def data_root() -> Path:
    override = os.environ.get("TRUSTCAMPAIGN_HOME")
    if override:
        return Path(override)
    return code_root()


def db_path() -> Path:
    return data_root() / "data" / "trustcampaign.db"


def export_dir() -> Path:
    return data_root() / "exports"


def schema_path() -> Path:
    return code_root() / "sql" / "schema.sql"
