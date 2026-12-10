"""Configuration and dynamic path helpers for cet-practice-web backend."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
FIXTURES_DIR = BACKEND_DIR / "fixtures"
FRONTEND_DIST_DIR = REPO_ROOT / "frontend" / "dist"


def get_local_cet4_root() -> Optional[Path]:
    """Resolve optional local CET-4 past-paper root directory from CET_LOCAL_CET4_DIR."""
    raw = os.environ.get("CET_LOCAL_CET4_DIR", "").strip()
    if raw:
        return Path(raw).resolve()
    return None


def get_local_lecture_root() -> Optional[Path]:
    """Resolve optional local CET-4/CET-6 listening lecture root from CET_LOCAL_LECTURE_DIR."""
    raw = os.environ.get("CET_LOCAL_LECTURE_DIR", "").strip()
    if raw:
        return Path(raw).resolve()
    return None


def get_data_dir() -> Path:
    """Resolve data directory dynamically so tests can override CET_DATA_DIR."""
    override = os.environ.get("CET_DATA_DIR", "").strip()
    if override:
        return Path(override).resolve()
    return REPO_ROOT / "data"


def get_papers_dir() -> Path:
    return get_data_dir() / "papers"


def get_audio_dir() -> Path:
    return get_data_dir() / "audio"


def get_audio_index_path() -> Path:
    return get_data_dir() / "audio_index.json"


def get_db_path() -> Path:
    db_override = os.environ.get("CET_DB_PATH")
    if db_override:
        return Path(db_override).resolve()
    return get_data_dir() / "cet_practice.db"


def get_import_report_path() -> Path:
    return get_data_dir() / "import_report.json"


def get_data_sources_md_path() -> Path:
    return get_data_dir() / "DATA_SOURCES.md"
