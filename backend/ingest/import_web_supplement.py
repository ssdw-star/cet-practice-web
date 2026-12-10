"""Public open-source GitHub supplement importer for CET-6 full papers and 2023-2025 CET-4/CET-6 papers.

Uses only public, login-free, captcha-free raw GitHub URLs from:
1. https://github.com/wamich/english-exem-md (2023.06 & 2023.12 CET-4 & CET-6 full Markdown papers)
2. https://github.com/0609x/CET46-Resources (2023-2025 CET-6 & CET-4 text PDFs, DOCX, answers, and MP3 audio)

All downloaded files are stored exclusively in git-ignored `data/` (`CET_DATA_DIR`).
"""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Optional

from backend.config import get_audio_dir, get_audio_index_path, get_data_dir, get_papers_dir
from backend.ingest.parser_utils import (
    extract_docx_text,
    extract_pdf_text,
    merge_paper_with_analysis,
    parse_answer_analysis_text,
    parse_full_question_paper,
)
from backend.schemas import Paper, SourceMeta


def _download_raw(repo: str, branch: str, repo_path: str, dest: Path, timeout: int = 45) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 200:
        return dest
    encoded = urllib.parse.quote(repo_path, safe="/")
    url = f"https://raw.githubusercontent.com/{repo}/{branch}/{encoded}"
    req = urllib.request.Request(url, headers={"User-Agent": "cet-practice-web-personal-importer/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = resp.read()
    dest.write_bytes(data)
    return dest


def _save_paper(paper: Paper) -> Path:
    papers_dir = get_papers_dir()
    papers_dir.mkdir(parents=True, exist_ok=True)
    out = papers_dir / f"{paper.id}.json"
    out.write_text(paper.model_dump_json(indent=2), encoding="utf-8")
    return out


def _load_audio_index() -> dict[str, str]:
    p = get_audio_index_path()
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_audio_index(idx: dict[str, str]) -> None:
    p = get_audio_index_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(idx, ensure_ascii=False, indent=2), encoding="utf-8")


# Curated public open-source supplement catalog (all verified text-extractable or Markdown + audio)
WAMICH_SPECS = [
    # (level, year, month, set_no, repo_path)
    ("CET6", 2023, 6, 1, "CET6/2023.06/cet6-2023-06-1.md"),
    ("CET6", 2023, 6, 2, "CET6/2023.06/cet6-2023-06-2.md"),
    ("CET6", 2023, 6, 3, "CET6/2023.06/cet6-2023-06-3.md"),
    ("CET6", 2023, 12, 1, "CET6/2023.12/cet6-2023-12-1.md"),
    ("CET6", 2023, 12, 2, "CET6/2023.12/cet6-2023-12-2.md"),
    ("CET6", 2023, 12, 3, "CET6/2023.12/cet6-2023-12-3.md"),
    ("CET4", 2023, 6, 1, "CET4/2023.06/cet4-2023-06-1.md"),
    ("CET4", 2023, 6, 2, "CET4/2023.06/cet4-2023-06-2.md"),
    ("CET4", 2023, 12, 1, "CET4/2023.12/cet4-2023-12-1.md"),
    ("CET4", 2023, 12, 2, "CET4/2023.12/cet4-2023-12-2.md"),
]

# Compact, text-rich 2023-2025 CET-6 & CET-4 papers + audio from 0609x/CET46-Resources
CET46_RESOURCES_SPECS = [
    # 2024.06 CET-6 (DOCX questions + text PDF answers/transcripts)
    {
        "level": "CET6",
        "year": 2024,
        "month": 6,
        "set_no": 1,
        "q_path": "六级真题/2024.06/真题Word/2024年6月第1套英语六级真题【推荐使用PDF版】.docx",
        "ans_path": "六级真题/2024.06/答案解析/2024年6月第1套英语六级真题解析.pdf",
        "audio_path": None,
    },
    {
        "level": "CET6",
        "year": 2024,
        "month": 6,
        "set_no": 2,
        "q_path": "六级真题/2024.06/真题Word/2024年6月第2套英语六级真题【推荐使用PDF版】.docx",
        "ans_path": "六级真题/2024.06/答案解析/2024年6月第2套英语六级真题解析.pdf",
        "audio_path": None,
    },
    {
        "level": "CET6",
        "year": 2024,
        "month": 6,
        "set_no": 3,
        "q_path": "六级真题/2024.06/真题Word/2024年6月第3套英语六级真题【推荐使用PDF版】.docx",
        "ans_path": "六级真题/2024.06/答案解析/2024年6月第3套英语六级真题解析.pdf",
        "audio_path": None,
    },
    # 2025.12 CET-6 (compact text PDFs + text answer PDFs + real MP3 audio!)
    {
        "level": "CET6",
        "year": 2025,
        "month": 12,
        "set_no": 1,
        "q_path": "六级真题/2025.12/真题PDF/cet6_2025_12_1.pdf",
        "ans_path": "六级真题/2025.12/答案解析/cet6_2025_12_1_ans.pdf",
        "audio_path": "六级真题/2025.12/听力音频/2025年12月六级听力第1套.mp3",
    },
    {
        "level": "CET6",
        "year": 2025,
        "month": 12,
        "set_no": 2,
        "q_path": "六级真题/2025.12/真题PDF/cet6_2025_12_2.pdf",
        "ans_path": "六级真题/2025.12/答案解析/cet6_2025_12_2_ans.pdf",
        "audio_path": "六级真题/2025.12/听力音频/2025年12月六级听力第2套.mp3",
    },
    {
        "level": "CET6",
        "year": 2025,
        "month": 12,
        "set_no": 3,
        "q_path": "六级真题/2025.12/真题PDF/cet6_2025_12_3.pdf",
        "ans_path": "六级真题/2025.12/答案解析/cet6_2025_12_3_ans.pdf",
        "audio_path": None,
    },
    # 2024.06 CET-4 (compact text PDFs + quick answer + full answer + MP3 audio)
    {
        "level": "CET4",
        "year": 2024,
        "month": 6,
        "set_no": 1,
        "q_path": "四级真题/2024.06/真题PDF/cet4_2024_06_1.pdf",
        "ans_path": "四级真题/2024.06/答案解析/cet4_2024_06_1_ans.pdf",
        "quick_ans_path": "四级真题/2024.06/答案解析/2024年06月四级考试真题答案速查（第1套）.pdf",
        "audio_path": "四级真题/2024.06/听力音频/2024年6月四级真题（第1套）.mp3",
    },
    {
        "level": "CET4",
        "year": 2024,
        "month": 6,
        "set_no": 2,
        "q_path": "四级真题/2024.06/真题PDF/cet4_2024_06_2.pdf",
        "ans_path": "四级真题/2024.06/答案解析/cet4_2024_06_2_ans.pdf",
        "quick_ans_path": "四级真题/2024.06/答案解析/2024年06月四级考试真题答案速查（第2套）.pdf",
        "audio_path": "四级真题/2024.06/听力音频/2024年6月四级真题（第2套）.mp3",
    },
    # 2024.12 CET-4 (compact text PDFs + answers + MP3 audio)
    {
        "level": "CET4",
        "year": 2024,
        "month": 12,
        "set_no": 1,
        "q_path": "四级真题/2024.12/真题PDF/cet4_2024_12_1.pdf",
        "ans_path": "四级真题/2024.12/答案解析/cet4_2024_12_1_ans.pdf",
        "audio_path": "四级真题/2024.12/听力音频/2024年12月英语四级听力（第一套）.mp3",
    },
    {
        "level": "CET4",
        "year": 2024,
        "month": 12,
        "set_no": 2,
        "q_path": "四级真题/2024.12/真题PDF/cet4_2024_12_2.pdf",
        "ans_path": "四级真题/2024.12/答案解析/cet4_2024_12_2_ans.pdf",
        "audio_path": "四级真题/2024.12/听力音频/2024年12月英语四级听力（第二套）.mp3",
    },
    # 2025.06 & 2025.12 CET-4
    {
        "level": "CET4",
        "year": 2025,
        "month": 6,
        "set_no": 1,
        "q_path": "四级真题/2025.06/真题PDF/cet4_2025_06_1.pdf",
        "ans_path": "四级真题/2025.06/答案解析/cet4_2025_06_1_ans.pdf",
        "audio_path": "四级真题/2025.06/听力音频/2025年6月四级音频1.MP3",
    },
    {
        "level": "CET4",
        "year": 2025,
        "month": 12,
        "set_no": 1,
        "q_path": "四级真题/2025.12/真题PDF/cet4_2025_12_1.pdf",
        "ans_path": "四级真题/2025.12/答案解析/cet4_2025_12_1_ans.pdf",
        "audio_path": None,
    },
]

# Extra audio/answer enrichment for wamich 2023.06 CET-6 from 0609x/CET46-Resources
CET6_2023_06_ENRICH = {
    1: {
        "ans_path": "六级真题/2023.06/答案解析/2023.06六级真题第1套详解.pdf",
        "audio_path": "六级真题/2023.06/听力音频/2023.06六级真题第1套听力音频.mp3",
    },
    2: {
        "ans_path": "六级真题/2023.06/答案解析/2023.06六级真题第2套详解.pdf",
        "audio_path": "六级真题/2023.06/听力音频/2023.06六级真题第2套听力音频.mp3",
    },
}


def run_web_supplement(local_2023_12_cache: Optional[dict] = None) -> dict:
    cache_dir = get_data_dir() / "web_cache"
    audio_dir = get_audio_dir()
    audio_dir.mkdir(parents=True, exist_ok=True)
    audio_index = _load_audio_index()

    imported_wamich: list[str] = []
    imported_0609x: list[str] = []
    skipped: list[dict] = []
    local_cache = local_2023_12_cache or {}

    # 1. Import 2023.06 & 2023.12 Markdown papers from wamich/english-exem-md
    for level, year, month, set_no, repo_path in WAMICH_SPECS:
        paper_id = f"{level.lower()}-{year}-{month:02d}-{set_no}"
        local_md = cache_dir / "wamich" / repo_path
        try:
            _download_raw("wamich/english-exem-md", "main", repo_path, local_md)
            md_text = local_md.read_text(encoding="utf-8")
        except Exception as exc:
            skipped.append({"path": f"github:wamich/english-exem-md/{repo_path}", "reason": f"下载失败: {exc}"})
            continue

        title = f"{year}年{month}月英语{'六级' if level == 'CET6' else '四级'}真题（第{set_no}套）"
        paper = parse_full_question_paper(
            raw_text=md_text,
            paper_id=paper_id,
            level=level,
            year=year,
            month=month,
            set_no=set_no,
            title=title,
            source_meta=SourceMeta(
                source_type="public_web",
                source_ref=f"https://github.com/wamich/english-exem-md/blob/main/{repo_path}",
                usage_scope="local_personal_only",
            ),
        )

        # Cross-enrich 2023.12 sets 1 & 2 with local lecture answers, transcripts & MP3 audio if available
        if year == 2023 and month == 12 and f"{level}-{set_no}" in local_cache:
            entry = local_cache[f"{level}-{set_no}"]
            if entry.get("analysis"):
                paper = merge_paper_with_analysis(paper, entry["analysis"])
            if entry.get("audio_path") and Path(entry["audio_path"]).exists():
                src_audio = Path(entry["audio_path"])
                audio_key = f"{paper_id}{src_audio.suffix.lower()}"
                audio_index[audio_key] = str(src_audio)
                paper.audio_filename = audio_key
                paper.has_audio = True
            paper.source_meta.source_ref += " + 本地讲义解析与音频"

        # Cross-enrich 2023.06 CET-6 sets 1 & 2 with 0609x answers + MP3 audio!
        if level == "CET6" and year == 2023 and month == 6 and set_no in CET6_2023_06_ENRICH:
            enr = CET6_2023_06_ENRICH[set_no]
            try:
                ans_dest = cache_dir / "0609x" / enr["ans_path"]
                _download_raw("0609x/CET46-Resources", "main", enr["ans_path"], ans_dest, timeout=60)
                a_txt, pages, ok = extract_pdf_text(ans_dest)
                if ok:
                    paper = merge_paper_with_analysis(paper, parse_answer_analysis_text(a_txt, "CET6"))
                else:
                    skipped.append({"path": f"github:0609x/CET46-Resources/{enr['ans_path']}", "reason": f"扫描版解析 PDF（{pages}页），未能提取文字"})
            except Exception as exc:
                skipped.append({"path": f"github:0609x/CET46-Resources/{enr['ans_path']}", "reason": f"下载解析失败: {exc}"})

            try:
                audio_key = f"{paper_id}.mp3"
                audio_dest = audio_dir / audio_key
                _download_raw("0609x/CET46-Resources", "main", enr["audio_path"], audio_dest, timeout=120)
                if audio_dest.exists() and audio_dest.stat().st_size > 10000:
                    paper.audio_filename = audio_key
                    paper.has_audio = True
                    paper.source_meta.source_ref += " + 0609x/CET46-Resources 音频/解析"
            except Exception as exc:
                skipped.append({"path": f"github:0609x/CET46-Resources/{enr['audio_path']}", "reason": f"下载音频失败: {exc}"})

        _save_paper(paper)
        imported_wamich.append(paper_id)

    # 2. Import 2024-2025 CET-6 & CET-4 papers + audio from 0609x/CET46-Resources
    for spec in CET46_RESOURCES_SPECS:
        level = spec["level"]
        year = spec["year"]
        month = spec["month"]
        set_no = spec["set_no"]
        paper_id = f"{level.lower()}-{year}-{month:02d}-{set_no}"
        q_repo_path = spec["q_path"]
        q_dest = cache_dir / "0609x" / q_repo_path

        try:
            _download_raw("0609x/CET46-Resources", "main", q_repo_path, q_dest, timeout=60)
            if q_dest.suffix.lower() == ".docx":
                q_text = extract_docx_text(q_dest)
                extractable = len(q_text.strip()) > 300
                pages = 0
            else:
                q_text, pages, extractable = extract_pdf_text(q_dest)
            if not extractable:
                skipped.append(
                    {
                        "path": f"github:0609x/CET46-Resources/{q_repo_path}",
                        "reason": f"扫描版/纯图 PDF（共 {pages} 页），无法直接提取文字",
                    }
                )
                continue
        except Exception as exc:
            skipped.append({"path": f"github:0609x/CET46-Resources/{q_repo_path}", "reason": f"下载或读取试题失败: {exc}"})
            continue

        title = f"{year}年{month}月英语{'六级' if level == 'CET6' else '四级'}真题（第{set_no}套）"
        paper = parse_full_question_paper(
            raw_text=q_text,
            paper_id=paper_id,
            level=level,
            year=year,
            month=month,
            set_no=set_no,
            title=title,
            source_meta=SourceMeta(
                source_type="public_web",
                source_ref=f"https://github.com/0609x/CET46-Resources/blob/main/{q_repo_path}",
                usage_scope="local_personal_only",
            ),
        )

        # Quick answer key if available
        if spec.get("quick_ans_path"):
            qa_repo_path = spec["quick_ans_path"]
            qa_dest = cache_dir / "0609x" / qa_repo_path
            try:
                _download_raw("0609x/CET46-Resources", "main", qa_repo_path, qa_dest, timeout=60)
                qa_txt, _, ok = extract_pdf_text(qa_dest)
                if ok:
                    paper = merge_paper_with_analysis(paper, parse_answer_analysis_text(qa_txt, level))
            except Exception as exc:
                skipped.append({"path": f"github:0609x/CET46-Resources/{qa_repo_path}", "reason": f"速查答案下载失败: {exc}"})

        # Detailed answer & transcript PDF
        if spec.get("ans_path"):
            a_repo_path = spec["ans_path"]
            a_dest = cache_dir / "0609x" / a_repo_path
            try:
                _download_raw("0609x/CET46-Resources", "main", a_repo_path, a_dest, timeout=60)
                a_txt, a_pages, ok = extract_pdf_text(a_dest)
                if ok:
                    paper = merge_paper_with_analysis(paper, parse_answer_analysis_text(a_txt, level))
                else:
                    skipped.append(
                        {
                            "path": f"github:0609x/CET46-Resources/{a_repo_path}",
                            "reason": f"解析 PDF 为扫描版（共 {a_pages} 页），未提取出解析原文",
                        }
                    )
            except Exception as exc:
                skipped.append({"path": f"github:0609x/CET46-Resources/{a_repo_path}", "reason": f"解析下载失败: {exc}"})

        # Audio MP3
        if spec.get("audio_path"):
            au_repo_path = spec["audio_path"]
            ext = Path(au_repo_path).suffix.lower() or ".mp3"
            audio_key = f"{paper_id}{ext}"
            au_dest = audio_dir / audio_key
            try:
                _download_raw("0609x/CET46-Resources", "main", au_repo_path, au_dest, timeout=150)
                if au_dest.exists() and au_dest.stat().st_size > 10000:
                    paper.audio_filename = audio_key
                    paper.has_audio = True
            except Exception as exc:
                skipped.append({"path": f"github:0609x/CET46-Resources/{au_repo_path}", "reason": f"音频下载失败: {exc}"})

        if len(paper.all_objective_questions()) >= 5 or paper.writing or paper.translation:
            _save_paper(paper)
            imported_0609x.append(paper_id)
        else:
            skipped.append({"path": f"github:0609x/CET46-Resources/{q_repo_path}", "reason": "解析出的题目数量不足"})

    _save_audio_index(audio_index)
    return {
        "wamich_imported_ids": imported_wamich,
        "cet46_resources_imported_ids": imported_0609x,
        "skipped": skipped,
    }


if __name__ == "__main__":
    res = run_web_supplement()
    print(
        f"Web supplement done: wamich={len(res['wamich_imported_ids'])}, "
        f"0609x={len(res['cet46_resources_imported_ids'])}, skipped={len(res['skipped'])}"
    )
