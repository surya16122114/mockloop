"""Interview state machine.

Each stage carries its own conversational goal and its own turn-taking
patience: rapid stages cut in quickly after silence, problem-solving stages
give the candidate room to think. The voice pipeline reads `stop_secs` off
the active stage and applies it to VAD endpointing on every transition.
"""

import time
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Stage:
    name: str
    goal: str
    # Seconds of silence before the interviewer may take the turn.
    stop_secs: float
    # Soft time budget; the orchestrator nudges the interviewer to move on.
    max_minutes: float


DSA_LOOP: tuple[Stage, ...] = (
    Stage(
        name="intro",
        goal=(
            "Greet the candidate briefly, introduce yourself, and explain the "
            "round: one algorithm problem, talked through out loud, ~30 minutes. "
            "Ask if they're ready, then STOP and wait for their reply. Only "
            "advance after they have responded."
        ),
        stop_secs=0.8,
        max_minutes=2,
    ),
    Stage(
        name="problem",
        goal=(
            "Present the problem statement conversationally. Do NOT read it like "
            "a document — describe it the way a human interviewer would, with a "
            "small concrete example. Then stop and let them digest."
        ),
        stop_secs=1.2,
        max_minutes=3,
    ),
    Stage(
        name="clarification",
        goal=(
            "Answer clarifying questions about inputs, edge cases, and "
            "constraints. Volunteer nothing they didn't ask about. If they ask "
            "no questions, gently probe whether they've considered edge cases."
        ),
        stop_secs=1.5,
        max_minutes=4,
    ),
    Stage(
        name="approach",
        goal=(
            "Let the candidate reason toward an approach out loud. This is the "
            "heart of the round: stay quiet while they think, interject only to "
            "correct a factual misunderstanding of the problem or when they ask "
            "you something. Use the hint ladder if they are stuck: level 1 is a "
            "nudging question, level 2 names the relevant technique family, "
            "level 3 outlines the approach. Never write the solution for them. "
            "Push back on complexity claims: ask them to justify time and space."
        ),
        stop_secs=2.5,
        max_minutes=15,
    ),
    Stage(
        name="walkthrough",
        goal=(
            "Have them walk through their solution on a concrete example, "
            "including at least one edge case. Probe anything hand-waved. Ask "
            "one follow-up variation if time allows."
        ),
        stop_secs=2.0,
        max_minutes=6,
    ),
    Stage(
        name="wrapup",
        goal=(
            "Wrap up warmly: thank them, tell them a written feedback report "
            "with rubric scores is being prepared, and say goodbye. Keep it "
            "under thirty seconds of speech."
        ),
        stop_secs=0.8,
        max_minutes=1,
    ),
)


RAPID_LOOP: tuple[Stage, ...] = (
    Stage(
        name="intro",
        goal=(
            "Greet the candidate in one breath: this is a rapid-fire concept "
            "round — quick spoken questions, short answers, no code. Ask if "
            "they're ready and wait for their reply before advancing."
        ),
        stop_secs=0.8,
        max_minutes=1,
    ),
    Stage(
        name="rapid_fire",
        goal=(
            "Ask your prepared concept questions ONE at a time, in order. "
            "After each answer give a one-sentence verdict — confirm what was "
            "right, name what was missed — then immediately ask the next "
            "question. No teaching mid-round, no multi-part questions. If an "
            "answer rambles past a minute, cut in politely and move on."
        ),
        stop_secs=1.0,
        max_minutes=8,
    ),
    Stage(
        name="wrapup",
        goal=(
            "Give a 30-second verbal scorecard: which topics were solid, which "
            "to review. Mention the written report, thank them, and say "
            "goodbye."
        ),
        stop_secs=0.8,
        max_minutes=1,
    ),
)


BEHAVIORAL_LOOP: tuple[Stage, ...] = (
    Stage(
        name="intro",
        goal=(
            "Greet the candidate: this round is about their background and "
            "the work on their resume, ~20 minutes, conversational. Ask if "
            "they're ready and wait for their reply before advancing."
        ),
        stop_secs=0.8,
        max_minutes=1,
    ),
    Stage(
        name="background",
        goal=(
            "Ask them to walk you through their current role and what they "
            "actually build day to day. Listen for specifics; if you get "
            "buzzwords, ask for one concrete example."
        ),
        stop_secs=2.0,
        max_minutes=4,
    ),
    Stage(
        name="project_deep_dive",
        goal=(
            "Pick the project from your briefing with the richest probes and "
            "go deep: what it does, the hardest technical decision, what "
            "broke or nearly broke, what they'd redo. Use the STAR shape — "
            "situation, task, action, result — and pull them back to their "
            "own actions ('what did YOU do') whenever they drift to 'we'."
        ),
        stop_secs=2.5,
        max_minutes=10,
    ),
    Stage(
        name="cross_exam",
        goal=(
            "Cross-examine the claims in your briefing: pick two probes from "
            "different items and press them. Challenge one design choice "
            "against its obvious alternative and one claim's substance. Stay "
            "fair and warm — the goal is depth, not gotchas."
        ),
        stop_secs=2.5,
        max_minutes=6,
    ),
    Stage(
        name="wrapup",
        goal=(
            "Thank them, mention the written report, and close warmly in "
            "under thirty seconds."
        ),
        stop_secs=0.8,
        max_minutes=1,
    ),
)


FULL_LOOP: tuple[Stage, ...] = (
    Stage(
        name="intro",
        goal=(
            "Greet the candidate and set the agenda: this is a full loop — a "
            "few minutes on their background, then a coding problem talked "
            "through out loud, then a system design discussion, about "
            "forty-five minutes total. Ask if they're ready and wait for "
            "their reply before advancing."
        ),
        stop_secs=0.8,
        max_minutes=2,
    ),
    Stage(
        name="background",
        goal=(
            "Behavioral section, ~8 minutes. If you have a candidate "
            "briefing, pick its single richest probe and go deep on that one "
            "story — situation, their own actions, result, what broke. No "
            "briefing: ask about the most technically interesting thing they "
            "built recently and press for specifics."
        ),
        stop_secs=2.0,
        max_minutes=8,
    ),
    Stage(
        name="coding",
        goal=(
            "Coding section, ~15 minutes. Present the prepared problem "
            "conversationally, let them clarify, then let them reason to an "
            "approach out loud. Use the hint ladder only when they're stuck. "
            "Push for complexity justification and one edge-case walkthrough. "
            "Time-box firmly: if fifteen minutes pass, wrap the section and "
            "move on."
        ),
        stop_secs=2.5,
        max_minutes=15,
    ),
    Stage(
        name="design",
        goal=(
            "System design section, ~15 minutes. Present the prepared design "
            "prompt. Mention they can sketch on the whiteboard and that you "
            "can see it. Expect requirements first, then components, then go "
            "deep on ONE component using the probe points. React to "
            "whiteboard updates when they appear in the conversation."
        ),
        stop_secs=2.5,
        max_minutes=15,
    ),
    Stage(
        name="wrapup",
        goal=(
            "Thank them, tell them the written debrief covers all three "
            "sections, and close warmly in under thirty seconds."
        ),
        stop_secs=0.8,
        max_minutes=1,
    ),
)


@dataclass
class StageManager:
    stages: tuple[Stage, ...] = DSA_LOOP
    index: int = 0
    entered_at: float = field(default_factory=time.monotonic)
    hints_given: int = 0

    @property
    def current(self) -> Stage:
        return self.stages[self.index]

    @property
    def is_last(self) -> bool:
        return self.index >= len(self.stages) - 1

    def minutes_in_stage(self) -> float:
        return (time.monotonic() - self.entered_at) / 60.0

    def overtime(self) -> bool:
        return self.minutes_in_stage() > self.current.max_minutes

    def advance(self) -> Stage:
        if not self.is_last:
            self.index += 1
            self.entered_at = time.monotonic()
        return self.current

    def stage_instruction(self) -> str:
        stage = self.current
        nudge = ""
        if self.overtime():
            nudge = (
                " You are over the time budget for this stage — steer the "
                "conversation toward wrapping this stage up now."
            )
        return (
            f"CURRENT STAGE: {stage.name}. {stage.goal}{nudge} When this "
            "stage's goal is met, call the advance_stage tool to move on."
        )
