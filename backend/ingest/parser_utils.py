"""Robust parsers for CET-4/CET-6 question PDFs/DOCX/Markdown and answer/transcript PDFs."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Optional

import docx
import pypdf

from backend.schemas import (
    CarefulPassage,
    ListeningSection,
    MatchingParagraph,
    Paper,
    QuestionItem,
    ReadingBankedSection,
    ReadingCarefulSection,
    ReadingMatchingSection,
    SourceMeta,
    TranscriptSegment,
    TranslationSection,
    WritingSection,
)

# Silence noisy pypdf xref warnings on older exam PDFs
logging.getLogger("pypdf").setLevel(logging.ERROR)


def extract_pdf_text(path: Path) -> tuple[str, int, bool]:
    """Return (text, page_count, is_text_extractable)."""
    reader = pypdf.PdfReader(str(path))
    pages = len(reader.pages)
    chunks: list[str] = []
    for pg in reader.pages:
        try:
            chunks.append(pg.extract_text() or "")
        except Exception:
            chunks.append("")
    full_text = "\n".join(chunks)
    # Strip boilerplate watermarks / page numbers when checking extractability
    non_ws = re.sub(r"\s+", "", full_text)
    extractable = len(non_ws) >= max(350, pages * 40)
    return full_text, pages, extractable


def extract_docx_text(path: Path) -> str:
    doc = docx.Document(str(path))
    lines = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
    for tbl in doc.tables:
        for row in tbl.rows:
            cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
            if cells:
                lines.append("  ".join(cells))
    return "\n".join(lines)


def _clean_md_formatting(text: str) -> str:
    text = re.sub(r"</?u>", "", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"\1", text)
    text = re.sub(r"(?m)^#{1,6}\s*", "", text)
    text = re.sub(r"^\s*>\s?", "", text, flags=re.M)
    text = re.sub(r"_([^_\n]+)_", r"\1", text)
    return text


def _normalize_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("（", "(").replace("）", ")")
    text = text.replace("：", ":").replace("．", ".")
    text = text.replace("Ⅰ", "I").replace("Ⅱ", "II").replace("Ⅲ", "III").replace("Ⅳ", "IV")
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    return text


def _split_parts(text: str) -> dict[str, str]:
    """Split a full CET paper into Part I (Writing), Part II (Listening), Part III (Reading), Part IV (Translation)."""
    norm = _normalize_text(_clean_md_formatting(text))
    part_patterns = [
        ("part1", re.compile(r"(?im)^\s*Part\s*I\b[^\n]*Writing[^\n]*")),
        ("part2", re.compile(r"(?im)^\s*Part\s*II\b[^\n]*Listening[^\n]*")),
        ("part3", re.compile(r"(?im)^\s*Part\s*III\b[^\n]*Reading[^\n]*")),
        ("part4", re.compile(r"(?im)^\s*Part\s*IV\b[^\n]*Translation[^\n]*")),
    ]
    positions: list[tuple[int, str]] = []
    for name, pat in part_patterns:
        m = pat.search(norm)
        if m:
            positions.append((m.start(), name))
    positions.sort(key=lambda x: x[0])

    parts: dict[str, str] = {}
    for idx, (start, name) in enumerate(positions):
        end = positions[idx + 1][0] if idx + 1 < len(positions) else len(norm)
        parts[name] = norm[start:end].strip()
    return parts


def parse_mc_questions(
    block: str,
    section: str,
    min_q: int,
    max_q: int,
    passage_id: Optional[str] = None,
) -> list[QuestionItem]:
    """Parse numbered multiple-choice questions (A/B/C/D) from a section block."""
    norm = _normalize_text(_clean_md_formatting(block))
    # Find question starts like "1. " or "46. " at line start or after newline
    q_starts = list(
        re.finditer(r"(?m)^\s*(\d{1,2})\s*[\.\、\)]\s*(?=(?:[A-Z]\s*[\)\.]|[A-Za-z\"“‘]))", norm)
    )
    filtered = [m for m in q_starts if min_q <= int(m.group(1)) <= max_q]
    # Deduplicate by first occurrence per question number in order
    seen: set[int] = set()
    ordered: list[re.Match] = []
    for m in filtered:
        num = int(m.group(1))
        if num not in seen:
            seen.add(num)
            ordered.append(m)

    questions: list[QuestionItem] = []
    opt_pat = re.compile(r"(?:^|(?<=\s))([A-D])\s*[\)\.\]]\s*")

    for i, m in enumerate(ordered):
        num = int(m.group(1))
        start = m.end()
        end = ordered[i + 1].start() if i + 1 < len(ordered) else len(norm)
        chunk = norm[start:end].strip()
        # Trim trailing section headers or "Questions X to Y"
        chunk = re.split(
            r"(?im)^\s*(?:Section\s+[A-C]|Questions?\s+\d+|Passage\s+(?:One|Two)|Part\s+[IV]+)\b",
            chunk,
        )[0].strip()

        opt_matches = list(opt_pat.finditer(chunk))
        if len(opt_matches) < 2:
            continue

        prompt = " ".join(chunk[: opt_matches[0].start()].split()).strip()
        options: dict[str, str] = {}
        for j, om in enumerate(opt_matches):
            letter = om.group(1)
            o_start = om.end()
            o_end = opt_matches[j + 1].start() if j + 1 < len(opt_matches) else len(chunk)
            val = " ".join(chunk[o_start:o_end].split()).strip()
            if letter not in options and val:
                options[letter] = val

        if len(options) >= 2:
            questions.append(
                QuestionItem(
                    number=num,
                    section=section,  # type: ignore[arg-type]
                    prompt=prompt or f"Question {num}",
                    options=options,
                    passage_id=passage_id,
                )
            )
    return questions


def parse_writing(part1: str) -> Optional[WritingSection]:
    if not part1 or len(part1) < 40:
        return None
    body = re.sub(r"(?im)^\s*Part\s*I\b[^\n]*\n?", "", part1, count=1).strip()
    m = re.search(r"(?im)Directions?\s*:\s*", body)
    if m:
        prompt = body[m.end() :].strip()
    else:
        prompt = body
    prompt = " ".join(prompt.split())
    return WritingSection(
        directions="For this part, you are allowed 30 minutes to write an essay.",
        prompt=prompt[:2000],
    )


def parse_translation(part4: str) -> Optional[TranslationSection]:
    if not part4 or len(part4) < 30:
        return None
    body = re.sub(r"(?im)^\s*Part\s*IV\b[^\n]*\n?", "", part4, count=1).strip()
    # Extract Chinese paragraph after Directions
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    cn_lines = [ln for ln in lines if re.search(r"[\u4e00-\u9fff]{6,}", ln)]
    source_text = "\n".join(cn_lines).strip() if cn_lines else body
    return TranslationSection(
        directions="For this part, you are allowed 30 minutes to translate a passage from Chinese into English.",
        source_text=source_text[:2500],
    )


def parse_reading_sections(
    part3: str,
) -> tuple[
    Optional[ReadingBankedSection],
    Optional[ReadingMatchingSection],
    Optional[ReadingCarefulSection],
]:
    if not part3:
        return None, None, None
    sec_a_m = re.search(r"(?im)^\s*Section\s*A\b", part3)
    sec_b_m = re.search(r"(?im)^\s*Section\s*B\b", part3)
    sec_c_m = re.search(r"(?im)^\s*Section\s*C\b", part3)

    sec_a = ""
    sec_b = ""
    sec_c = ""
    if sec_a_m:
        end_a = sec_b_m.start() if sec_b_m else (sec_c_m.start() if sec_c_m else len(part3))
        sec_a = part3[sec_a_m.start() : end_a].strip()
    if sec_b_m:
        end_b = sec_c_m.start() if sec_c_m else len(part3)
        sec_b = part3[sec_b_m.start() : end_b].strip()
    if sec_c_m:
        sec_c = part3[sec_c_m.start() :].strip()

    banked = _parse_banked_cloze(sec_a) if sec_a else None
    matching = _parse_matching(sec_b) if sec_b else None
    careful = _parse_careful(sec_c) if sec_c else None
    return banked, matching, careful


def _parse_banked_cloze(sec_a: str) -> Optional[ReadingBankedSection]:
    # Extract word bank A) .. O)
    wb_matches = list(re.finditer(r"(?:^|(?<=\s))([A-O])\s*[\)\.\]]\s*([A-Za-z][A-Za-z\-']+)", sec_a))
    # Word bank typically appears after blank 35
    pos_35 = sec_a.find("35")
    wb_candidates = [m for m in wb_matches if m.start() > max(0, pos_35 - 50)]
    word_bank: dict[str, str] = {}
    first_wb_pos = len(sec_a)
    for m in wb_candidates:
        letter, word = m.group(1), m.group(2).strip()
        if letter not in word_bank:
            word_bank[letter] = word
            first_wb_pos = min(first_wb_pos, m.start())

    # Passage sits between Directions and Word Bank
    dir_end = 0
    m_dir = re.search(r"(?is)Directions?\s*:.*?(?:more\s+than\s+once\.|Answer\s+Sheet\s+2[^\n]*\n)", sec_a)
    if m_dir:
        dir_end = m_dir.end()
    passage_raw = sec_a[dir_end:first_wb_pos].strip()
    passage_raw = re.sub(r"(?im)^\s*Section\s*A\s*", "", passage_raw).strip()
    # Normalize blank markers like __26__ or 26_____ into [26]
    passage = re.sub(r"_*\s*\b(2[6-9]|3[0-5])\b\s*_+", r" [\1] ", passage_raw)
    passage = re.sub(r"\s{2,}", " ", passage)

    if len(passage) < 120 and len(word_bank) < 5:
        return None

    options = word_bank if word_bank else {chr(65 + i): chr(65 + i) for i in range(15)}
    questions = [
        QuestionItem(
            number=n,
            section="reading_banked",
            prompt=f"Blank [{n}]",
            options=options,
        )
        for n in range(26, 36)
    ]
    return ReadingBankedSection(
        directions="Select one word for each blank from the list of choices given in the word bank. You may not use any of the words in the bank more than once.",
        passage=passage[:5000],
        word_bank=word_bank,
        questions=questions,
    )


def _parse_matching(sec_b: str) -> Optional[ReadingMatchingSection]:
    # Paragraphs labeled A) / [A] / A. and statements 36..45
    q36_m = re.search(r"(?m)^\s*36\s*[\.\、\)]\s*", sec_b)
    if not q36_m:
        return None

    article_part = sec_b[: q36_m.start()].strip()
    stmt_part = sec_b[q36_m.start() :].strip()

    # Strip Directions from article_part
    m_dir = re.search(r"(?is)Directions?\s*:.*?(?:more\s+than\s+once\.|Answer\s+Sheet\s+2[^\n]*\n)", article_part)
    if m_dir:
        article_body = article_part[m_dir.end() :].strip()
    else:
        article_body = re.sub(r"(?im)^\s*Section\s*B\s*", "", article_part).strip()

    para_matches = list(re.finditer(r"(?m)^\s*(?:\[([A-P])\]|([A-P])\s*[\)\.])\s+", article_body))
    title = ""
    paragraphs: list[MatchingParagraph] = []
    if para_matches:
        title = " ".join(article_body[: para_matches[0].start()].split()).strip()
        seen_lbl: set[str] = set()
        for i, pm in enumerate(para_matches):
            lbl = pm.group(1) or pm.group(2)
            p_start = pm.end()
            p_end = para_matches[i + 1].start() if i + 1 < len(para_matches) else len(article_body)
            p_text = " ".join(article_body[p_start:p_end].split()).strip()
            if lbl not in seen_lbl and p_text:
                seen_lbl.add(lbl)
                paragraphs.append(MatchingParagraph(label=lbl, text=p_text))

    # Parse statements 36..45
    q_matches = list(re.finditer(r"(?m)^\s*(3[6-9]|4[0-5])\s*[\.\、\)]\s*", stmt_part))
    para_labels = [p.label for p in paragraphs] or [chr(65 + i) for i in range(12)]
    para_options = {lbl: f"Paragraph {lbl}" for lbl in para_labels}
    questions: list[QuestionItem] = []
    seen_q: set[int] = set()
    for i, qm in enumerate(q_matches):
        num = int(qm.group(1))
        if num in seen_q:
            continue
        seen_q.add(num)
        s_start = qm.end()
        s_end = q_matches[i + 1].start() if i + 1 < len(q_matches) else len(stmt_part)
        stmt = " ".join(stmt_part[s_start:s_end].split()).strip()
        if stmt:
            questions.append(
                QuestionItem(
                    number=num,
                    section="reading_matching",
                    prompt=stmt,
                    options=para_options,
                )
            )

    if not questions and not paragraphs:
        return None

    return ReadingMatchingSection(
        directions="Identify the paragraph from which the information in each statement is derived. Each paragraph may be chosen more than once.",
        title=title[:300],
        paragraphs=paragraphs,
        questions=questions,
    )


def _parse_careful(sec_c: str) -> Optional[ReadingCarefulSection]:
    p1_m = re.search(r"(?im)^\s*Passage\s*(?:One|1)\b", sec_c)
    p2_m = re.search(r"(?im)^\s*Passage\s*(?:Two|2)\b", sec_c)
    q46_m = re.search(r"(?m)^\s*46\s*[\.\、\)]\s*", sec_c)
    q51_m = re.search(r"(?m)^\s*51\s*[\.\、\)]\s*", sec_c)

    passages: list[CarefulPassage] = []
    questions: list[QuestionItem] = []

    if p1_m and q46_m and p1_m.start() < q46_m.start():
        p1_block_end = p2_m.start() if p2_m else len(sec_c)
        p1_text = sec_c[p1_m.end() : q46_m.start()].strip()
        p1_text = re.sub(r"(?im)^Questions?\s+46\s+to\s+50[^\n]*\n?", "", p1_text).strip()
        passages.append(CarefulPassage(id="p1", label="Passage One", text=p1_text[:6000]))
        questions.extend(parse_mc_questions(sec_c[q46_m.start() : p1_block_end], "reading_careful", 46, 50, passage_id="p1"))
    elif q46_m:
        p1_block_end = p2_m.start() if p2_m else (q51_m.start() if q51_m else len(sec_c))
        questions.extend(parse_mc_questions(sec_c[q46_m.start() : p1_block_end], "reading_careful", 46, 50, passage_id="p1"))

    if p2_m and q51_m and p2_m.start() < q51_m.start():
        p2_text = sec_c[p2_m.end() : q51_m.start()].strip()
        p2_text = re.sub(r"(?im)^Questions?\s+51\s+to\s+55[^\n]*\n?", "", p2_text).strip()
        passages.append(CarefulPassage(id="p2", label="Passage Two", text=p2_text[:6000]))
        questions.extend(parse_mc_questions(sec_c[q51_m.start() :], "reading_careful", 51, 55, passage_id="p2"))
    elif q51_m:
        questions.extend(parse_mc_questions(sec_c[q51_m.start() :], "reading_careful", 51, 55, passage_id="p2"))

    if not passages and not questions:
        return None
    return ReadingCarefulSection(
        directions="There are 2 passages in this section. Choose the best answer from the four choices marked A), B), C) and D).",
        passages=passages,
        questions=questions,
    )


def parse_full_question_paper(
    raw_text: str,
    paper_id: str,
    level: str,
    year: int,
    month: int,
    set_no: int,
    title: str,
    source_meta: SourceMeta,
) -> Paper:
    parts = _split_parts(raw_text)
    writing = parse_writing(parts.get("part1", ""))
    listening_qs = parse_mc_questions(parts.get("part2", ""), "listening", 1, 25)
    listening = (
        ListeningSection(
            directions="Listen to the recording and choose the best answer from A), B), C) and D).",
            questions=listening_qs,
            transcript_segments=[],
        )
        if listening_qs
        else None
    )
    banked, matching, careful = parse_reading_sections(parts.get("part3", ""))
    translation = parse_translation(parts.get("part4", ""))

    has_listening = bool(listening and len(listening.questions) >= 10)
    has_reading = bool((careful and len(careful.questions) >= 5) or (matching and len(matching.questions) >= 5))
    if has_listening and has_reading:
        coverage = "full_paper"
    elif has_listening and not has_reading:
        coverage = "listening_only"
    else:
        coverage = "partial"

    return Paper(
        id=paper_id,
        level=level,  # type: ignore[arg-type]
        year=year,
        month=month,
        set_no=set_no,
        title=title,
        coverage=coverage,  # type: ignore[arg-type]
        has_audio=False,
        has_transcript=False,
        audio_filename=None,
        source_meta=source_meta,
        writing=writing,
        listening=listening,
        reading_banked=banked,
        reading_matching=matching,
        reading_careful=careful,
        translation=translation,
    )


def _extract_quick_answer_grid(text: str) -> dict[int, str]:
    """Extract answers from tabular quick-answer keys like:
    1 2 3 4 5 ...
    C A A D B ...
    """
    answers: dict[int, str] = {}
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for i in range(len(lines) - 1):
        nums = re.findall(r"\b(\d{1,2})\b", lines[i])
        if len(nums) >= 4:
            int_nums = [int(x) for x in nums]
            if all(1 <= n <= 55 for n in int_nums) and int_nums == sorted(int_nums):
                letters = re.findall(r"\b([A-O])\b", lines[i + 1])
                if len(letters) == len(int_nums):
                    for n, ltr in zip(int_nums, letters):
                        answers[n] = ltr
    return answers


def _extract_inline_answers_and_explanations(text: str) -> tuple[dict[int, str], dict[int, str], dict[int, str]]:
    """Extract answers, spoken listening prompts, and explanation notes from analysis PDF text."""
    norm = _normalize_text(text)
    answers: dict[int, str] = {}
    explanations: dict[int, str] = {}
    prompts: dict[int, str] = {}

    # Pattern 1: "1. C" or "1. [C]" or "1. C)" or "26. [D]" or "26. D"
    for m in re.finditer(r"(?m)^\s*(\d{1,2})\s*[\.\、\)]\s*[\[\(【]?\s*([A-O])\s*[\]\)】]?(?:\s|$)", norm):
        num = int(m.group(1))
        if 1 <= num <= 55 and num not in answers:
            # Make sure it's not a question option "1. A) Some long sentence"
            rest = norm[m.end() : m.end() + 40].strip()
            if not re.match(r"^[a-z]{2,}", rest) and not rest.startswith(")"):
                answers[num] = m.group(2)

    # Pattern 2: Numbered question header followed by 【答案】X or 答案: X or 选X / 选项X为正确答案 / 故选项X正确
    q_blocks = list(re.finditer(r"(?m)^\s*(\d{1,2})\s*[\.\、]\s*([^\n]{5,180})", norm))
    for i, m in enumerate(q_blocks):
        num = int(m.group(1))
        if not (1 <= num <= 55):
            continue
        start = m.start()
        end = q_blocks[i + 1].start() if i + 1 < len(q_blocks) else min(len(norm), start + 1400)
        blk = norm[start:end]

        header_line = m.group(2).strip()
        if num <= 25 and re.search(r"[A-Za-z]{4,}", header_line) and "?" in header_line and num not in prompts:
            prompts[num] = header_line

        ans_m = re.search(
            r"(?:【\s*答案\s*】|答案\s*[:：]|正确答案(?:为|是)?|故\s*(?:选|答案为|选\s*项)|因此\s*(?:选|答案为)|由此可知[，,]?\s*(?:选\s*项)?|选\s*项)\s*[\[\(【]?\s*([A-O])\s*[\]\)】]?(?:\s*(?:为正确|正确|符合|当选|项))?",
            blk,
        )
        if ans_m:
            answers[num] = ans_m.group(1)
        else:
            # Also handle "选C" / "故选C" / "答案为C"
            ans_m2 = re.search(r"(?:故选|因此选|所以选|答案[为是]|应选|选)\s*([A-O])\b", blk)
            if ans_m2 and num not in answers:
                answers[num] = ans_m2.group(1)

        # Grab concise explanation snippet
        exp_m = re.search(r"(?:【\s*解析\s*】|解析\s*[:：]|解\s*析|详解\s*[:：]|答案详解)([\s\S]{15,500})", blk)
        if exp_m and num not in explanations:
            clean_exp = " ".join(exp_m.group(1).split())[:360]
            explanations[num] = clean_exp

    return answers, explanations, prompts


def _extract_transcript_segments(text: str, level: str) -> list[TranscriptSegment]:
    """Extract listening transcript segments (News Reports / Conversations / Passages / Recordings)."""
    norm = _normalize_text(text)
    # Narrow down to Part II Listening section if present
    p2_m = re.search(r"(?im)Part\s*II\b[^\n]*Listening", norm)
    p3_m = re.search(r"(?im)Part\s*III\b[^\n]*Reading", norm)
    if p2_m:
        start = p2_m.start()
        end = p3_m.start() if p3_m and p3_m.start() > start else len(norm)
        listening_txt = norm[start:end]
    else:
        listening_txt = norm[: min(len(norm), 25000)]

    seg_pat = re.compile(
        r"(?im)^\s*((?:News\s+Report|Conversation|Passage|Recording)\s+(?:One|Two|Three|Four|1|2|3|4))\b[^\n]*"
    )
    matches = list(seg_pat.finditer(listening_txt))
    if not matches:
        return []

    # Default CET4/CET6 question ranges for standard segment order
    cet4_ranges = [[1, 2], [3, 4], [5, 6, 7], [8, 9, 10, 11], [12, 13, 14, 15], [16, 17, 18], [19, 20, 21], [22, 23, 24, 25]]
    cet6_ranges = [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11], [12, 13, 14, 15], [16, 17, 18], [19, 20, 21], [22, 23, 24, 25]]
    default_ranges = cet6_ranges if level == "CET6" else cet4_ranges

    segments: list[TranscriptSegment] = []
    for idx, m in enumerate(matches):
        label = " ".join(m.group(1).split())
        s_start = m.end()
        s_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(listening_txt)
        raw_blk = listening_txt[s_start:s_end].strip()

        # Cut before question explanation block if present ("Questions X to Y" or "答案详解" or "未听先知")
        q_nums: list[int] = []
        qm = re.search(r"Questions?\s+(\d{1,2})\s+(?:and|to)\s+(\d{1,2})", raw_blk, re.I)
        if qm:
            q_a, q_b = int(qm.group(1)), int(qm.group(2))
            if 1 <= q_a <= q_b <= 25:
                q_nums = list(range(q_a, q_b + 1))

        # Split transcript text from detailed Q&A explanations
        transcript_blk = re.split(
            r"(?im)^\s*(?:Questions?\s+\d+|未听先知|答案详解|【\s*答案\s*】|1\.\s*What|5\.\s*What|8\.\s*What|9\.\s*What|12\.\s*What|16\.\s*What|19\.\s*What|22\.\s*What)",
            raw_blk,
        )[0].strip()

        # Separate English lines and Chinese translation lines
        en_lines: list[str] = []
        cn_lines: list[str] = []
        for ln in transcript_blk.splitlines():
            s = ln.strip()
            if not s:
                continue
            en_chars = len(re.findall(r"[A-Za-z]", s))
            cn_chars = len(re.findall(r"[\u4e00-\u9fff]", s))
            if en_chars >= cn_chars and en_chars >= 6:
                en_lines.append(s)
            elif cn_chars >= 6 and en_chars < cn_chars:
                cn_lines.append(s)

        en_text = "\n".join(en_lines).strip()
        cn_text = "\n".join(cn_lines).strip()
        if len(en_text) < 60:
            continue

        # Detect evidence quote from inline (N) or [N] markers
        if not q_nums:
            inline_nums = sorted({int(x) for x in re.findall(r"[\(\[](\d{1,2})[\)\]]", en_text) if 1 <= int(x) <= 25})
            if inline_nums:
                q_nums = inline_nums
            elif idx < len(default_ranges):
                q_nums = default_ranges[idx]

        ev_quote = None
        ev_m = re.search(r"[\(\[]\d{1,2}[\)\]]\s*([^.!?\n]{15,200}[.!?]?)", en_text)
        if ev_m:
            ev_quote = ev_m.group(1).strip()

        speaker = "M / W" if "Conversation" in label else ("Reporter" if "News" in label else "Speaker")
        segments.append(
            TranscriptSegment(
                id=f"seg-{len(segments) + 1}",
                label=label,
                speaker=speaker,
                text=en_text[:6000],
                translation=cn_text[:4000],
                question_numbers=q_nums,
                evidence_quote=ev_quote,
            )
        )

    return segments


def parse_answer_analysis_text(raw_text: str, level: str) -> dict:
    """Parse answers, explanations, listening prompts, transcripts, writing/translation keys."""
    norm = _normalize_text(raw_text)
    answers = _extract_quick_answer_grid(norm)
    inline_ans, explanations, prompts = _extract_inline_answers_and_explanations(norm)
    for k, v in inline_ans.items():
        answers.setdefault(k, v)

    segments = _extract_transcript_segments(norm, level)

    # Extract per-question evidence quotes from transcript segments
    evidence_by_q: dict[int, str] = {}
    for seg in segments:
        for qn in seg.question_numbers:
            m = re.search(rf"[\(\[]{qn}[\)\]]\s*([^.!?\n]{{15,220}}[.!?]?)", seg.text)
            if m:
                evidence_by_q[qn] = m.group(1).strip()

    # Extract sample essay and reference translation
    writing_sample = ""
    ws_m = re.search(
        r"(?:参考范文|高分范文)\s*[:：]?\s*\n([\s\S]{120,2200}?)(?=\n(?:Part\s*II|全文翻译|译文|加分|亮点|范文译文))",
        norm,
    )
    if ws_m:
        writing_sample = ws_m.group(1).strip()

    trans_ref = ""
    tr_m = re.search(
        r"(?:参考译文|范文译文)\s*[:：]?\s*\n([\s\S]{80,2200}?)(?=\n(?:难点|译点|解析|词句|$))",
        norm,
    )
    if tr_m:
        trans_ref = tr_m.group(1).strip()

    return {
        "answers": answers,
        "explanations": explanations,
        "prompts": prompts,
        "transcript_segments": segments,
        "evidence_by_q": evidence_by_q,
        "writing_sample": writing_sample,
        "translation_reference": trans_ref,
    }


def merge_paper_with_analysis(paper: Paper, analysis: dict) -> Paper:
    answers: dict[int, str] = analysis.get("answers", {})
    explanations: dict[int, str] = analysis.get("explanations", {})
    prompts: dict[int, str] = analysis.get("prompts", {})
    segments: list[TranscriptSegment] = analysis.get("transcript_segments", [])
    evidence_by_q: dict[int, str] = analysis.get("evidence_by_q", {})

    q_to_seg: dict[int, str] = {}
    for seg in segments:
        for qn in seg.question_numbers:
            q_to_seg.setdefault(qn, seg.id)

    if paper.listening:
        if segments and not paper.listening.transcript_segments:
            paper.listening.transcript_segments = segments
        for q in paper.listening.questions:
            if not q.answer and q.number in answers:
                q.answer = answers[q.number]
            if (not q.prompt or q.prompt.startswith("Question ")) and q.number in prompts:
                q.prompt = prompts[q.number]
            if not q.explanation and q.number in explanations:
                q.explanation = explanations[q.number]
            if not q.transcript_segment_id and q.number in q_to_seg:
                q.transcript_segment_id = q_to_seg[q.number]
            if not q.evidence_quote and q.number in evidence_by_q:
                q.evidence_quote = evidence_by_q[q.number]

    for sec in (paper.reading_banked, paper.reading_matching, paper.reading_careful):
        if not sec:
            continue
        for q in sec.questions:
            if not q.answer and q.number in answers:
                q.answer = answers[q.number]
            if not q.explanation and q.number in explanations:
                q.explanation = explanations[q.number]

    if paper.writing and not paper.writing.sample_essay and analysis.get("writing_sample"):
        paper.writing.sample_essay = analysis["writing_sample"]
    if paper.translation and not paper.translation.reference_translation and analysis.get("translation_reference"):
        paper.translation.reference_translation = analysis["translation_reference"]

    paper.has_transcript = bool(paper.listening and len(paper.listening.transcript_segments) > 0)
    return paper
