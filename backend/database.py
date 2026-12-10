"""SQLite persistence layer for attempts, mistakes, and vocabulary notebook."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from backend.config import get_db_path
from backend.schemas import (
    AttemptRecord,
    MistakeRecord,
    Paper,
    QuestionGradeResult,
    SectionBreakdown,
    VocabRecord,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def get_connection() -> sqlite3.Connection:
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, col_def: str) -> None:
    cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}")


def init_db() -> None:
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS attempts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                paper_id TEXT NOT NULL,
                paper_title TEXT NOT NULL,
                level TEXT NOT NULL,
                mode TEXT NOT NULL,
                submitted_at TEXT NOT NULL,
                duration_sec INTEGER NOT NULL DEFAULT 0,
                correct_count INTEGER NOT NULL DEFAULT 0,
                total_count INTEGER NOT NULL DEFAULT 0,
                gradable_total INTEGER NOT NULL DEFAULT 0,
                ungradable_total INTEGER NOT NULL DEFAULT 0,
                answered_gradable_count INTEGER NOT NULL DEFAULT 0,
                unanswered_gradable_count INTEGER NOT NULL DEFAULT 0,
                writing_translation_evaluated INTEGER NOT NULL DEFAULT 0,
                accuracy REAL,
                objective_score REAL NOT NULL DEFAULT 0.0,
                objective_max_score REAL NOT NULL DEFAULT 0.0,
                estimated_710 INTEGER,
                estimated_listening REAL NOT NULL DEFAULT 0.0,
                estimated_reading REAL NOT NULL DEFAULT 0.0,
                estimated_subjective REAL,
                score_note TEXT NOT NULL DEFAULT '',
                section_breakdown_json TEXT NOT NULL DEFAULT '{}',
                answers_json TEXT NOT NULL DEFAULT '{}',
                results_json TEXT NOT NULL DEFAULT '[]',
                writing_text TEXT NOT NULL DEFAULT '',
                translation_text TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS mistakes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                paper_id TEXT NOT NULL,
                paper_title TEXT NOT NULL,
                level TEXT NOT NULL,
                question_number INTEGER NOT NULL,
                section TEXT NOT NULL,
                prompt TEXT NOT NULL DEFAULT '',
                options_json TEXT NOT NULL DEFAULT '{}',
                user_answer TEXT NOT NULL DEFAULT '',
                correct_answer TEXT NOT NULL DEFAULT '',
                explanation TEXT NOT NULL DEFAULT '',
                evidence_quote TEXT,
                reason_tag TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                mastered INTEGER NOT NULL DEFAULT 0,
                wrong_count INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(paper_id, question_number)
            );

            CREATE TABLE IF NOT EXISTS vocab (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                word TEXT NOT NULL,
                context_sentence TEXT NOT NULL DEFAULT '',
                paper_id TEXT NOT NULL DEFAULT '',
                paper_title TEXT NOT NULL DEFAULT '',
                question_number INTEGER,
                meaning_note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_attempts_paper_id ON attempts(paper_id);
            CREATE INDEX IF NOT EXISTS idx_mistakes_level ON mistakes(level);
            CREATE INDEX IF NOT EXISTS idx_mistakes_mastered ON mistakes(mastered);
            CREATE INDEX IF NOT EXISTS idx_vocab_word ON vocab(word);
            """
        )
        # Safe migrations for pre-existing local SQLite databases
        _ensure_column(conn, "attempts", "gradable_total", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "attempts", "ungradable_total", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "attempts", "answered_gradable_count", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "attempts", "unanswered_gradable_count", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "attempts", "writing_translation_evaluated", "INTEGER NOT NULL DEFAULT 0")
        _ensure_column(conn, "attempts", "objective_max_score", "REAL NOT NULL DEFAULT 0.0")
        _ensure_column(conn, "attempts", "score_note", "TEXT NOT NULL DEFAULT ''")


def _row_to_attempt(row: sqlite3.Row) -> AttemptRecord:
    keys = set(row.keys())
    raw_breakdown = json.loads(row["section_breakdown_json"] or "{}")
    breakdown = {k: SectionBreakdown(**v) for k, v in raw_breakdown.items()}
    raw_results = json.loads(row["results_json"] or "[]")
    results = [QuestionGradeResult(**r) for r in raw_results]
    return AttemptRecord(
        id=row["id"],
        paper_id=row["paper_id"],
        paper_title=row["paper_title"],
        level=row["level"],
        mode=row["mode"],
        submitted_at=row["submitted_at"],
        duration_sec=row["duration_sec"],
        correct_count=row["correct_count"],
        total_count=row["total_count"],
        gradable_total=row["gradable_total"] if "gradable_total" in keys else row["total_count"],
        ungradable_total=row["ungradable_total"] if "ungradable_total" in keys else 0,
        answered_gradable_count=row["answered_gradable_count"] if "answered_gradable_count" in keys else 0,
        unanswered_gradable_count=row["unanswered_gradable_count"] if "unanswered_gradable_count" in keys else 0,
        writing_translation_evaluated=bool(row["writing_translation_evaluated"])
        if "writing_translation_evaluated" in keys
        else False,
        accuracy=row["accuracy"],
        objective_score=row["objective_score"],
        objective_max_score=row["objective_max_score"] if "objective_max_score" in keys else 0.0,
        estimated_710=row["estimated_710"],
        estimated_listening=row["estimated_listening"],
        estimated_reading=row["estimated_reading"],
        estimated_subjective=row["estimated_subjective"],
        score_note=row["score_note"] if "score_note" in keys else "",
        section_breakdown=breakdown,
        answers=json.loads(row["answers_json"] or "{}"),
        results=results,
        writing_text=row["writing_text"] or "",
        translation_text=row["translation_text"] or "",
    )


def save_attempt_and_mistakes(
    paper: Paper,
    mode: str,
    duration_sec: int,
    answers: dict[str, str],
    writing_text: str,
    translation_text: str,
    graded: dict,
) -> AttemptRecord:
    now = _now_iso()
    breakdown_dict = {k: v.model_dump() for k, v in graded["section_breakdown"].items()}
    results_list = [r.model_dump() for r in graded["results"]]
    question_map = {q.number: q for q in paper.all_objective_questions()}

    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO attempts (
                paper_id, paper_title, level, mode, submitted_at, duration_sec,
                correct_count, total_count, gradable_total, ungradable_total,
                answered_gradable_count, unanswered_gradable_count,
                writing_translation_evaluated, accuracy, objective_score, objective_max_score,
                estimated_710, estimated_listening, estimated_reading, estimated_subjective,
                score_note, section_breakdown_json, answers_json, results_json,
                writing_text, translation_text
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                paper.id,
                paper.title,
                paper.level,
                mode,
                now,
                duration_sec,
                graded["correct_count"],
                graded["total_count"],
                graded["gradable_total"],
                graded["ungradable_total"],
                graded["answered_gradable_count"],
                graded["unanswered_gradable_count"],
                1 if graded["writing_translation_evaluated"] else 0,
                graded["accuracy"],
                graded["objective_score"],
                graded["objective_max_score"],
                graded["estimated_710"],
                graded["estimated_listening"],
                graded["estimated_reading"],
                graded["estimated_subjective"],
                graded["score_note"],
                json.dumps(breakdown_dict, ensure_ascii=False),
                json.dumps(answers, ensure_ascii=False),
                json.dumps(results_list, ensure_ascii=False),
                writing_text,
                translation_text,
            ),
        )
        attempt_id = cur.lastrowid

        for r in graded["results"]:
            if not r.gradable:
                continue
            if not r.is_correct:
                q = question_map.get(r.number)
                prompt = q.prompt if q else ""
                options_json = json.dumps(q.options if q else {}, ensure_ascii=False)
                conn.execute(
                    """
                    INSERT INTO mistakes (
                        paper_id, paper_title, level, question_number, section,
                        prompt, options_json, user_answer, correct_answer,
                        explanation, evidence_quote, reason_tag, note, mastered,
                        wrong_count, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', '', 0, 1, ?, ?)
                    ON CONFLICT(paper_id, question_number) DO UPDATE SET
                        user_answer = excluded.user_answer,
                        correct_answer = excluded.correct_answer,
                        explanation = excluded.explanation,
                        evidence_quote = excluded.evidence_quote,
                        mastered = 0,
                        wrong_count = mistakes.wrong_count + 1,
                        updated_at = excluded.updated_at
                    """,
                    (
                        paper.id,
                        paper.title,
                        paper.level,
                        r.number,
                        r.section,
                        prompt,
                        options_json,
                        r.user_answer,
                        r.correct_answer,
                        r.explanation,
                        r.evidence_quote,
                        now,
                        now,
                    ),
                )

        row = conn.execute("SELECT * FROM attempts WHERE id = ?", (attempt_id,)).fetchone()
    return _row_to_attempt(row)


def list_attempts(paper_id: Optional[str] = None, limit: int = 50) -> list[AttemptRecord]:
    with get_connection() as conn:
        if paper_id:
            rows = conn.execute(
                "SELECT * FROM attempts WHERE paper_id = ? ORDER BY id DESC LIMIT ?",
                (paper_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM attempts ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [_row_to_attempt(r) for r in rows]


def get_paper_attempt_aggregates() -> dict[str, dict]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                paper_id,
                COUNT(*) AS attempts_count,
                MAX(accuracy) AS best_accuracy,
                MAX(estimated_710) AS best_estimated_710,
                MAX(submitted_at) AS last_attempt_at
            FROM attempts
            GROUP BY paper_id
            """
        ).fetchall()
        latest_rows = conn.execute(
            """
            SELECT a.paper_id, a.accuracy
            FROM attempts a
            INNER JOIN (
                SELECT paper_id, MAX(id) AS max_id FROM attempts GROUP BY paper_id
            ) b ON a.id = b.max_id
            """
        ).fetchall()
    latest_map = {r["paper_id"]: r["accuracy"] for r in latest_rows}
    out: dict[str, dict] = {}
    for r in rows:
        pid = r["paper_id"]
        out[pid] = {
            "attempts_count": r["attempts_count"],
            "best_accuracy": r["best_accuracy"],
            "best_estimated_710": r["best_estimated_710"],
            "last_attempt_at": r["last_attempt_at"],
            "last_accuracy": latest_map.get(pid),
        }
    return out


def _row_to_mistake(row: sqlite3.Row) -> MistakeRecord:
    return MistakeRecord(
        id=row["id"],
        paper_id=row["paper_id"],
        paper_title=row["paper_title"],
        level=row["level"],
        question_number=row["question_number"],
        section=row["section"],
        prompt=row["prompt"],
        options=json.loads(row["options_json"] or "{}"),
        user_answer=row["user_answer"],
        correct_answer=row["correct_answer"],
        explanation=row["explanation"],
        evidence_quote=row["evidence_quote"],
        reason_tag=row["reason_tag"],
        note=row["note"],
        mastered=bool(row["mastered"]),
        wrong_count=row["wrong_count"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def list_mistakes(
    level: Optional[str] = None,
    section: Optional[str] = None,
    reason_tag: Optional[str] = None,
    mastered: Optional[bool] = None,
    paper_id: Optional[str] = None,
    q: Optional[str] = None,
) -> list[MistakeRecord]:
    clauses: list[str] = []
    params: list = []
    if level:
        clauses.append("level = ?")
        params.append(level)
    if section:
        clauses.append("section = ?")
        params.append(section)
    if reason_tag is not None and reason_tag != "":
        clauses.append("reason_tag = ?")
        params.append(reason_tag)
    if mastered is not None:
        clauses.append("mastered = ?")
        params.append(1 if mastered else 0)
    if paper_id:
        clauses.append("paper_id = ?")
        params.append(paper_id)
    if q:
        clauses.append("(prompt LIKE ? OR note LIKE ? OR paper_title LIKE ? OR explanation LIKE ?)")
        like = f"%{q}%"
        params.extend([like, like, like, like])

    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with get_connection() as conn:
        rows = conn.execute(
            f"SELECT * FROM mistakes{where} ORDER BY mastered ASC, updated_at DESC, id DESC",
            params,
        ).fetchall()
    return [_row_to_mistake(r) for r in rows]


def update_mistake(
    mistake_id: int,
    reason_tag: Optional[str] = None,
    note: Optional[str] = None,
    mastered: Optional[bool] = None,
) -> Optional[MistakeRecord]:
    updates: list[str] = []
    params: list = []
    if reason_tag is not None:
        updates.append("reason_tag = ?")
        params.append(reason_tag)
    if note is not None:
        updates.append("note = ?")
        params.append(note)
    if mastered is not None:
        updates.append("mastered = ?")
        params.append(1 if mastered else 0)
    if not updates:
        with get_connection() as conn:
            row = conn.execute("SELECT * FROM mistakes WHERE id = ?", (mistake_id,)).fetchone()
        return _row_to_mistake(row) if row else None

    updates.append("updated_at = ?")
    params.append(_now_iso())
    params.append(mistake_id)
    with get_connection() as conn:
        conn.execute(f"UPDATE mistakes SET {', '.join(updates)} WHERE id = ?", params)
        row = conn.execute("SELECT * FROM mistakes WHERE id = ?", (mistake_id,)).fetchone()
    return _row_to_mistake(row) if row else None


def delete_mistake(mistake_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM mistakes WHERE id = ?", (mistake_id,))
    return cur.rowcount > 0


def _row_to_vocab(row: sqlite3.Row) -> VocabRecord:
    return VocabRecord(
        id=row["id"],
        word=row["word"],
        context_sentence=row["context_sentence"],
        paper_id=row["paper_id"],
        paper_title=row["paper_title"],
        question_number=row["question_number"],
        meaning_note=row["meaning_note"],
        created_at=row["created_at"],
    )


def list_vocab(q: Optional[str] = None, paper_id: Optional[str] = None) -> list[VocabRecord]:
    clauses: list[str] = []
    params: list = []
    if q:
        clauses.append("(word LIKE ? OR context_sentence LIKE ? OR meaning_note LIKE ?)")
        like = f"%{q}%"
        params.extend([like, like, like])
    if paper_id:
        clauses.append("paper_id = ?")
        params.append(paper_id)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with get_connection() as conn:
        rows = conn.execute(f"SELECT * FROM vocab{where} ORDER BY id DESC", params).fetchall()
    return [_row_to_vocab(r) for r in rows]


def create_vocab(
    word: str,
    context_sentence: str = "",
    paper_id: str = "",
    paper_title: str = "",
    question_number: Optional[int] = None,
    meaning_note: str = "",
) -> VocabRecord:
    now = _now_iso()
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO vocab (word, context_sentence, paper_id, paper_title, question_number, meaning_note, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (word.strip(), context_sentence.strip(), paper_id, paper_title, question_number, meaning_note.strip(), now),
        )
        row = conn.execute("SELECT * FROM vocab WHERE id = ?", (cur.lastrowid,)).fetchone()
    return _row_to_vocab(row)


def delete_vocab(vocab_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM vocab WHERE id = ?", (vocab_id,))
    return cur.rowcount > 0


def compute_stats() -> dict:
    with get_connection() as conn:
        agg = conn.execute(
            """
            SELECT
                COUNT(*) AS total_attempts,
                COUNT(DISTINCT paper_id) AS completed_papers,
                AVG(accuracy) AS avg_accuracy,
                AVG(estimated_710) AS avg_estimated_710
            FROM attempts
            """
        ).fetchone()
        last_row = conn.execute("SELECT * FROM attempts ORDER BY id DESC LIMIT 1").fetchone()
        unmastered_mistakes = conn.execute(
            "SELECT COUNT(*) AS c FROM mistakes WHERE mastered = 0"
        ).fetchone()["c"]
        total_mistakes = conn.execute("SELECT COUNT(*) AS c FROM mistakes").fetchone()["c"]
        vocab_count = conn.execute("SELECT COUNT(*) AS c FROM vocab").fetchone()["c"]
        all_breakdowns = conn.execute("SELECT section_breakdown_json FROM attempts").fetchall()

    sec_totals: dict[str, dict[str, int]] = {}
    for row in all_breakdowns:
        bd = json.loads(row["section_breakdown_json"] or "{}")
        for sec, st in bd.items():
            cur = sec_totals.setdefault(sec, {"correct": 0, "total": 0})
            cur["correct"] += int(st.get("correct", 0))
            cur["total"] += int(st.get("total", 0))

    section_accuracy = {
        sec: {
            "correct": v["correct"],
            "total": v["total"],
            "accuracy": round(v["correct"] / v["total"], 4) if v["total"] > 0 else 0.0,
        }
        for sec, v in sec_totals.items()
    }

    last_attempt = None
    if last_row:
        last_attempt = {
            "id": last_row["id"],
            "paper_id": last_row["paper_id"],
            "paper_title": last_row["paper_title"],
            "level": last_row["level"],
            "mode": last_row["mode"],
            "submitted_at": last_row["submitted_at"],
            "accuracy": last_row["accuracy"],
            "estimated_710": last_row["estimated_710"],
        }

    return {
        "total_attempts": agg["total_attempts"] or 0,
        "completed_papers": agg["completed_papers"] or 0,
        "avg_accuracy": round(agg["avg_accuracy"], 4) if agg["avg_accuracy"] is not None else 0.0,
        "avg_estimated_710": int(round(agg["avg_estimated_710"])) if agg["avg_estimated_710"] is not None else None,
        "unmastered_mistakes": unmastered_mistakes,
        "total_mistakes": total_mistakes,
        "vocab_count": vocab_count,
        "section_accuracy": section_accuracy,
        "last_attempt": last_attempt,
    }
