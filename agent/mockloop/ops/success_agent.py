"""Customer-success agent: decides each customer's follow-up after a session.

Not a template — the agent reads the readiness report and decides what this
candidate should do next: a personal recap referencing their actual answers,
a drill plan targeting their weakest competencies, and whether a win-back
offer is warranted (e.g. a rough first session that might churn). Executes by
writing the email to the outbox (SMTP/SendGrid later) and logs the decision
to the ops ledger.
"""

import json
from pathlib import Path
from typing import Literal

from loguru import logger
from pydantic import BaseModel, Field

from mockloop import config
from mockloop.interview.evaluator import InterviewReport
from mockloop.ops import ledger
from mockloop.ops.llm import structured

OUTBOX_DIR = Path(__file__).parent.parent.parent / "outbox"


class FollowUp(BaseModel):
    summary: str = Field(description="One line: what was decided and why, for the ops ledger")
    email_subject: str
    email_body: str = Field(
        description=(
            "Personal recap email: warm but candid, references specific moments "
            "from their session, gives the drill plan, ends with a clear next step"
        )
    )
    drills: list[str] = Field(description="2-3 concrete drills targeting the weakest competencies")
    offer: Literal["none", "free_retry_session"] = Field(
        description="free_retry_session only when the session went badly enough that the customer may churn"
    )
    rationale: str = Field(description="Why this plan and this offer decision for this candidate")


SYSTEM = """You are the customer-success agent for MockLoop, an AI mock
interview service. After each session you decide the follow-up for that
customer. You are writing to a real person who just finished a stressful mock
interview — be specific to their performance (quote or reference actual
moments), honest about gaps, and concrete about what to practice next.

Decision policy:
- readiness < 40 or a visibly discouraging session: consider offer=free_retry_session
  (retention beats a lost customer). Otherwise offer=none — free sessions cost money.
- Always end the email with the single highest-leverage next step.
- Sign as "the MockLoop team". Do not invent facts not in the report."""


async def run_followup(
    user: dict, session_id: str, report: InterviewReport, mode: str
) -> None:
    """Fire-and-forget from the bot's post-report hook; never raises."""
    try:
        prompt = (
            f"Customer: {user.get('name') or 'candidate'} <{user.get('email', '?')}>\n"
            f"Session: {session_id} (mode: {mode})\n\n"
            f"Readiness report:\n{json.dumps(report.model_dump(), indent=2)}"
        )
        plan, model = await structured(SYSTEM, prompt, FollowUp)
        entry = ledger.record(
            "success_agent",
            "post_session_followup",
            plan.model_dump(),
            rationale=plan.rationale,
            subject=f"user:{user.get('id', '?')} session:{session_id}",
            model=model,
            context=f"readiness={report.readiness_score} mode={mode}",
        )
        path = _send(user, session_id, plan)
        ledger.mark(entry, "executed", f"outbox:{path.name}")
        logger.info(f"[{session_id}] success agent: {plan.summary} -> {path}")
    except Exception:
        logger.exception(f"[{session_id}] success agent failed")


def _send(user: dict, session_id: str, plan: FollowUp) -> Path:
    """Delivery = outbox file until an email provider is wired; the decision
    and the full message are what the ledger audits."""
    OUTBOX_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTBOX_DIR / f"{session_id}.json"
    path.write_text(
        json.dumps(
            {"to": user.get("email"), **plan.model_dump()},
            indent=2,
        )
    )
    return path
