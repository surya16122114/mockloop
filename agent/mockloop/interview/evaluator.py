"""Silent evaluator agent.

Runs outside the voice loop, after the interview (and later, per-stage).
Scores the transcript against an explicit rubric with evidence quotes, so
feedback is anchored to what was actually said rather than vibes.
"""

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from mockloop import config

Competency = Literal[
    "communication",
    "problem_solving",
    "technical_depth",
    "verification",
]


class CompetencyScore(BaseModel):
    competency: Competency
    score: int = Field(ge=1, le=5, description="1=clear no-hire signal, 5=strong hire signal")
    rationale: str
    evidence: list[str] = Field(
        description="Verbatim candidate quotes from the transcript supporting the score"
    )


class HintRecord(BaseModel):
    hint: str
    why_needed: str


class InterviewReport(BaseModel):
    summary: str
    competencies: list[CompetencyScore]
    strengths: list[str]
    gaps: list[str]
    hints_needed: list[HintRecord]
    readiness_score: int = Field(
        ge=0, le=100, description="Calibrated readiness for a real onsite of this type"
    )
    next_drills: list[str] = Field(
        description="Concrete practice suggestions targeting the weakest competencies"
    )


RUBRIC = """You are a calibrated interview evaluator, scoring a mock
technical interview transcript the way a trained interviewer fills out a
debrief.

Score each competency 1-5:
- communication: thinks out loud, structures the discussion, asks clarifying
  questions before diving in, states assumptions.
- problem_solving: decomposes the problem, considers brute force then improves,
  recovers from dead ends, uses hints efficiently (needing a level-1 nudge is
  normal; needing the level-3 outline is a strong negative signal).
- technical_depth: correct data-structure choices, correct and justified
  complexity analysis, awareness of trade-offs.
- verification: tests against examples and edge cases unprompted, traces code
  or logic before declaring done.

Rules:
- Every score MUST cite verbatim evidence quotes from the transcript.
- Do not inflate: a 3 is a normal competent performance. Reserve 5 for
  genuinely exceptional signal.
- readiness_score reflects how this performance would land in a real onsite:
  50 means borderline, 75+ means likely pass for a mid-level bar.
- hints_needed lists every hint the interviewer gave and why it was needed.
"""


class Evaluator:
    def __init__(self):
        self.provider = config.LLM_PROVIDER

    async def score_interview(
        self, transcript: list[dict], case: str
    ) -> InterviewReport:
        transcript_text = "\n".join(
            f"{m['role'].upper()}: {m['content']}" for m in transcript
        )
        case = f"{case}\n\nTranscript:\n{transcript_text}"
        if self.provider == "anthropic":
            return await self._score_anthropic(case)
        if self.provider == "google":
            return await self._score_google(case)
        return await self._score_openai(case)

    async def _score_anthropic(self, case: str) -> InterviewReport:
        from anthropic import AsyncAnthropic

        response = await AsyncAnthropic().messages.parse(
            model=config.EVALUATOR_MODEL,
            max_tokens=16000,
            thinking={"type": "adaptive"},
            system=RUBRIC,
            messages=[{"role": "user", "content": case}],
            output_format=InterviewReport,
        )
        return response.parsed_output

    async def _score_google(self, case: str) -> InterviewReport:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=config.GOOGLE_API_KEY)
        response = await client.aio.models.generate_content(
            model=config.GEMINI_EVALUATOR_MODEL,
            contents=case,
            config=types.GenerateContentConfig(
                system_instruction=RUBRIC,
                response_mime_type="application/json",
                response_schema=InterviewReport,
            ),
        )
        report = response.parsed
        if not isinstance(report, InterviewReport):
            raise RuntimeError("evaluator returned no parsed report (blocked?)")
        return report

    async def _score_openai(self, case: str) -> InterviewReport:
        from openai import AsyncOpenAI

        response = await AsyncOpenAI().chat.completions.parse(
            model=config.OPENAI_EVALUATOR_MODEL,
            messages=[
                {"role": "system", "content": RUBRIC},
                {"role": "user", "content": case},
            ],
            response_format=InterviewReport,
        )
        report = response.choices[0].message.parsed
        if report is None:
            raise RuntimeError("evaluator returned no parsed report (refusal?)")
        return report


def save_report(
    session_id: str,
    report: InterviewReport,
    case: str,
    user_id: str,
    meta: dict | None = None,
) -> Path:
    reports_dir = Path(config.REPORTS_DIR) / user_id
    reports_dir.mkdir(parents=True, exist_ok=True)
    path = reports_dir / f"{session_id}.json"
    payload = {"case": case, "meta": meta or {}, "report": report.model_dump()}
    path.write_text(json.dumps(payload, indent=2))
    return path
