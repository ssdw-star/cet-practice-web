"""Comprehensive pytest suite for cet-practice-web backend.

Uses isolated CET_DATA_DIR with the committed synthetic fixtures (`sample_cet4.json` + `sample_cet4.wav`)
so automated tests never touch real personal exam data.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import FIXTURES_DIR, get_local_cet4_root, get_local_lecture_root
from backend.ingest.import_local import run_local_import
from backend.ingest.parser_utils import (
    merge_paper_with_analysis,
    parse_answer_analysis_text,
    parse_full_question_paper,
)
from backend.ingest.report import generate_reports
from backend.main import app
from backend.schemas import Paper, SourceMeta
from backend.scoring import grade_paper_attempt


WIN_DRIVE_RE = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:(?:\\|/(?!/))")


@pytest.fixture()
def test_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    data_dir = tmp_path / "data"
    papers_dir = data_dir / "papers"
    audio_dir = data_dir / "audio"
    papers_dir.mkdir(parents=True)
    audio_dir.mkdir(parents=True)

    shutil.copy(FIXTURES_DIR / "sample_cet4.json", papers_dir / "fixture-cet4-2025-06-1.json")
    shutil.copy(FIXTURES_DIR / "sample_cet4.wav", audio_dir / "sample_cet4.wav")

    # Add a minimal CET-6 fixture paper with NO standard answers (ungradable test fixture)
    cet6_data = json.loads((FIXTURES_DIR / "sample_cet4.json").read_text(encoding="utf-8"))
    cet6_data["id"] = "fixture-cet6-2024-12-1"
    cet6_data["level"] = "CET6"
    cet6_data["year"] = 2024
    cet6_data["month"] = 12
    cet6_data["title"] = "CET-6 Synthetic Fixture Paper (Ungradable Keys)"
    cet6_data["coverage"] = "listening_only"
    cet6_data["reading_banked"] = None
    cet6_data["reading_matching"] = None
    cet6_data["reading_careful"] = None
    for q in cet6_data["listening"]["questions"]:
        q["answer"] = ""
    (papers_dir / "fixture-cet6-2024-12-1.json").write_text(
        json.dumps(cet6_data, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Write a synthetic import_report.json containing Windows drive paths to test API path redaction
    (data_dir / "import_report.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-12-10T12:00:00+08:00",
                "usage_notice": "仅限本机个人学习自用。",
                "alignment_notice": "音频与原文逐句时间轴一致性尚未人工逐条核验。",
                "summary": {"total_papers": 2, "with_audio_and_transcript": 2},
                "sources": [
                    {
                        "name": "Local Source",
                        "source_type": "local",
                        "location": r"C:\Users\SecretUser\Desktop\CET4",
                        "imported_papers": 1,
                        "notes": "read only",
                    }
                ],
                "skipped": [{"path": r"D:\PrivateFolder\scan.pdf", "reason": "scanned"}],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("CET_DATA_DIR", str(data_dir))
    monkeypatch.delenv("CET_LAN_MODE", raising=False)
    monkeypatch.delenv("CET_ACCESS_TOKEN", raising=False)
    monkeypatch.delenv("CET_CORS_ORIGINS", raising=False)
    with TestClient(app) as client:
        yield client


def test_fixture_schema_valid():
    raw = json.loads((FIXTURES_DIR / "sample_cet4.json").read_text(encoding="utf-8"))
    paper = Paper(**raw)
    assert paper.level == "CET4"
    assert paper.coverage == "full_paper"
    assert paper.has_audio is True
    assert paper.has_transcript is True
    assert len(paper.all_objective_questions()) == 8
    assert paper.listening and len(paper.listening.transcript_segments) == 2


def test_parser_pipeline_end_to_end():
    sample_q = """
    Part I Writing (30 minutes)
    Directions: Write an essay on campus reading habits.

    Part II Listening Comprehension (25 minutes)
    Section A
    1. A) Go to the library.
    B) Visit a museum.
    C) Stay at home.
    D) Attend a concert.
    2. A) Because it rained.
    B) Because it closed early.
    C) Because she was busy.
    D) Because tickets sold out.

    Part III Reading Comprehension (40 minutes)
    Section C
    Passage One
    Researchers studied how quiet study rooms improve student focus across five universities.
    46. What did the researchers investigate?
    A) Campus food quality.
    B) Quiet study rooms and student focus.
    C) Dormitory energy costs.
    D) Sports attendance.

    Part IV Translation (30 minutes)
    Directions: Translate the following Chinese into English.
    近年来，越来越多大学生养成精听英语新闻的习惯。
    """
    sample_ans = """
    Part II Listening Comprehension
    Section A
    News Report One
    (1) Students gathered at the central library for a weekend reading marathon. (2) However, the hall closed early due to a power check.
    Questions 1 and 2 are based on the news report you have just heard.
    1. Where did the students gather?
    【答案】A
    【解析】新闻开头明确提到学生在中心图书馆集合。
    2. Why did the event stop?
    【答案】B
    【解析】后文提到因为电路检修提前关闭。
    Part III Reading Comprehension
    46. 【答案】B
    【解析】首句点明研究主题是安静自习室与专注力。
    """
    paper = parse_full_question_paper(
        raw_text=sample_q,
        paper_id="test-parse-1",
        level="CET4",
        year=2024,
        month=6,
        set_no=1,
        title="Test Parse Paper",
        source_meta=SourceMeta(source_type="fixture", source_ref="unit-test"),
    )
    analysis = parse_answer_analysis_text(sample_ans, "CET4")
    merged = merge_paper_with_analysis(paper, analysis)

    assert merged.listening is not None
    assert len(merged.listening.questions) == 2
    assert merged.listening.questions[0].answer == "A"
    assert merged.listening.questions[1].answer == "B"
    assert merged.has_transcript is True
    assert len(merged.listening.transcript_segments) == 1
    assert merged.listening.questions[0].transcript_segment_id == "seg-1"
    assert merged.listening.questions[0].evidence_quote is not None
    assert merged.reading_careful is not None
    assert merged.reading_careful.questions[0].answer == "B"


def test_scoring_honest_objective_and_ungradable():
    paper = Paper(**json.loads((FIXTURES_DIR / "sample_cet4.json").read_text(encoding="utf-8")))
    perfect_answers = {str(q.number): q.answer for q in paper.all_objective_questions()}
    res_perfect = grade_paper_attempt(
        paper,
        perfect_answers,
        writing_text="A" * 120,
        translation_text="B" * 80,
    )
    assert res_perfect["correct_count"] == 8
    assert res_perfect["gradable_total"] == 8
    assert res_perfect["answered_gradable_count"] == 8
    assert res_perfect["unanswered_gradable_count"] == 0
    assert res_perfect["ungradable_total"] == 0
    assert res_perfect["writing_translation_evaluated"] is False
    assert res_perfect["estimated_subjective"] is None
    assert res_perfect["accuracy"] == 1.0
    assert res_perfect["estimated_710"] == 497

    # Blank submission must return estimated_710 = None and zero fake subjective points
    res_blank = grade_paper_attempt(paper, {})
    assert res_blank["answered_gradable_count"] == 0
    assert res_blank["unanswered_gradable_count"] == 8
    assert res_blank["writing_translation_evaluated"] is False
    assert res_blank["estimated_subjective"] is None
    assert res_blank["estimated_710"] is None

    # Ungradable-only paper must return estimated_710 = None
    ungradable_paper = paper.model_copy(deep=True)
    for q in ungradable_paper.all_objective_questions():
        q.answer = ""
    res_ungradable = grade_paper_attempt(ungradable_paper, {"1": "A", "2": "B"})
    assert res_ungradable["gradable_total"] == 0
    assert res_ungradable["ungradable_total"] == 8
    assert res_ungradable["answered_gradable_count"] == 0
    assert res_ungradable["writing_translation_evaluated"] is False
    assert res_ungradable["estimated_subjective"] is None
    assert res_ungradable["estimated_710"] is None


def test_cors_non_wildcard_and_path_sanitization(test_client: TestClient):
    # Allowed local loopback origin gets echoed (never wildcard '*')
    r_ok = test_client.get("/api/health", headers={"Origin": "http://127.0.0.1:8000"})
    assert r_ok.status_code == 200
    assert r_ok.headers.get("access-control-allow-origin") == "http://127.0.0.1:8000"
    assert r_ok.headers.get("access-control-allow-origin") != "*"

    # Foreign / malicious origin must NOT be allowed
    r_evil = test_client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert r_evil.status_code == 200
    assert "access-control-allow-origin" not in r_evil.headers

    # /api/health and /api/stats must NOT leak data_dir or Windows drive paths (C:\ / D:\)
    health_body = r_ok.json()
    assert "data_dir" not in health_body
    assert not WIN_DRIVE_RE.search(json.dumps(health_body, ensure_ascii=False))

    r_stats = test_client.get("/api/stats")
    assert r_stats.status_code == 200
    stats_body = r_stats.json()
    assert "data_dir" not in stats_body
    assert not WIN_DRIVE_RE.search(json.dumps(stats_body, ensure_ascii=False))
    assert stats_body["library"]["with_audio_and_transcript"] == 2
    assert "questions_with_answers" in stats_body["library"]
    assert "total_objective_questions" in stats_body["library"]


def test_lan_mode_pin_auth_flow(test_client: TestClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CET_LAN_MODE", "1")
    monkeypatch.setenv("CET_ACCESS_TOKEN", "739204")

    # Public minimal health and auth status work without credentials
    r_health = test_client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"
    assert r_health.json()["lan_auth_required"] is True
    assert r_health.json()["authenticated"] is False
    assert "paper_count" not in r_health.json()

    r_st = test_client.get("/api/auth/status")
    assert r_st.status_code == 200
    assert r_st.json() == {"lan_auth_required": True, "authenticated": False}

    # Protected APIs return 401 when unauthenticated
    assert test_client.get("/api/papers").status_code == 401
    assert test_client.get("/api/stats").status_code == 401
    assert test_client.get("/api/audio/fixture-cet4-2025-06-1").status_code == 401

    # Wrong PIN returns 401
    assert test_client.post("/api/auth/unlock", json={"pin": "000000"}).status_code == 401

    # Valid PIN unlocks and sets HttpOnly + SameSite=Strict session cookie
    r_unlock = test_client.post("/api/auth/unlock", json={"pin": "739204"})
    assert r_unlock.status_code == 200
    set_cookie = r_unlock.headers.get("set-cookie", "")
    assert "cet_session=" in set_cookie
    assert "httponly" in set_cookie.lower()
    assert "samesite=strict" in set_cookie.lower()

    # Subsequent calls succeed using session cookie
    assert test_client.get("/api/papers").status_code == 200
    assert test_client.get("/api/stats").status_code == 200
    r_aud = test_client.get(
        "/api/audio/fixture-cet4-2025-06-1",
        headers={"Range": "bytes=0-1023"},
    )
    assert r_aud.status_code == 206

    # Logout revokes cookie; header token still works
    test_client.post("/api/auth/logout")
    assert test_client.get("/api/papers").status_code == 401
    assert test_client.get("/api/papers", headers={"X-CET-Token": "739204"}).status_code == 200
    assert test_client.get("/api/papers", headers={"Authorization": "Bearer 739204"}).status_code == 200


def test_health_and_paper_filtering(test_client: TestClient):
    r = test_client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["paper_count"] == 2
    assert body["cet4_count"] == 1
    assert body["cet6_count"] == 1

    r_cet6 = test_client.get("/api/papers", params={"level": "CET6"})
    assert r_cet6.status_code == 200
    items = r_cet6.json()
    assert len(items) == 1
    assert items[0]["id"] == "fixture-cet6-2024-12-1"

    r_detail = test_client.get("/api/papers/fixture-cet4-2025-06-1")
    assert r_detail.status_code == 200
    assert r_detail.json()["has_audio"] is True


def test_audio_http_range_206(test_client: TestClient):
    wav_size = (FIXTURES_DIR / "sample_cet4.wav").stat().st_size

    r_part = test_client.get(
        "/api/audio/fixture-cet4-2025-06-1",
        headers={"Range": "bytes=0-1023"},
    )
    assert r_part.status_code == 206
    assert r_part.headers["accept-ranges"] == "bytes"
    assert r_part.headers["content-range"] == f"bytes 0-1023/{wav_size}"
    assert r_part.headers["content-length"] == "1024"
    assert "audio/wav" in r_part.headers["content-type"]
    assert len(r_part.content) == 1024
    assert r_part.content[:4] == b"RIFF"

    r_tail = test_client.get(
        "/api/audio/fixture-cet4-2025-06-1",
        headers={"Range": "bytes=1024-"},
    )
    assert r_tail.status_code == 206
    assert r_tail.headers["content-range"] == f"bytes 1024-{wav_size - 1}/{wav_size}"
    assert len(r_tail.content) == wav_size - 1024

    r_oob = test_client.get(
        "/api/audio/fixture-cet4-2025-06-1",
        headers={"Range": f"bytes={wav_size + 100}-{wav_size + 200}"},
    )
    assert r_oob.status_code == 416

    r_full = test_client.get("/api/audio/fixture-cet4-2025-06-1")
    assert r_full.status_code == 200
    assert r_full.headers["accept-ranges"] == "bytes"
    assert len(r_full.content) == wav_size


def test_attempts_ungradable_and_crud(test_client: TestClient):
    # Submitting an attempt on an ungradable paper returns estimated_710=None and writing_translation_evaluated=False
    r_un = test_client.post(
        "/api/attempts",
        json={
            "paper_id": "fixture-cet6-2024-12-1",
            "mode": "practice",
            "duration_sec": 30,
            "answers": {"1": "A", "2": "B"},
        },
    )
    assert r_un.status_code == 200
    un_att = r_un.json()
    assert un_att["gradable_total"] == 0
    assert un_att["ungradable_total"] == 3
    assert un_att["answered_gradable_count"] == 0
    assert un_att["writing_translation_evaluated"] is False
    assert un_att["estimated_subjective"] is None
    assert un_att["estimated_710"] is None

    # Submit an attempt with 2 wrong answers (Q2 and Q46) on gradable paper
    submit_payload = {
        "paper_id": "fixture-cet4-2025-06-1",
        "mode": "exam",
        "duration_sec": 620,
        "answers": {
            "1": "A",
            "2": "C",  # wrong (correct: B)
            "16": "B",
            "26": "A",
            "27": "B",
            "36": "B",
            "46": "D",  # wrong (correct: B)
            "47": "A",
        },
        "writing_text": "Library spaces are vital for students.",
        "translation_text": "In recent years students practice listening.",
    }
    r = test_client.post("/api/attempts", json=submit_payload)
    assert r.status_code == 200
    att = r.json()
    assert att["correct_count"] == 6
    assert att["gradable_total"] == 8
    assert att["answered_gradable_count"] == 8
    assert att["writing_translation_evaluated"] is False
    assert att["estimated_subjective"] is None
    assert att["accuracy"] == 0.75
    assert 300 <= att["estimated_710"] <= 497

    # Verify attempts list
    r_list = test_client.get("/api/attempts")
    assert r_list.status_code == 200
    assert len(r_list.json()) == 2

    # Verify mistakes were auto-recorded (only for gradable wrong questions)
    r_m = test_client.get("/api/mistakes")
    assert r_m.status_code == 200
    mistakes = r_m.json()
    assert len(mistakes) == 2
    assert {m["question_number"] for m in mistakes} == {2, 46}

    m_id = mistakes[0]["id"]
    r_patch = test_client.patch(
        f"/api/mistakes/{m_id}",
        json={"reason_tag": "没听清", "note": "注意 campus mobile portal 连读", "mastered": True},
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["reason_tag"] == "没听清"
    assert r_patch.json()["mastered"] is True

    r_unm = test_client.get("/api/mistakes", params={"mastered": False})
    assert r_unm.status_code == 200
    assert len(r_unm.json()) == 1

    # Vocab CRUD
    r_v = test_client.post(
        "/api/vocab",
        json={
            "word": "consolidation",
            "context_sentence": "strengthens long-term memory consolidation",
            "paper_id": "fixture-cet4-2025-06-1",
            "paper_title": "CET-4 Synthetic Fixture Paper",
            "question_number": 16,
            "meaning_note": "n. 巩固，加强",
        },
    )
    assert r_v.status_code == 200
    v_id = r_v.json()["id"]

    r_vlist = test_client.get("/api/vocab", params={"q": "consolid"})
    assert r_vlist.status_code == 200
    assert len(r_vlist.json()) == 1

    r_st = test_client.get("/api/stats")
    assert r_st.status_code == 200
    st = r_st.json()
    assert st["total_attempts"] == 2
    assert st["completed_papers"] == 2
    assert st["unmastered_mistakes"] == 1
    assert st["vocab_count"] == 1

    assert test_client.delete(f"/api/vocab/{v_id}").status_code == 200
    assert test_client.delete(f"/api/mistakes/{m_id}").status_code == 200


def test_sources_markdown_and_json_path_sanitization(
    test_client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    data_dir = tmp_path / "data"
    # Overwrite import_report.json & DATA_SOURCES.md with tricky Windows paths
    # containing spaces, Chinese characters, parentheses, fragments, and Markdown inline code.
    report_payload = {
        "generated_at": "2026-12-10T12:00:00+08:00",
        "usage_notice": "仅限本地个人学习自用。",
        "alignment_notice": "音频与原文按套卷与分段匹配。",
        "summary": {"total_papers": 2, "skipped_count": 3},
        "sources": [
            {
                "name": "本地四级真题目录",
                "source_type": "local",
                "location": r"C:\Users\TestUser\Desktop\296-CET4",
                "imported_papers": 1,
                "notes": r"来源目录：C:\Users\TestUser\Desktop\296-CET4\2015年真题 (1).pdf",
            },
            {
                "name": "本地四六级听力讲义目录",
                "source_type": "local",
                "location": r"D:\2024资料 (1)\六级",
                "imported_papers": 1,
                "notes": r"参考 D:\2024资料 (1)\六级\第1套.pdf（扫描件）",
            },
        ],
        "skipped": [
            {
                "path": r"C:\Users\TestUser\Desktop\296-CET4\2015年真题 (1).pdf",
                "reason": "扫描版 PDF",
            },
            {
                "path": r"D:\2024资料 (1)\六级\第1套.pdf",
                "reason": "扫描版解析 PDF",
            },
            {
                "path": r"C:\Users\TestUser\My Docs\2024 讲义 (可编辑).docx#第1套",
                "reason": "题目数不足",
            },
        ],
    }
    (data_dir / "import_report.json").write_text(
        json.dumps(report_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md_content = "\n".join(
        [
            "# DATA_SOURCES",
            "",
            "| 来源名称 | 类型 | 路径 | 导入套数 | 说明 |",
            "| --- | --- | --- | ---: | --- |",
            r"| 本地四级真题目录 | `local` | `C:\Users\TestUser\Desktop\296-CET4\2015年真题 (1).pdf` | 1 | 只读 |",
            r"| 本地四六级听力讲义目录 | `local` | `D:\2024资料 (1)\六级\第1套.pdf` | 1 | 只读 |",
            r"| GitHub 开源仓库 | `public_web` | `https://github.com/wamich/english-exem-md` | 1 | 公开 |",
            "",
            "## 跳过文件与原因",
            r"- `C:\Users\TestUser\Desktop\296-CET4\2015年真题 (1).pdf` — 扫描版 PDF",
            r"- D:\2024资料 (1)\六级\第1套.pdf — 纯图 PDF",
            r"- 参考 C:/Users/TestUser/Desktop/296-CET4/2016年真题 (2).pdf 与 `C:\Users\TestUser\Desktop`",
        ]
    )
    (data_dir / "DATA_SOURCES.md").write_text(md_content, encoding="utf-8")

    # Configure one env root to also verify dynamic env-root aliasing doesn't break other paths
    monkeypatch.setenv("CET_LOCAL_CET4_DIR", r"C:\Users\TestUser\Desktop\296-CET4")
    monkeypatch.delenv("CET_LOCAL_LECTURE_DIR", raising=False)

    r_sources = test_client.get("/api/sources")
    assert r_sources.status_code == 200
    body = r_sources.json()
    dumped = json.dumps(body, ensure_ascii=False)
    markdown = body["markdown"]

    assert not WIN_DRIVE_RE.search(dumped)
    for forbidden in ("C:\\", "D:\\", "C:/", "D:/", "Users", "TestUser", "localocal://"):
        assert forbidden not in dumped, f"Leaked forbidden token {forbidden!r} in /api/sources"
        assert forbidden not in markdown, f"Leaked forbidden token {forbidden!r} in markdown"

    assert "local://cet4-source" in dumped
    assert "local://六级/第1套.pdf" in markdown
    assert "`local://cet4-source/2015年真题 (1).pdf`" in markdown
    assert "`local://Desktop`" in markdown
    assert "`https://github.com/wamich/english-exem-md`" in markdown


def test_import_local_graceful_skip_when_env_unset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    data_dir = tmp_path / "data"
    monkeypatch.setenv("CET_DATA_DIR", str(data_dir))
    monkeypatch.delenv("CET_LOCAL_CET4_DIR", raising=False)
    monkeypatch.delenv("CET_LOCAL_LECTURE_DIR", raising=False)

    assert get_local_cet4_root() is None
    assert get_local_lecture_root() is None

    local_res = run_local_import()
    assert local_res["local_cet4"]["imported_ids"] == []
    assert local_res["local_listening"]["imported_ids"] == []
    assert len(local_res["local_cet4"]["skipped"]) == 1
    assert "CET_LOCAL_CET4_DIR" in local_res["local_cet4"]["skipped"][0]["reason"]
    assert len(local_res["local_listening"]["skipped"]) == 1
    assert "CET_LOCAL_LECTURE_DIR" in local_res["local_listening"]["skipped"][0]["reason"]

    rep = generate_reports(
        local_res,
        {"wamich_imported_ids": [], "cet46_resources_imported_ids": [], "skipped": []},
    )
    assert rep["summary"]["skipped_count"] == 2
    assert (data_dir / "import_report.json").exists()
    assert (data_dir / "DATA_SOURCES.md").exists()
    md_text = (data_dir / "DATA_SOURCES.md").read_text(encoding="utf-8")
    assert not WIN_DRIVE_RE.search(md_text)
    assert "CET_LOCAL_CET4_DIR" in md_text
    assert "CET_LOCAL_LECTURE_DIR" in md_text
