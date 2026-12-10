"""Repository helpers to load standardized papers, audio paths, and import reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from backend.config import (
    get_audio_dir,
    get_audio_index_path,
    get_data_sources_md_path,
    get_import_report_path,
    get_papers_dir,
)
from backend.schemas import Paper, PaperSummary


def load_audio_index() -> dict[str, str]:
    idx_path = get_audio_index_path()
    if not idx_path.exists():
        return {}
    try:
        return json.loads(idx_path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def resolve_audio_path(paper: Paper) -> Optional[Path]:
    if not paper.audio_filename:
        return None
    # 1. Direct file in data/audio/
    direct = get_audio_dir() / paper.audio_filename
    if direct.exists() and direct.is_file():
        return direct
    # 2. Read-only reference in data/audio_index.json
    index = load_audio_index()
    mapped = index.get(paper.audio_filename) or index.get(paper.id)
    if mapped:
        p = Path(mapped)
        if p.exists() and p.is_file():
            return p
    return None


def list_all_papers() -> list[Paper]:
    papers_dir = get_papers_dir()
    if not papers_dir.exists():
        return []
    items: list[Paper] = []
    for f in sorted(papers_dir.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            paper = Paper(**data)
            # Verify live audio availability
            if paper.audio_filename:
                paper.has_audio = resolve_audio_path(paper) is not None
            items.append(paper)
        except Exception:
            continue
    items.sort(key=lambda p: (p.year, p.month, -p.set_no), reverse=True)
    return items


def load_paper_by_id(paper_id: str) -> Optional[Paper]:
    papers_dir = get_papers_dir()
    candidate = papers_dir / f"{paper_id}.json"
    if candidate.exists():
        data = json.loads(candidate.read_text(encoding="utf-8"))
        paper = Paper(**data)
        if paper.audio_filename:
            paper.has_audio = resolve_audio_path(paper) is not None
        return paper
    # Fallback scan by id field
    for p in list_all_papers():
        if p.id == paper_id:
            return p
    return None


def paper_to_summary(paper: Paper, attempt_agg: Optional[dict] = None) -> PaperSummary:
    questions = paper.all_objective_questions()
    section_counts: dict[str, int] = {}
    answer_count = 0
    for q in questions:
        section_counts[q.section] = section_counts.get(q.section, 0) + 1
        if q.answer.strip():
            answer_count += 1
    agg = attempt_agg or {}
    return PaperSummary(
        id=paper.id,
        level=paper.level,
        year=paper.year,
        month=paper.month,
        set_no=paper.set_no,
        title=paper.title,
        coverage=paper.coverage,
        has_audio=paper.has_audio,
        has_transcript=paper.has_transcript,
        audio_filename=paper.audio_filename,
        source_meta=paper.source_meta,
        objective_question_count=len(questions),
        answer_count=answer_count,
        section_counts=section_counts,
        attempts_count=agg.get("attempts_count", 0),
        best_accuracy=agg.get("best_accuracy"),
        best_estimated_710=agg.get("best_estimated_710"),
        last_attempt_at=agg.get("last_attempt_at"),
        last_accuracy=agg.get("last_accuracy"),
    )


def load_import_report() -> dict:
    p = get_import_report_path()
    if not p.exists():
        return {
            "generated_at": None,
            "summary": {
                "total_papers": 0,
                "cet4_papers": 0,
                "cet6_papers": 0,
                "with_audio": 0,
                "with_transcript": 0,
                "skipped_count": 0,
            },
            "sources": [],
            "skipped": [],
            "usage_notice": "仅限本地个人学习自用，严禁对外公开分发或暴露公网。",
        }
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def load_data_sources_markdown() -> str:
    p = get_data_sources_md_path()
    if p.exists():
        return p.read_text(encoding="utf-8")
    return "# 数据来源说明\n\n尚未运行真题导入脚本。仅限本地个人学习自用。"
