"""Resume pipeline: file -> text -> claims graph.

The claims graph is the interview plan: every project and employment stint
with its claims and the probes (hardest fair questions) an interviewer
would attack them with. Stored locally; feeds the behavioral round, the
home screen attack-surface cards, and the evaluator.
"""

import json
from pathlib import Path

from pydantic import BaseModel, Field

from mockloop import config

PROFILE_DIR = Path(__file__).parent.parent / "profile"


def _claims_path(user_id: str) -> Path:
    return PROFILE_DIR / user_id / "claims.json"


class ProjectClaim(BaseModel):
    name: str
    summary: str = Field(description="One sentence, in plain words")
    technologies: list[str]
    claims: list[str] = Field(
        description="Concrete claims made about this project, close to verbatim"
    )
    probes: list[str] = Field(
        description=(
            "The 2-3 hardest fair questions an interviewer should ask about "
            "this project: what broke, why X over Y, challenge any number"
        )
    )


class Employment(BaseModel):
    company: str
    role: str
    duration: str
    highlights: list[str]
    probes: list[str]


class ClaimsGraph(BaseModel):
    name: str | None = None
    headline: str | None = Field(
        default=None, description="Their current role/positioning in one line"
    )
    skills: list[str]
    projects: list[ProjectClaim]
    employment: list[Employment]


EXTRACTOR_PROMPT = """You are a bar-raiser preparing to interview this
candidate. Read their resume and build the interview plan:
- Extract every project and employment stint with the concrete claims made
  (stay close to the resume's own words — these get quoted back later).
- For each, write the 2-3 hardest FAIR probes: what broke in production,
  why this technology over the obvious alternative, defend any quantified
  claim, what they'd redo. Probes must be answerable by someone who truly
  did the work and painful for someone who didn't.
Do not invent anything not grounded in the resume text."""


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    if suffix == ".docx":
        from docx import Document

        return "\n".join(p.text for p in Document(str(path)).paragraphs)
    return path.read_text(errors="ignore")


async def extract_claims(resume_text: str) -> ClaimsGraph:
    if config.LLM_PROVIDER == "anthropic":
        from anthropic import AsyncAnthropic

        response = await AsyncAnthropic().messages.parse(
            model=config.EVALUATOR_MODEL,
            max_tokens=16000,
            thinking={"type": "adaptive"},
            system=EXTRACTOR_PROMPT,
            messages=[{"role": "user", "content": resume_text}],
            output_format=ClaimsGraph,
        )
        return response.parsed_output

    if config.LLM_PROVIDER == "google":
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=config.GOOGLE_API_KEY)
        response = await client.aio.models.generate_content(
            model=config.GEMINI_EVALUATOR_MODEL,
            contents=resume_text,
            config=types.GenerateContentConfig(
                system_instruction=EXTRACTOR_PROMPT,
                response_mime_type="application/json",
                response_schema=ClaimsGraph,
            ),
        )
        graph = response.parsed
        if not isinstance(graph, ClaimsGraph):
            raise RuntimeError("claims extraction returned nothing (blocked?)")
        return graph

    from openai import AsyncOpenAI

    response = await AsyncOpenAI().chat.completions.parse(
        model=config.OPENAI_EVALUATOR_MODEL,
        messages=[
            {"role": "system", "content": EXTRACTOR_PROMPT},
            {"role": "user", "content": resume_text},
        ],
        response_format=ClaimsGraph,
    )
    graph = response.choices[0].message.parsed
    if graph is None:
        raise RuntimeError("claims extraction returned nothing")
    return graph


def save_claims(graph: ClaimsGraph, user_id: str) -> Path:
    path = _claims_path(user_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(graph.model_dump(), indent=2))
    return path


def load_claims(user_id: str) -> ClaimsGraph | None:
    path = _claims_path(user_id)
    if not path.exists():
        return None
    return ClaimsGraph.model_validate(json.loads(path.read_text()))


def claims_briefing(graph: ClaimsGraph) -> str:
    """Render the claims graph as an interviewer briefing block."""
    lines: list[str] = []
    if graph.headline:
        lines.append(f"Candidate: {graph.name or 'the candidate'} — {graph.headline}")
    for p in graph.projects:
        lines.append(f"\nPROJECT: {p.name} — {p.summary}")
        lines.append(f"  Stack: {', '.join(p.technologies)}")
        for c in p.claims:
            lines.append(f"  Claim: {c}")
        for q in p.probes:
            lines.append(f"  Probe: {q}")
    for e in graph.employment:
        lines.append(f"\nEMPLOYMENT: {e.role} at {e.company} ({e.duration})")
        for h in e.highlights:
            lines.append(f"  Claim: {h}")
        for q in e.probes:
            lines.append(f"  Probe: {q}")
    return "\n".join(lines)
