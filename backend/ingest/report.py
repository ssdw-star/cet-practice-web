"""Generate transparent data/import_report.json and data/DATA_SOURCES.md and orchestrate full ingestion."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

from backend import repository as repo
from backend.config import (
    get_data_sources_md_path,
    get_import_report_path,
    get_local_cet4_root,
    get_local_lecture_root,
)
from backend.ingest.import_local import run_local_import
from backend.ingest.import_web_supplement import run_web_supplement


USAGE_NOTICE = (
    "所有本地与公开导入的真题文本、答案解析与音频文件仅限本机与可信家庭局域网个人学习自用，"
    "未核实公开分发授权，严禁提交至 Git 仓库或对外公开分发。"
)
ALIGNMENT_NOTICE = (
    "当前导入的音频与听力原文按套卷与分段匹配，音频与原文逐句时间轴一致性尚未人工逐条核验"
    "（逐句时间戳对齐与点句播放已列入 M2 本地 Whisper 对齐计划）。"
)


def _write_reports(sources: list[dict], skipped_all: list[dict]) -> dict:
    papers = repo.list_all_papers()
    now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    total_questions = sum(len(p.all_objective_questions()) for p in papers)
    total_with_answers = sum(
        sum(1 for q in p.all_objective_questions() if q.answer.strip()) for p in papers
    )
    total_transcript_segments = sum(
        len(p.listening.transcript_segments) if p.listening else 0 for p in papers
    )
    with_audio = sum(1 for p in papers if p.has_audio)
    with_transcript = sum(1 for p in papers if p.has_transcript)
    with_audio_and_transcript = sum(1 for p in papers if p.has_audio and p.has_transcript)

    cet4_papers = [p for p in papers if p.level == "CET4"]
    cet6_papers = [p for p in papers if p.level == "CET6"]

    years_by_level = {
        "CET4": sorted({p.year for p in cet4_papers}),
        "CET6": sorted({p.year for p in cet6_papers}),
    }

    report = {
        "generated_at": now,
        "usage_notice": USAGE_NOTICE,
        "alignment_notice": ALIGNMENT_NOTICE,
        "summary": {
            "total_papers": len(papers),
            "cet4_papers": len(cet4_papers),
            "cet6_papers": len(cet6_papers),
            "full_papers": sum(1 for p in papers if p.coverage == "full_paper"),
            "listening_only": sum(1 for p in papers if p.coverage == "listening_only"),
            "partial_papers": sum(1 for p in papers if p.coverage == "partial"),
            "with_audio": with_audio,
            "with_transcript": with_transcript,
            "with_audio_and_transcript": with_audio_and_transcript,
            "total_objective_questions": total_questions,
            "questions_with_answers": total_with_answers,
            "total_transcript_segments": total_transcript_segments,
            "skipped_count": len(skipped_all),
            "years_by_level": years_by_level,
        },
        "sources": sources,
        "skipped": skipped_all,
    }

    report_path = get_import_report_path()
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    s = report["summary"]
    md_lines = [
        "# DATA_SOURCES · 真题数据来源与覆盖度说明",
        "",
        f"> 生成时间：`{now}`",
        "",
        "## 使用边界与授权声明",
        "",
        f"- **仅限本地个人学习自用**：{USAGE_NOTICE}",
        "- **Git 隔离边界**：本目录（`data/`）已被 `.gitignore` 严格忽略，绝不提交至 Git 版本库，亦严禁部署至公网对外提供下载或访问。",
        "- **只读与合规采集**：本机本地目录仅以只读方式扫描与索引，未移动、修改或删除任何原始文件；线上补充仅访问公开无登录墙、无验证码、非付费墙的 GitHub 开源仓库，绝不虚构或编造真题。",
        f"- **音频与原文对齐说明**：{ALIGNMENT_NOTICE}",
        "",
        "## 导入汇总统计",
        "",
        f"- **总套卷数**：{s['total_papers']} 套（CET-4：{s['cet4_papers']} 套，CET-6：{s['cet6_papers']} 套）",
        f"- **覆盖类型**：完整真题 {s['full_papers']} 套 / 听力专项 {s['listening_only']} 套 / 部分真题 {s['partial_papers']} 套",
        f"- **音频与原文覆盖**：同时含音频与分段原文 **{s['with_audio_and_transcript']}** 套 / 含可播放音频 **{s['with_audio']}** 套 / 含分段听力原文 **{s['with_transcript']}** 套（共 {s['total_transcript_segments']} 段）",
        f"- **标准答案覆盖**：**{s['questions_with_answers']} / {s['total_objective_questions']}** 道客观题已匹配标准答案（缺失答案的题目在交卷时不会计入判分分母）",
        f"- **年份覆盖**：CET-4 `{s['years_by_level']['CET4']}`；CET-6 `{s['years_by_level']['CET6']}`",
        f"- **跳过条目**：{s['skipped_count']} 项（主要为纯图扫描版 PDF 或旧版二进制 `.doc`）",
        "",
        "## 数据来源明细",
        "",
        "| 来源名称 | 类型 | 路径 / 仓库地址 | 导入套数 | 说明 |",
        "| --- | --- | --- | ---: | --- |",
    ]
    for src in sources:
        md_lines.append(
            f"| {src['name']} | `{src['source_type']}` | `{src['location']}` | {src['imported_papers']} | {src['notes']} |"
        )

    md_lines.extend(["", "## 跳过文件与原因（透明记录）", ""])
    if not skipped_all:
        md_lines.append("- 无跳过项。")
    else:
        for item in skipped_all:
            md_lines.append(f"- `{item['path']}` — {item['reason']}")

    get_data_sources_md_path().write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return report


def generate_reports(local_res: dict, web_res: dict) -> dict:
    local_cet4 = local_res.get("local_cet4", {})
    local_listening = local_res.get("local_listening", {})
    cet4_root = get_local_cet4_root()
    lecture_root = get_local_lecture_root()

    skipped_all = (
        local_cet4.get("skipped", [])
        + local_listening.get("skipped", [])
        + web_res.get("skipped", [])
    )
    sources = [
        {
            "name": "本地四级真题目录",
            "source_type": "local",
            "location": str(cet4_root) if cet4_root else "未配置（可通过 CET_LOCAL_CET4_DIR 指定）",
            "access_mode": "read_only",
            "imported_papers": len(local_cet4.get("imported_ids", [])),
            "notes": "通过环境变量 CET_LOCAL_CET4_DIR 指定的本地四级历年真题、解析与音频目录；只读扫描，原目录未做任何改动，仅限个人学习自用。",
        },
        {
            "name": "本地四六级听力讲义目录",
            "source_type": "local",
            "location": str(lecture_root) if lecture_root else "未配置（可通过 CET_LOCAL_LECTURE_DIR 指定）",
            "access_mode": "read_only",
            "imported_papers": len(local_listening.get("imported_ids", [])),
            "notes": "通过环境变量 CET_LOCAL_LECTURE_DIR 指定的本地四六级听力讲义与 MP3 音频目录；只读扫描，扫描版 PDF 已跳过并透明标注。",
        },
        {
            "name": "GitHub 公开开源仓库 wamich/english-exem-md",
            "source_type": "public_web",
            "location": "https://github.com/wamich/english-exem-md",
            "access_mode": "public_raw_http_no_auth",
            "imported_papers": len(web_res.get("wamich_imported_ids", [])),
            "notes": "公开无登录墙 Markdown 题库，补充 2023 年 6 月与 12 月 CET-4/CET-6 完整试卷（未核实公开再分发授权，仅限个人学习自用）。",
        },
        {
            "name": "GitHub 公开开源仓库 0609x/CET46-Resources",
            "source_type": "public_web",
            "location": "https://github.com/0609x/CET46-Resources",
            "access_mode": "public_raw_http_no_auth",
            "imported_papers": len(web_res.get("cet46_resources_imported_ids", [])),
            "notes": "公开无登录墙四六级资料仓库，补充 2023–2025 年 CET-6 与 CET-4 近年真题、解析与 MP3 听力音频（未核实公开再分发授权，仅限个人学习自用）。",
        },
    ]
    return _write_reports(sources, skipped_all)


def refresh_existing_reports() -> dict:
    """Recompute summary counts and notices from existing data/papers and prior report."""
    prev = repo.load_import_report()
    sources = prev.get("sources", [])
    skipped = prev.get("skipped", [])
    return _write_reports(sources, skipped)


def run_all(include_web: bool = True) -> dict:
    local_res = run_local_import()
    if include_web:
        web_res = run_web_supplement(local_res.get("cache_2023_12"))
    else:
        web_res = {"wamich_imported_ids": [], "cet46_resources_imported_ids": [], "skipped": []}
    return generate_reports(local_res, web_res)


if __name__ == "__main__":
    if "--refresh-only" in sys.argv:
        rep = refresh_existing_reports()
    else:
        rep = run_all(include_web=True)
    print(json.dumps(rep["summary"], ensure_ascii=False, indent=2))
