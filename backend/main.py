"""FastAPI application for cet-practice-web (REST API + HTTP Range 206 audio + LAN PIN auth + SPA hosting)."""

from __future__ import annotations

import hashlib
import hmac
import mimetypes
import os
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend import database as db
from backend import repository as repo
from backend.config import FRONTEND_DIST_DIR, get_local_cet4_root, get_local_lecture_root
from backend.schemas import (
    AttemptCreateRequest,
    AttemptRecord,
    MistakePatchRequest,
    MistakeRecord,
    Paper,
    PaperSummary,
    UnlockRequest,
    VocabCreateRequest,
    VocabRecord,
)
from backend.scoring import grade_paper_attempt


AUDIO_MIME_MAP = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
    ".ogg": "audio/ogg",
}

DEFAULT_CORS_ORIGINS = (
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
)

RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
_PATH_STOP_CHARS = r"\r\n`\"'<>|—，。；！？:"
_WIN_DRIVE_PREFIX = r"(?<![A-Za-z0-9_])[A-Za-z]:(?:\\+|/(?!/))"
BACKTICK_WIN_PATH_RE = re.compile(rf"`({_WIN_DRIVE_PREFIX}[^`\r\n]+)`")
QUOTED_WIN_PATH_RE = re.compile(rf"([\"'])({_WIN_DRIVE_PREFIX}[^\"'\r\n]+)\1")
WIN_DRIVE_PATH_RE = re.compile(
    rf"{_WIN_DRIVE_PREFIX}"
    rf"(?:(?:(?!、[A-Za-z]:[\\/])[^{_PATH_STOP_CHARS}\\/])+[\\/]+)*"
    rf"(?:"
    rf"(?:(?!、[A-Za-z]:[\\/])[^{_PATH_STOP_CHARS}\\/])*?\.[A-Za-z0-9]{{1,8}}(?:#[^\s{_PATH_STOP_CHARS}\\/]+)?"
    rf"|(?:(?!、[A-Za-z]:[\\/])[^{_PATH_STOP_CHARS}\\/\s])+(?:\s+[\(（][^{_PATH_STOP_CHARS}\\/\)）]+[\)）])*"
    rf")?"
)
CHUNK_SIZE = 65536
SESSION_COOKIE_NAME = "cet_session"

# Fallback runtime token if CET_LAN_MODE=1 is set without explicit CET_ACCESS_TOKEN
_EPHEMERAL_LAN_TOKEN = secrets.token_hex(16)


def get_allowed_cors_origins() -> set[str]:
    raw = os.environ.get("CET_CORS_ORIGINS", "").strip()
    if raw:
        origins = {o.strip().rstrip("/") for o in raw.split(",") if o.strip() and o.strip() != "*"}
        if origins:
            return origins
    return set(DEFAULT_CORS_ORIGINS)


def is_lan_auth_required() -> bool:
    if os.environ.get("CET_LAN_MODE", "").strip() == "1":
        return True
    if os.environ.get("CET_ACCESS_TOKEN", "").strip():
        return True
    return False


def get_expected_access_token() -> str:
    tok = os.environ.get("CET_ACCESS_TOKEN", "").strip()
    if tok:
        return tok
    return _EPHEMERAL_LAN_TOKEN


def _session_cookie_value(token: str) -> str:
    return hmac.new(token.encode("utf-8"), b"cet-practice-web-lan-session-v1", hashlib.sha256).hexdigest()


def is_request_authenticated(request: Request) -> bool:
    if not is_lan_auth_required():
        return True
    expected = get_expected_access_token()

    # 1. X-CET-Token header
    x_token = request.headers.get("x-cet-token", "").strip()
    if x_token and hmac.compare_digest(x_token, expected):
        return True

    # 2. Authorization: Bearer <token>
    auth_header = request.headers.get("authorization", "").strip()
    if auth_header.lower().startswith("bearer "):
        bearer = auth_header[7:].strip()
        if bearer and hmac.compare_digest(bearer, expected):
            return True

    # 3. HttpOnly session cookie issued by /api/auth/unlock
    cookie_val = request.cookies.get(SESSION_COOKIE_NAME, "").strip()
    expected_cookie = _session_cookie_value(expected)
    if cookie_val and hmac.compare_digest(cookie_val, expected_cookie):
        return True

    return False


def _split_trailing_unmatched_closers(raw: str) -> tuple[str, str]:
    """Keep unmatched closing parentheses/brackets outside a redacted unquoted path."""
    suffix = ""
    while raw:
        if raw.endswith(")") and raw.count("(") < raw.count(")"):
            suffix = ")" + suffix
            raw = raw[:-1]
        elif raw.endswith("）") and raw.count("（") < raw.count("）"):
            suffix = "）" + suffix
            raw = raw[:-1]
        elif raw.endswith("]") and raw.count("[") < raw.count("]"):
            suffix = "]" + suffix
            raw = raw[:-1]
        else:
            break
    return raw, suffix


def _redact_win_path(raw_path: str) -> str:
    """Convert any Windows drive absolute path into a safe `local://<tail>` alias."""
    cleaned = raw_path.strip()
    normalized = re.sub(r"[\\/]+", "/", cleaned)
    norm_lower = normalized.rstrip("/").lower()

    for root_fn, alias in (
        (get_local_cet4_root, "local://cet4-source"),
        (get_local_lecture_root, "local://lecture-source"),
    ):
        root = root_fn()
        if root is None:
            continue
        root_norm = re.sub(r"[\\/]+", "/", str(root)).rstrip("/")
        root_lower = root_norm.lower()
        if norm_lower == root_lower:
            return alias
        if norm_lower.startswith(root_lower + "/"):
            rel = normalized[len(root_norm) :].lstrip("/")
            rel_parts = [p for p in rel.split("/") if p]
            rel_tail = "/".join(rel_parts[-2:]) if len(rel_parts) >= 2 else (rel_parts[-1] if rel_parts else "")
            return f"{alias}/{rel_tail}" if rel_tail else alias

    without_drive = normalized[2:] if len(normalized) >= 2 and normalized[1] == ":" else normalized
    parts = [p for p in without_drive.split("/") if p]
    if not parts:
        return "local://root"
    if parts[0].lower() == "users":
        parts = parts[2:] if len(parts) >= 2 else []
    if not parts:
        return "local://home"
    tail = "/".join(parts[-2:]) if len(parts) >= 2 else parts[-1]
    return f"local://{tail}"


def sanitize_host_paths(value: Any) -> Any:
    """Redact host absolute Windows drive paths from HTTP API JSON and Markdown responses."""
    if isinstance(value, str):
        stripped = value.strip()
        if (
            "\n" not in value
            and "\r" not in value
            and re.fullmatch(rf"{_WIN_DRIVE_PREFIX}[^`\"'<>|—，。；！？:]+", stripped)
        ):
            return _redact_win_path(stripped)

        out = BACKTICK_WIN_PATH_RE.sub(lambda m: f"`{_redact_win_path(m.group(1))}`", value)
        out = QUOTED_WIN_PATH_RE.sub(lambda m: f"{m.group(1)}{_redact_win_path(m.group(2))}{m.group(1)}", out)

        def _redact_unquoted(match: re.Match) -> str:
            core, suffix = _split_trailing_unmatched_closers(match.group(0))
            return _redact_win_path(core) + suffix

        return WIN_DRIVE_PATH_RE.sub(_redact_unquoted, out)
    if isinstance(value, list):
        return [sanitize_host_paths(item) for item in value]
    if isinstance(value, dict):
        return {k: sanitize_host_paths(v) for k, v in value.items() if k != "data_dir"}
    return value


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    yield


app = FastAPI(
    title="CET Practice Web API",
    version="1.1.0",
    description="Local personal CET-4 / CET-6 exam practice API with Range audio streaming and LAN PIN protection.",
    lifespan=lifespan,
)


@app.middleware("http")
async def security_cors_and_auth_middleware(request: Request, call_next):
    origin = request.headers.get("origin", "").rstrip("/")
    allowed_origins = get_allowed_cors_origins()
    origin_allowed = bool(origin and origin in allowed_origins)

    # Handle CORS preflight without wildcard
    if request.method == "OPTIONS":
        resp = Response(status_code=204)
        if origin_allowed:
            resp.headers["Access-Control-Allow-Origin"] = origin
            resp.headers["Access-Control-Allow-Credentials"] = "true"
            resp.headers["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
            resp.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-CET-Token"
            resp.headers["Vary"] = "Origin"
        return resp

    path = request.url.path
    public_api_paths = {"/api/health", "/api/auth/status", "/api/auth/unlock", "/api/auth/logout"}
    if path.startswith("/api/") and path not in public_api_paths:
        if not is_request_authenticated(request):
            resp = JSONResponse(
                status_code=401,
                content={"detail": "需要局域网访问密码（PIN）解锁后才能访问题库与个人记录。", "auth_required": True},
            )
            if origin_allowed:
                resp.headers["Access-Control-Allow-Origin"] = origin
                resp.headers["Access-Control-Allow-Credentials"] = "true"
                resp.headers["Vary"] = "Origin"
            return resp

    resp = await call_next(request)
    if origin_allowed:
        resp.headers["Access-Control-Allow-Origin"] = origin
        resp.headers["Access-Control-Allow-Credentials"] = "true"
        resp.headers["Vary"] = "Origin"
    return resp


def _iter_file_range(path: Path, start: int, end: int) -> Iterator[bytes]:
    remaining = end - start + 1
    with path.open("rb") as fh:
        fh.seek(start)
        while remaining > 0:
            chunk = fh.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


def _audio_mime(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in AUDIO_MIME_MAP:
        return AUDIO_MIME_MAP[ext]
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


@app.get("/api/health")
def health(request: Request):
    db.init_db()
    lan_required = is_lan_auth_required()
    if lan_required and not is_request_authenticated(request):
        return {
            "status": "ok",
            "lan_auth_required": True,
            "authenticated": False,
        }
    papers = repo.list_all_papers()
    cet4_count = sum(1 for p in papers if p.level == "CET4")
    cet6_count = sum(1 for p in papers if p.level == "CET6")
    audio_count = sum(1 for p in papers if p.has_audio)
    return {
        "status": "ok",
        "lan_auth_required": lan_required,
        "authenticated": True,
        "paper_count": len(papers),
        "cet4_count": cet4_count,
        "cet6_count": cet6_count,
        "audio_count": audio_count,
    }


@app.get("/api/auth/status")
def auth_status(request: Request):
    return {
        "lan_auth_required": is_lan_auth_required(),
        "authenticated": is_request_authenticated(request),
    }


@app.post("/api/auth/unlock")
def auth_unlock(payload: UnlockRequest):
    if not is_lan_auth_required():
        return {"authenticated": True, "lan_auth_required": False}
    candidate = (payload.token or payload.pin or "").strip()
    expected = get_expected_access_token()
    if not candidate or not hmac.compare_digest(candidate, expected):
        raise HTTPException(status_code=401, detail="访问密码（PIN）不正确，请核对启动控制台输出的密码。")
    resp = JSONResponse({"authenticated": True, "lan_auth_required": True})
    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=_session_cookie_value(expected),
        httponly=True,
        samesite="strict",
        secure=False,  # Local HTTP LAN only
        path="/",
        max_age=43200,
    )
    return resp


@app.post("/api/auth/logout")
def auth_logout():
    resp = JSONResponse({"authenticated": False})
    resp.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    return resp


@app.get("/api/papers", response_model=list[PaperSummary])
def list_papers(
    level: Optional[str] = Query(default=None),
    year: Optional[int] = Query(default=None),
    has_audio: Optional[bool] = Query(default=None),
    coverage: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
):
    db.init_db()
    papers = repo.list_all_papers()
    agg_map = db.get_paper_attempt_aggregates()
    out: list[PaperSummary] = []
    q_lower = q.strip().lower() if q else ""
    for p in papers:
        if level and p.level != level.upper():
            continue
        if year is not None and p.year != year:
            continue
        if has_audio is not None and p.has_audio != has_audio:
            continue
        if coverage and p.coverage != coverage:
            continue
        if q_lower:
            hay = f"{p.title} {p.id} {p.year} {p.level} {p.source_meta.source_ref}".lower()
            if q_lower not in hay:
                continue
        summary = repo.paper_to_summary(p, agg_map.get(p.id))
        summary.source_meta.source_ref = sanitize_host_paths(summary.source_meta.source_ref)
        out.append(summary)
    return out


@app.get("/api/papers/{paper_id}", response_model=Paper)
def get_paper(paper_id: str):
    paper = repo.load_paper_by_id(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper '{paper_id}' not found")
    paper.source_meta.source_ref = sanitize_host_paths(paper.source_meta.source_ref)
    return paper


@app.get("/api/audio/{paper_id}")
def stream_audio(paper_id: str, request: Request):
    paper = repo.load_paper_by_id(paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper '{paper_id}' not found")
    audio_path = repo.resolve_audio_path(paper)
    if not audio_path or not audio_path.exists():
        raise HTTPException(status_code=404, detail=f"Audio not available for '{paper_id}'")

    file_size = audio_path.stat().st_size
    if file_size == 0:
        raise HTTPException(status_code=404, detail="Audio file is empty")

    content_type = _audio_mime(audio_path)
    range_header = request.headers.get("range")

    if not range_header:
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Length": str(file_size),
            "Cache-Control": "private, max-age=3600",
        }
        return StreamingResponse(
            _iter_file_range(audio_path, 0, file_size - 1),
            status_code=200,
            media_type=content_type,
            headers=headers,
        )

    match = RANGE_RE.match(range_header.strip())
    if not match:
        return JSONResponse(
            status_code=416,
            content={"detail": "Invalid Range header"},
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    start_s, end_s = match.group(1), match.group(2)
    if start_s == "" and end_s == "":
        return JSONResponse(
            status_code=416,
            content={"detail": "Empty Range header"},
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    if start_s == "":
        suffix = int(end_s)
        if suffix <= 0:
            return JSONResponse(
                status_code=416,
                content={"detail": "Invalid suffix range"},
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        start = max(0, file_size - suffix)
        end = file_size - 1
    else:
        start = int(start_s)
        end = int(end_s) if end_s else file_size - 1
        if start >= file_size:
            return JSONResponse(
                status_code=416,
                content={"detail": "Range start out of bounds"},
                headers={"Content-Range": f"bytes */{file_size}"},
            )
        end = min(end, file_size - 1)
        if end < start:
            return JSONResponse(
                status_code=416,
                content={"detail": "Range end precedes start"},
                headers={"Content-Range": f"bytes */{file_size}"},
            )

    content_length = end - start + 1
    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_length),
        "Cache-Control": "private, max-age=3600",
    }
    return StreamingResponse(
        _iter_file_range(audio_path, start, end),
        status_code=206,
        media_type=content_type,
        headers=headers,
    )


@app.post("/api/attempts", response_model=AttemptRecord)
def create_attempt(payload: AttemptCreateRequest):
    db.init_db()
    paper = repo.load_paper_by_id(payload.paper_id)
    if not paper:
        raise HTTPException(status_code=404, detail=f"Paper '{payload.paper_id}' not found")
    graded = grade_paper_attempt(
        paper=paper,
        answers=payload.answers,
        writing_text=payload.writing_text,
        translation_text=payload.translation_text,
        question_numbers=payload.question_numbers,
    )
    return db.save_attempt_and_mistakes(
        paper=paper,
        mode=payload.mode,
        duration_sec=payload.duration_sec,
        answers=payload.answers,
        writing_text=payload.writing_text,
        translation_text=payload.translation_text,
        graded=graded,
    )


@app.get("/api/attempts", response_model=list[AttemptRecord])
def get_attempts(
    paper_id: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
):
    db.init_db()
    return db.list_attempts(paper_id=paper_id, limit=limit)


@app.get("/api/mistakes", response_model=list[MistakeRecord])
def get_mistakes(
    level: Optional[str] = Query(default=None),
    section: Optional[str] = Query(default=None),
    reason_tag: Optional[str] = Query(default=None),
    mastered: Optional[bool] = Query(default=None),
    paper_id: Optional[str] = Query(default=None),
    q: Optional[str] = Query(default=None),
):
    db.init_db()
    return db.list_mistakes(
        level=level.upper() if level else None,
        section=section,
        reason_tag=reason_tag,
        mastered=mastered,
        paper_id=paper_id,
        q=q,
    )


@app.patch("/api/mistakes/{mistake_id}", response_model=MistakeRecord)
def patch_mistake(mistake_id: int, payload: MistakePatchRequest):
    db.init_db()
    updated = db.update_mistake(
        mistake_id=mistake_id,
        reason_tag=payload.reason_tag,
        note=payload.note,
        mastered=payload.mastered,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Mistake not found")
    return updated


@app.delete("/api/mistakes/{mistake_id}")
def remove_mistake(mistake_id: int):
    db.init_db()
    if not db.delete_mistake(mistake_id):
        raise HTTPException(status_code=404, detail="Mistake not found")
    return {"deleted": True, "id": mistake_id}


@app.get("/api/vocab", response_model=list[VocabRecord])
def get_vocab(
    q: Optional[str] = Query(default=None),
    paper_id: Optional[str] = Query(default=None),
):
    db.init_db()
    return db.list_vocab(q=q, paper_id=paper_id)


@app.post("/api/vocab", response_model=VocabRecord)
def add_vocab(payload: VocabCreateRequest):
    db.init_db()
    if not payload.word.strip():
        raise HTTPException(status_code=400, detail="Word cannot be empty")
    return db.create_vocab(
        word=payload.word,
        context_sentence=payload.context_sentence,
        paper_id=payload.paper_id,
        paper_title=payload.paper_title,
        question_number=payload.question_number,
        meaning_note=payload.meaning_note,
    )


@app.delete("/api/vocab/{vocab_id}")
def remove_vocab(vocab_id: int):
    db.init_db()
    if not db.delete_vocab(vocab_id):
        raise HTTPException(status_code=404, detail="Vocab item not found")
    return {"deleted": True, "id": vocab_id}


@app.get("/api/stats")
def get_stats():
    db.init_db()
    stats = db.compute_stats()
    papers = repo.list_all_papers()
    report = sanitize_host_paths(repo.load_import_report())
    total_objective_questions = sum(len(p.all_objective_questions()) for p in papers)
    questions_with_answers = sum(
        sum(1 for q in p.all_objective_questions() if q.answer.strip()) for p in papers
    )
    stats["library"] = {
        "total_papers": len(papers),
        "cet4_papers": sum(1 for p in papers if p.level == "CET4"),
        "cet6_papers": sum(1 for p in papers if p.level == "CET6"),
        "full_papers": sum(1 for p in papers if p.coverage == "full_paper"),
        "listening_only": sum(1 for p in papers if p.coverage == "listening_only"),
        "partial_papers": sum(1 for p in papers if p.coverage == "partial"),
        "with_audio": sum(1 for p in papers if p.has_audio),
        "with_transcript": sum(1 for p in papers if p.has_transcript),
        "with_audio_and_transcript": sum(1 for p in papers if p.has_audio and p.has_transcript),
        "total_objective_questions": total_objective_questions,
        "questions_with_answers": questions_with_answers,
    }
    stats["import_report"] = report
    return stats


@app.get("/api/sources")
def get_sources():
    return {
        "report": sanitize_host_paths(repo.load_import_report()),
        "markdown": sanitize_host_paths(repo.load_data_sources_markdown()),
    }


def _mount_frontend_if_ready() -> None:
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")


_mount_frontend_if_ready()


@app.get("/{full_path:path}")
def spa_fallback(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API route not found")
    if FRONTEND_DIST_DIR.exists():
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        if full_path and candidate.is_file() and FRONTEND_DIST_DIR.resolve() in candidate.parents:
            return FileResponse(str(candidate))
        index_html = FRONTEND_DIST_DIR / "index.html"
        if index_html.exists():
            return FileResponse(str(index_html))
    return JSONResponse(
        status_code=200,
        content={
            "message": "CET Practice Web backend is running. Build frontend (npm.cmd run build) to serve the web UI."
        },
    )
