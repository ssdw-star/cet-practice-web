"""Read-only local importer for user-supplied CET-4 past papers and CET-4/CET-6 listening materials."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional

from backend.config import (
    get_audio_index_path,
    get_local_cet4_root,
    get_local_lecture_root,
    get_papers_dir,
)
from backend.ingest.parser_utils import (
    extract_docx_text,
    extract_pdf_text,
    merge_paper_with_analysis,
    parse_answer_analysis_text,
    parse_full_question_paper,
    parse_mc_questions,
)
from backend.schemas import ListeningSection, Paper, SourceMeta

CN_SET_MAP = {"一": 1, "二": 2, "三": 3, "1": 1, "2": 2, "3": 3, "01": 1, "02": 2, "03": 3}


def _detect_set_no(name: str) -> Optional[int]:
    # Check explicit patterns: 第1套, 第一套, 卷一, (1), -01, 真题1
    patterns = [
        r"第\s*([123一二三])\s*套",
        r"卷\s*([123一二三])",
        r"[\(（]\s*([123一二三])\s*[\)）]",
        r"[-_](0?[123])(?=\.[A-Za-z0-9]+$)",
        r"(?:真题|解析|音频)\s*([123一二三])(?=\D|$)",
        r"全\s*([1])\s*套",
    ]
    for pat in patterns:
        m = re.search(pat, name)
        if m:
            return CN_SET_MAP.get(m.group(1))
    return None


def _is_multi_set_file(name: str) -> bool:
    return bool(re.search(r"全[三3]套|第一、第二、第三套|第二、第三套", name))


def _is_answer_file(name: str) -> bool:
    return any(k in name for k in ("答案", "解析", "详解", "速查"))


def _is_ignored_file(name: str) -> bool:
    return any(k in name for k in ("答题卡", "扫码", "微信"))


def _parse_year_month(folder_name: str) -> Optional[tuple[int, int]]:
    m = re.search(r"(20\d{2})\s*年\s*(\d{1,2})\s*月", folder_name)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None


def _split_multi_set_text(text: str) -> dict[int, str]:
    """Split a combined 3-set PDF text into {1: ..., 2: ..., 3: ...}."""
    markers = list(
        re.finditer(
            r"(?m)(?:20\d{2}\s*年\s*\d{1,2}\s*月[^\n]{0,20}?(?:第\s*([123一二三])\s*套|[\(（]\s*([123一二三])\s*[\)）])|大学英语四级考试20\d{2}年\d{1,2}月真题[\(（]第([123一二三])套[\)）])",
            text,
        )
    )
    # Keep first major occurrence for each set number that isn't inside table of contents
    found: dict[int, int] = {}
    for m in markers:
        line_tail = text[m.end() : m.end() + 40]
        if "...." in line_tail or "……" in line_tail:
            continue
        sn_raw = m.group(1) or m.group(2) or m.group(3)
        sn = CN_SET_MAP.get(sn_raw)
        if sn and sn not in found:
            found[sn] = m.start()
    if len(found) < 2:
        return {}
    ordered = sorted(found.items(), key=lambda x: x[1])
    out: dict[int, str] = {}
    for i, (sn, start) in enumerate(ordered):
        end = ordered[i + 1][1] if i + 1 < len(ordered) else len(text)
        out[sn] = text[start:end]
    return out


def _save_paper(paper: Paper) -> Path:
    papers_dir = get_papers_dir()
    papers_dir.mkdir(parents=True, exist_ok=True)
    out_path = papers_dir / f"{paper.id}.json"
    out_path.write_text(paper.model_dump_json(indent=2), encoding="utf-8")
    return out_path


def _load_audio_index() -> dict[str, str]:
    idx_path = get_audio_index_path()
    if idx_path.exists():
        try:
            return json.loads(idx_path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_audio_index(index: dict[str, str]) -> None:
    idx_path = get_audio_index_path()
    idx_path.parent.mkdir(parents=True, exist_ok=True)
    idx_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")


def import_local_cet4(audio_index: dict[str, str]) -> dict:
    """Import CET-4 papers from the user-configured read-only local directory (CET_LOCAL_CET4_DIR)."""
    imported: list[str] = []
    skipped: list[dict] = []

    cet4_root = get_local_cet4_root()
    if cet4_root is None:
        skipped.append(
            {
                "path": "env:CET_LOCAL_CET4_DIR",
                "reason": "未设置 CET_LOCAL_CET4_DIR，已跳过本地四级套卷导入",
            }
        )
        return {"imported_ids": imported, "skipped": skipped}

    if not cet4_root.exists():
        skipped.append({"path": str(cet4_root), "reason": "本地四级真题目录不存在"})
        return {"imported_ids": imported, "skipped": skipped}

    for folder in sorted(cet4_root.iterdir()):
        if not folder.is_dir():
            continue
        ym = _parse_year_month(folder.name)
        if not ym:
            continue
        year, month = ym

        q_texts: dict[int, tuple[str, str]] = {}  # set_no -> (text, filename)
        ans_texts: dict[int, list[tuple[str, str]]] = {}  # set_no -> [(text, filename)]
        audio_files: dict[int, Path] = {}
        fallback_audio: Optional[Path] = None

        for f in sorted(folder.iterdir()):
            if not f.is_file():
                continue
            name = f.name
            if _is_ignored_file(name):
                skipped.append({"path": str(f), "reason": "辅助答题卡/非试题文件，跳过"})
                continue

            ext = f.suffix.lower()
            if ext in (".mp3", ".m4a", ".wav"):
                sn = _detect_set_no(name)
                if "第二、第三套" in name:
                    audio_files[2] = f
                    audio_files[3] = f
                elif sn:
                    audio_files[sn] = f
                else:
                    fallback_audio = f
                continue

            if ext == ".doc":
                skipped.append({"path": str(f), "reason": "旧版二进制 .doc 格式（非 .docx），M1 暂跳过"})
                continue

            if ext == ".docx":
                try:
                    txt = extract_docx_text(f)
                    sn = _detect_set_no(name) or 3
                    q_texts[sn] = (txt, name)
                    if _is_answer_file(name):
                        ans_texts.setdefault(sn, []).append((txt, name))
                except Exception as exc:
                    skipped.append({"path": str(f), "reason": f"DOCX 读取失败: {exc}"})
                continue

            if ext != ".pdf":
                continue

            try:
                txt, pages, extractable = extract_pdf_text(f)
            except Exception as exc:
                skipped.append({"path": str(f), "reason": f"PDF 读取异常: {exc}"})
                continue

            if not extractable:
                skipped.append(
                    {
                        "path": str(f),
                        "reason": f"扫描版/纯图 PDF（共 {pages} 页，可提取文本过少），无法直接解析文本",
                    }
                )
                continue

            if _is_multi_set_file(name):
                split_map = _split_multi_set_text(txt)
                if split_map:
                    for sn, chunk in split_map.items():
                        if _is_answer_file(name):
                            ans_texts.setdefault(sn, []).append((chunk, name))
                        else:
                            q_texts[sn] = (chunk, name)
                    continue

            sn = _detect_set_no(name)
            if sn is None:
                # Single combined file like "2020年7月英语四级真题+听力+答案解析.pdf"
                if "真题" in name and _is_answer_file(name):
                    q_texts[1] = (txt, name)
                    ans_texts.setdefault(1, []).append((txt, name))
                elif _is_answer_file(name):
                    ans_texts.setdefault(1, []).append((txt, name))
                else:
                    q_texts[1] = (txt, name)
            else:
                if _is_answer_file(name):
                    ans_texts.setdefault(sn, []).append((txt, name))
                else:
                    q_texts[sn] = (txt, name)

        # Build papers for discovered sets
        all_sets = sorted(set(q_texts.keys()))
        for sn in all_sets:
            q_text, q_fname = q_texts[sn]
            paper_id = f"cet4-{year}-{month:02d}-{sn}"
            title = f"{year}年{month}月英语四级真题（第{sn}套）"
            src_refs = [f"{folder.name}/{q_fname}"]
            paper = parse_full_question_paper(
                raw_text=q_text,
                paper_id=paper_id,
                level="CET4",
                year=year,
                month=month,
                set_no=sn,
                title=title,
                source_meta=SourceMeta(
                    source_type="local",
                    source_ref=f"本地四级真题目录: {folder.name}/{q_fname}",
                    usage_scope="local_personal_only",
                ),
            )

            # Merge any matching answer/analysis PDFs
            for a_text, a_fname in ans_texts.get(sn, []):
                analysis = parse_answer_analysis_text(a_text, "CET4")
                paper = merge_paper_with_analysis(paper, analysis)
                if a_fname != q_fname:
                    src_refs.append(a_fname)

            # Attach audio (Note: in CET-4, set 3 often shares audio with set 1/2 if no separate mp3 exists,
            # only attach exact set audio or single-set fallback to remain accurate)
            matched_audio = audio_files.get(sn) or (fallback_audio if sn == 1 else None)
            if matched_audio and matched_audio.exists():
                audio_key = f"{paper_id}{matched_audio.suffix.lower()}"
                audio_index[audio_key] = str(matched_audio)
                paper.audio_filename = audio_key
                paper.has_audio = True

            paper.source_meta.source_ref = "本地四级真题目录: " + " + ".join(src_refs)
            # Keep only papers with meaningful parsed content
            if len(paper.all_objective_questions()) >= 5 or paper.writing or paper.translation:
                _save_paper(paper)
                imported.append(paper_id)
            else:
                skipped.append(
                    {
                        "path": str(folder / q_fname),
                        "reason": "文本结构不完整（如仅含作文/翻译说明页或版式异常），未生成有效试题",
                    }
                )

    return {"imported_ids": imported, "skipped": skipped}


def _split_lecture_docx_sets(text: str) -> dict[int, str]:
    """Split local listening lecture DOCX into sets 1..5."""
    markers = [
        (1, re.search(r"(?m)(?:^|\n)\s*(?:第一套|第1套|Questions\s+1\s+(?:to|and)\s+[24])", text)),
        (2, re.search(r"(?m)^\s*(?:第二套|第2套)", text)),
        (3, re.search(r"(?m)^\s*(?:第三套|第3套)", text)),
        (4, re.search(r"(?m)^\s*(?:第四套|第4套)", text)),
        (5, re.search(r"(?m)^\s*(?:第五套|第5套)", text)),
    ]
    found = [(sn, m.start()) for sn, m in markers if m]
    found.sort(key=lambda x: x[1])
    out: dict[int, str] = {}
    for i, (sn, start) in enumerate(found):
        end = found[i + 1][1] if i + 1 < len(found) else len(text)
        out[sn] = text[start:end]
    return out


def import_local_listening(audio_index: dict[str, str]) -> dict:
    """Import CET-4 & CET-6 listening sets (1-5) from user-configured lecture directory (CET_LOCAL_LECTURE_DIR)."""
    imported: list[str] = []
    skipped: list[dict] = []
    local_2023_12_cache: dict[str, dict] = {}  # key: "CET6-1" -> {analysis, audio_path}

    lecture_root = get_local_lecture_root()
    if lecture_root is None:
        skipped.append(
            {
                "path": "env:CET_LOCAL_LECTURE_DIR",
                "reason": "未设置 CET_LOCAL_LECTURE_DIR，已跳过本地四六级听力讲义导入",
            }
        )
        return {"imported_ids": imported, "skipped": skipped, "cache_2023_12": local_2023_12_cache}

    if not lecture_root.exists():
        skipped.append({"path": str(lecture_root), "reason": "本地四六级听力讲义目录不存在"})
        return {"imported_ids": imported, "skipped": skipped, "cache_2023_12": local_2023_12_cache}

    configs = [
        (
            "CET6",
            lecture_root / "六级" / "4.听力" / "2024下六级听力讲义.docx",
            lecture_root / "六级" / "4.听力" / "答案及听力原文",
            lecture_root / "六级" / "4.听力" / "音频",
        ),
        (
            "CET4",
            lecture_root / "四级" / "4.听力" / "2024下半年四级听力讲义 word可编辑.docx",
            lecture_root / "四级" / "4.听力" / "答案及原文",
            lecture_root / "四级" / "4.听力" / "音频",
        ),
    ]

    for level, docx_path, ans_dir, audio_dir in configs:
        if not docx_path.exists():
            skipped.append({"path": str(docx_path), "reason": "听力讲义 DOCX 不存在"})
            continue

        raw_docx = extract_docx_text(docx_path)
        set_chunks = _split_lecture_docx_sets(raw_docx)

        for sn in range(1, 6):
            chunk = set_chunks.get(sn, "")
            questions = parse_mc_questions(chunk, "listening", 1, 25)
            ans_pdf = ans_dir / f"第{sn}套.pdf"
            audio_candidates = [audio_dir / f"第{sn}套.mp3", audio_dir / f"第{sn}套.MP3"]
            audio_file = next((p for p in audio_candidates if p.exists()), None)

            analysis = {}
            detected_year, detected_month, mapped_set = 2024, 6, sn
            if ans_pdf.exists():
                try:
                    txt, pages, extractable = extract_pdf_text(ans_pdf)
                    if extractable:
                        analysis = parse_answer_analysis_text(txt, level)
                        # Check if PDF header identifies exact real exam date (e.g. 2023年12月)
                        if re.search(r"2023\s*年\s*1\s*2\s*月", txt[:300]):
                            detected_year, detected_month = 2023, 12
                            mapped_set = 1 if sn == 3 else (2 if sn == 4 else sn)
                            local_2023_12_cache[f"{level}-{mapped_set}"] = {
                                "analysis": analysis,
                                "audio_path": str(audio_file) if audio_file else None,
                                "ans_pdf": str(ans_pdf),
                            }
                    else:
                        skipped.append(
                            {
                                "path": str(ans_pdf),
                                "reason": f"扫描版/纯图 PDF（共 {pages} 页，仅含页眉或无文字层），听力题目与音频已导入但原文解析需扫描件 OCR",
                            }
                        )
                except Exception as exc:
                    skipped.append({"path": str(ans_pdf), "reason": f"解析 PDF 异常: {exc}"})

            if len(questions) < 5:
                skipped.append(
                    {
                        "path": f"{docx_path}#第{sn}套",
                        "reason": f"讲义第{sn}套仅解析出 {len(questions)} 道听力题，数量过少跳过",
                    }
                )
                continue

            paper_id = f"{level.lower()}-lecture-2024-set{sn}"
            title_suffix = f"（对应{detected_year}年{detected_month}月第{mapped_set}套）" if detected_year == 2023 else ""
            title = f"本地{'六级' if level == 'CET6' else '四级'}听力专项第{sn}套{title_suffix}"

            paper = Paper(
                id=paper_id,
                level=level,  # type: ignore[arg-type]
                year=detected_year,
                month=detected_month,
                set_no=sn,
                title=title,
                coverage="listening_only",
                has_audio=False,
                has_transcript=False,
                audio_filename=None,
                source_meta=SourceMeta(
                    source_type="local",
                    source_ref=f"本地四六级听力讲义目录: {docx_path.name} / 第{sn}套",
                    usage_scope="local_personal_only",
                ),
                listening=ListeningSection(
                    directions="Listen carefully and choose the best answer for Questions 1 to 25.",
                    questions=questions,
                    transcript_segments=[],
                ),
            )
            if analysis:
                paper = merge_paper_with_analysis(paper, analysis)

            if audio_file:
                audio_key = f"{paper_id}{audio_file.suffix.lower()}"
                audio_index[audio_key] = str(audio_file)
                paper.audio_filename = audio_key
                paper.has_audio = True

            _save_paper(paper)
            imported.append(paper_id)

    return {
        "imported_ids": imported,
        "skipped": skipped,
        "cache_2023_12": local_2023_12_cache,
    }


def run_local_import() -> dict:
    audio_index = _load_audio_index()
    cet4_res = import_local_cet4(audio_index)
    lecture_res = import_local_listening(audio_index)
    _save_audio_index(audio_index)
    return {
        "local_cet4": cet4_res,
        "local_listening": {
            "imported_ids": lecture_res["imported_ids"],
            "skipped": lecture_res["skipped"],
        },
        "cache_2023_12": lecture_res["cache_2023_12"],
    }


if __name__ == "__main__":
    res = run_local_import()
    print(
        f"Local import done: local_cet4={len(res['local_cet4']['imported_ids'])}, "
        f"local_listening={len(res['local_listening']['imported_ids'])}, "
        f"skipped={len(res['local_cet4']['skipped']) + len(res['local_listening']['skipped'])}"
    )
