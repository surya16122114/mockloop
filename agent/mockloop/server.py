"""Session server: mints LiveKit tokens, launches one bot per interview,
serves the post-interview report."""

import asyncio
import json
import uuid
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from livekit import api
from pydantic import BaseModel

from mockloop import config
from mockloop.bot import run_interview
from mockloop.interview.companies import LEVELS, MODES, ROLES, SessionConfig

app = FastAPI(title="mockloop")
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"http://localhost:\d+",
    allow_methods=["*"],
    allow_headers=["*"],
)

_bot_tasks: set[asyncio.Task] = set()


def _token(identity: str, room: str) -> str:
    return (
        api.AccessToken(config.LIVEKIT_API_KEY, config.LIVEKIT_API_SECRET)
        .with_identity(identity)
        .with_name(identity)
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .to_jwt()
    )


class SessionRequest(BaseModel):
    mode: str = "dsa"
    company: str = "bigtech"
    level: str = LEVELS[0]
    role: str = ROLES[0]


@app.post("/session")
async def create_session(req: SessionRequest | None = None):
    req = req or SessionRequest()
    if req.mode not in MODES:
        raise HTTPException(status_code=400, detail=f"unsupported mode {req.mode!r}")
    cfg = SessionConfig(
        mode=req.mode, company=req.company, level=req.level, role=req.role
    )
    session_id = uuid.uuid4().hex[:12]
    room = f"mockloop-{session_id}"

    bot = asyncio.create_task(
        run_interview(room, _token("interviewer", room), session_id, cfg)
    )
    _bot_tasks.add(bot)
    bot.add_done_callback(_bot_tasks.discard)

    return {
        "url": config.LIVEKIT_URL,
        "token": _token("candidate", room),
        "session_id": session_id,
        "interviewer": cfg.persona.interviewer,
        "company": cfg.persona.company,
    }


@app.get("/report/{session_id}")
async def get_report(session_id: str):
    path = Path(config.REPORTS_DIR) / f"{session_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="report not ready")
    return json.loads(path.read_text())


if __name__ == "__main__":
    uvicorn.run("mockloop.server:app", host="0.0.0.0", port=8000)
