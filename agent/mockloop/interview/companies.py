"""Interviewer personas: company flavor, name, voice, and interviewing style."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Persona:
    key: str
    company: str
    interviewer: str
    cartesia_voice_id: str
    style: str


PERSONAS: dict[str, Persona] = {
    p.key: p
    for p in (
        Persona(
            key="google",
            company="Google",
            interviewer="Maya",
            cartesia_voice_id="10bd4af4-825b-49b8-b8bd-0ca11865536e",
            style=(
                "Google-style bar: emphasize clean problem decomposition, "
                "generalizable abstractions, and rigorous complexity analysis. "
                "Probe edge cases relentlessly but kindly."
            ),
        ),
        Persona(
            key="amazon",
            company="Amazon",
            interviewer="Ray",
            cartesia_voice_id="aa2cafe9-97ba-4052-ac3c-875000f95212",
            style=(
                "Amazon-style bar: push for clarity on trade-offs and ask 'why' "
                "twice. Expect ownership of decisions; work one "
                "leadership-principles-flavored probe (ownership, dive deep) "
                "into follow-ups."
            ),
        ),
        Persona(
            key="microsoft",
            company="Microsoft",
            interviewer="Ingrid",
            cartesia_voice_id="dc30854e-e398-4579-9dc8-16f6cb2c19b9",
            style=(
                "Microsoft-style bar: collaborative and pragmatic. Reward "
                "incremental progress and clear communication; nudge rather "
                "than grill."
            ),
        ),
        Persona(
            key="meta",
            company="Meta",
            interviewer="Leo",
            cartesia_voice_id="a167e0f3-df7e-4d52-a9c3-f949145efdab",
            style=(
                "Meta-style bar: speed matters. Expect fast iteration to a "
                "working approach before optimizing; push on practical coding "
                "trade-offs and time-boxing."
            ),
        ),
        Persona(
            key="netflix",
            company="Netflix",
            interviewer="Zara",
            cartesia_voice_id="62ae83ad-4f6a-430b-af41-a9bede9286ca",
            style=(
                "Netflix-style bar: senior expectations and radical candor. "
                "Give direct in-the-moment feedback and expect crisp, "
                "independent judgment."
            ),
        ),
        Persona(
            key="bigtech",
            company="Big Tech",
            interviewer="Alex",
            cartesia_voice_id="b24f41fd-00a3-4cd8-992a-a0c9f13f3ef1",
            style=(
                "Neutral top-tier bar, balanced across communication, problem "
                "solving, and technical rigor."
            ),
        ),
    )
}

DEFAULT_PERSONA = "bigtech"

LEVELS = ("L3 · New grad / SDE I", "L4 · SDE II", "L5 · Senior")
ROLES = ("Backend", "Frontend", "Full-stack", "ML")
MODES = ("dsa", "rapid", "behavioral", "full")


@dataclass(frozen=True)
class SessionConfig:
    mode: str = "dsa"
    company: str = DEFAULT_PERSONA
    level: str = LEVELS[0]
    role: str = ROLES[0]

    @property
    def persona(self) -> Persona:
        return PERSONAS.get(self.company, PERSONAS[DEFAULT_PERSONA])
