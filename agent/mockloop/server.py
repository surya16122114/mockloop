"""Session server: auth, resume pipeline, per-user stats and reports,
and one bot per interview session."""

import asyncio
import json
import uuid
from datetime import date, datetime
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from livekit import api
from pydantic import BaseModel

from mockloop import auth, config
from mockloop.bot import run_interview
from mockloop.interview.companies import LEVELS, MODES, ROLES, SessionConfig
from mockloop.resume import (
    PROFILE_DIR,
    extract_claims,
    extract_text,
    load_claims,
    save_claims,
)

app = FastAPI(title="mockloop")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://localhost:\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)

auth.init_db()

_bot_tasks: set[asyncio.Task] = set()


def _token(identity: str, room: str) -> str:
    return (
        api.AccessToken(config.LIVEKIT_API_KEY, config.LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_name(identity)
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .to_jwt()
    )


async def require_user(authorization: str | None = Header(None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="sign in first")
    user = auth.user_for_token(authorization.removeprefix("Bearer "))
    if user is None:
        raise HTTPException(status_code=401, detail="session expired — sign in again")
    return user


class SignupRequest(BaseModel):
    email: str
    name: str
    password: str


class LoginRequest(BaseModel):
    email: str
    password: str


@app.post("/auth/signup")
async def auth_signup(req: SignupRequest):
    try:
        return auth.signup(req.email, req.name, req.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/auth/login")
async def auth_login(req: LoginRequest):
    try:
        return auth.login(req.email, req.password)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))


@app.get("/auth/me")
async def auth_me(user: dict = Depends(require_user)):
    return user


class SessionRequest(BaseModel):
    mode: str = "dsa"
    company: str = "bigtech"
    level: str = LEVELS[0]
    role: str = ROLES[0]


@app.post("/session")
async def create_session(
    req: SessionRequest | None = None, user: dict = Depends(require_user)
):
    req = req or SessionRequest()
    if req.mode not in MODES:
        raise HTTPException(status_code=400, detail=f"unsupported mode {req.mode!r}")
    if req.mode == "behavioral" and load_claims(user["id"]) is None:
        raise HTTPException(status_code=400, detail="upload a resume first")
    cfg = SessionConfig(
        mode=req.mode, company=req.company, level=req.level, role=req.role
    )
    session_id = uuid.uuid4().hex[:12]
    room = f"mockloop-{session_id}"

    bot = asyncio.create_task(
        run_interview(
            room, _token("interviewer", room), session_id, cfg, user_id=user["id"]
        )
    )
    _bot_tasks.add(bot)
    bot.add_done_callback(_bot_tasks.discard)

    return {
        "url": config.LIVEKIT_URL,
        "token": _token(user["name"] or "candidate", room),
        "session_id": session_id,
        "interviewer": cfg.persona.interviewer,
        "company": cfg.persona.company,
    }


@app.get("/report/{session_id}")
async def get_report(session_id: str, user: dict = Depends(require_user)):
    path = Path(config.REPORTS_DIR) / user["id"] / f"{session_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="report not ready")
    return json.loads(path.read_text())


ALLOWED_RESUME_SUFFIXES = {".pdf", ".docx", ".txt", ".md"}


@app.post("/resume")
async def upload_resume(file: UploadFile, user: dict = Depends(require_user)):
    suffix = Path(file.filename or "resume.pdf").suffix.lower()
    if suffix not in ALLOWED_RESUME_SUFFIXES:
        raise HTTPException(status_code=400, detail=f"unsupported file type {suffix}")
    user_dir = PROFILE_DIR / user["id"]
    user_dir.mkdir(parents=True, exist_ok=True)
    dest = user_dir / f"resume{suffix}"
    dest.write_bytes(await file.read())

    text = extract_text(dest)
    if len(text.strip()) < 200:
        raise HTTPException(
            status_code=400,
            detail="could not extract enough text — is this a scanned image?",
        )
    graph = await extract_claims(text)
    save_claims(graph, user["id"])
    return graph.model_dump()


@app.get("/resume")
async def get_resume(user: dict = Depends(require_user)):
    graph = load_claims(user["id"])
    if graph is None:
        raise HTTPException(status_code=404, detail="no resume uploaded")
    return graph.model_dump()


def _streak(days: set[date]) -> int:
    if not days:
        return 0
    cursor = date.today()
    if cursor not in days:
        cursor = cursor.fromordinal(cursor.toordinal() - 1)
        if cursor not in days:
            return 0
    streak = 0
    while cursor in days:
        streak += 1
        cursor = cursor.fromordinal(cursor.toordinal() - 1)
    return streak


@app.get("/stats")
async def get_stats(user: dict = Depends(require_user)):
    reports_dir = Path(config.REPORTS_DIR) / user["id"]
    reports = (
        sorted(reports_dir.glob("*.json"), key=lambda p: p.stat().st_mtime)
        if reports_dir.exists()
        else []
    )
    scores: list[int] = []
    comp_totals: dict[str, list[int]] = {}
    days: set[date] = set()
    for path in reports:
        try:
            data = json.loads(path.read_text())["report"]
            scores.append(data["readiness_score"])
            days.add(datetime.fromtimestamp(path.stat().st_mtime).date())
            for c in data.get("competencies", []):
                comp_totals.setdefault(c["competency"], []).append(c["score"])
        except (KeyError, json.JSONDecodeError):
            continue
    weakest = None
    if comp_totals:
        weakest = min(comp_totals.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))
    return {
        "sessions": len(scores),
        "readiness": scores[-1] if scores else None,
        "delta": (scores[-1] - scores[-2]) if len(scores) >= 2 else None,
        "trend": scores[-10:],
        "weakest": weakest[0] if weakest else None,
        "weakest_avg": round(sum(weakest[1]) / len(weakest[1]), 1) if weakest else None,
        "streak": _streak(days),
        "xp": 40 * len(scores),
    }


if __name__ == "__main__":
    uvicorn.run("mockloop.server:app", host="0.0.0.0", port=8000)
