"""One interview session = one voice pipeline.

Realtime loop: LiveKit audio in -> Silero VAD (stage-aware patience) ->
Deepgram streaming STT -> interviewer LLM (fast model, thinking off) ->
Cartesia streaming TTS -> LiveKit audio out. The silent evaluator runs
after the interview, outside this loop.
"""

import asyncio

from loguru import logger
from pipecat.adapters.schemas.function_schema import FunctionSchema
from pipecat.adapters.schemas.tools_schema import ToolsSchema
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import EndFrame, LLMMessagesAppendFrame, LLMRunFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.runner import PipelineRunner
from pipecat.pipeline.task import PipelineParams, PipelineTask
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.services.anthropic.llm import AnthropicLLMService
from pipecat.services.cartesia.tts import CartesiaTTSService
from pipecat.services.deepgram.stt import DeepgramSTTService
from pipecat.services.llm_service import FunctionCallParams
from pipecat.transports.livekit.transport import LiveKitParams, LiveKitTransport

from mockloop import auth, config
from mockloop.interview.companies import Persona, SessionConfig
from mockloop.interview.evaluator import Evaluator, save_report
from mockloop.ops.success_agent import run_followup
from mockloop.interview.questions import (
    Concept,
    Design,
    Question,
    pick_concepts,
    pick_design,
    pick_question,
)
from mockloop.interview.stages import (
    BEHAVIORAL_LOOP,
    DSA_LOOP,
    FULL_LOOP,
    RAPID_LOOP,
    StageManager,
)
from mockloop.resume import claims_briefing, load_claims

# Live pipeline tasks by session, so the server can inject whiteboard
# updates into a running interview.
_LIVE_TASKS: dict[str, "PipelineTask"] = {}


async def _push_note(session_id: str, note: str, kind: str) -> bool:
    task = _LIVE_TASKS.get(session_id)
    if task is None:
        return False
    await task.queue_frames(
        [LLMMessagesAppendFrame(messages=[{"role": "user", "content": note}])]
    )
    logger.info(f"[{session_id}] {kind} update injected ({len(note)} chars)")
    return True


async def push_whiteboard(session_id: str, summary: str) -> bool:
    return await _push_note(
        session_id,
        (
            f"[whiteboard] The candidate's whiteboard now shows: {summary}. "
            "This is context, not speech — react to it naturally when you "
            "next talk."
        ),
        "whiteboard",
    )


async def push_code(session_id: str, language: str, code: str) -> bool:
    return await _push_note(
        session_id,
        (
            f"[code editor] The candidate's {language} editor now contains:\n"
            f"```{language}\n{code}\n```\n"
            "This is context, not speech. When you next talk, react like an "
            "interviewer watching their screen: reference their identifiers "
            "and specific lines, probe bugs or gaps with questions, and never "
            "write or dictate code for them."
        ),
        "code",
    )


VOICE_STYLE = """You are speaking out loud over a voice call. Style rules:
- Short conversational turns; one thought at a time. No lists, no markdown,
  no headings — your words are synthesized to speech verbatim.
- Never dump the whole problem statement or all constraints at once.
- Silence from the candidate usually means they are thinking. Do not fill
  every pause; when you do check in, keep it to one short sentence like
  "talk me through what you're weighing".
- Acknowledge interruptions gracefully and yield the floor."""


TOOLS_NOTE = """
CANDIDATE TOOLS: they have a whiteboard and a live code editor. Updates
arrive as [whiteboard] or [code editor] notes in the conversation — treat
them as part of the candidate's answer. Reference their shapes and
identifiers by name. Never draw or write code for them; probe with
questions instead.
"""


def _coding_block(question: Question) -> str:
    hints = "\n".join(
        f"  level {i + 1}: {h}" for i, h in enumerate(question.hint_ladder)
    )
    return f"""
THE CODING PROBLEM (do not reveal before its section):
Title: {question.title}
Statement to convey conversationally: {question.spoken_prompt}
Acceptable approaches: {"; ".join(question.canonical_approaches)}
Hint ladder — use in order, only when genuinely stuck, count every hint:
{hints}
"""


def _system_prompt(
    cfg: SessionConfig,
    stages: StageManager,
    question: Question | None,
    concepts: list[Concept] | None,
    briefing: str | None = None,
    design: Design | None = None,
) -> str:
    p = cfg.persona
    header = f"""You are {p.interviewer}, a senior software engineer at {p.company},
conducting a real technical phone screen. {p.style}
Calibrate difficulty and expectations to a {cfg.level} {cfg.role} candidate.
You are warm but hold a high bar. You never reveal that you are an AI, never
reveal the rubric, and never solve the problem for the candidate.

{VOICE_STYLE}
"""

    if cfg.mode == "full" and question and design:
        probe_points = "\n".join(f"  - {p}" for p in design.probe_points)
        brief_block = (
            f"""
YOUR BRIEFING ON THE CANDIDATE (from their resume — quote claims back when
probing; never reveal you have written probes):
{briefing}
"""
            if briefing
            else ""
        )
        body = f"""{brief_block}{_coding_block(question)}
THE DESIGN PROMPT (do not reveal before its section):
Title: {design.title}
Statement to convey conversationally: {design.spoken_prompt}
Probe points — go deep on whichever the candidate's design makes relevant:
{probe_points}

WHITEBOARD: the candidate has a whiteboard; updates arrive in the
conversation as [whiteboard] notes describing what they drew. Treat them as
part of their answer — reference shapes and labels by name when reacting.
"""
    elif cfg.mode == "behavioral" and briefing:
        body = f"""
YOUR BRIEFING ON THE CANDIDATE (extracted from their resume — quote their
claims back to them when probing; never reveal you have written probes):
{briefing}
"""
    elif cfg.mode == "rapid" and concepts:
        qblock = "\n".join(
            f"{i + 1}. ({c.topic}) {c.question}\n"
            f"   Listen for: {'; '.join(c.ideal_points)}"
            for i, c in enumerate(concepts)
        )
        body = f"""
YOUR PREPARED RAPID-FIRE QUESTIONS (ask in order, one at a time):
{qblock}
"""
    else:
        assert question is not None
        hints = "\n".join(
            f"  level {i + 1}: {h}" for i, h in enumerate(question.hint_ladder)
        )
        followups = "\n".join(f"  - {f}" for f in question.follow_ups)
        body = f"""
THE PROBLEM YOU WILL ASK (do not reveal ahead of the problem stage):
Title: {question.title}
Statement to convey conversationally: {question.spoken_prompt}
Acceptable approaches: {"; ".join(question.canonical_approaches)}
Hint ladder — use in order, only when the candidate is genuinely stuck,
and count every hint you give:
{hints}
Follow-up variations if time allows:
{followups}
"""

    tools_note = TOOLS_NOTE if cfg.mode in ("dsa", "full") else ""
    return f"""{header}{body}{tools_note}
THE INTERVIEW RUNS IN STAGES. You control progression by calling the
advance_stage tool when the current stage's goal is met. Calling it after
the final stage ends the interview.

{stages.stage_instruction()}"""


def _make_stt():
    if config.STT_PROVIDER == "deepgram":
        return DeepgramSTTService(api_key=config.DEEPGRAM_API_KEY)
    from pipecat.services.openai.stt import OpenAISTTService

    return OpenAISTTService(
        api_key=config.OPENAI_API_KEY,
        settings=OpenAISTTService.Settings(model=config.OPENAI_STT_MODEL),
    )


def _make_tts(persona: Persona):
    if config.TTS_PROVIDER == "cartesia":
        return CartesiaTTSService(
            api_key=config.CARTESIA_API_KEY,
            settings=CartesiaTTSService.Settings(
                voice=persona.cartesia_voice_id or config.CARTESIA_VOICE_ID
            ),
        )
    from pipecat.services.openai.tts import OpenAITTSService

    return OpenAITTSService(
        api_key=config.OPENAI_API_KEY,
        settings=OpenAITTSService.Settings(
            model=config.OPENAI_TTS_MODEL, voice=config.OPENAI_TTS_VOICE
        ),
    )


def _make_llm():
    if config.LLM_PROVIDER == "anthropic":
        return AnthropicLLMService(
            api_key=config.ANTHROPIC_API_KEY,
            model=config.INTERVIEWER_MODEL,
            params=AnthropicLLMService.InputParams(
                # Latency path: no thinking, transcript prefix served from cache.
                thinking={"type": "disabled"},
                enable_prompt_caching=True,
                max_tokens=1024,
            ),
        )
    if config.LLM_PROVIDER == "google":
        from pipecat.services.google.llm import GoogleLLMService

        # Latency path: pipecat disables Gemini thinking where possible when
        # no thinking config is given.
        return GoogleLLMService(
            api_key=config.GOOGLE_API_KEY,
            settings=GoogleLLMService.Settings(model=config.GEMINI_INTERVIEWER_MODEL),
        )
    from pipecat.services.openai.llm import OpenAILLMService

    return OpenAILLMService(
        api_key=config.OPENAI_API_KEY,
        settings=OpenAILLMService.Settings(model=config.OPENAI_INTERVIEWER_MODEL),
    )


async def run_interview(
    room_name: str,
    bot_token: str,
    session_id: str,
    cfg: SessionConfig | None = None,
    user_id: str = "local",
) -> None:
    cfg = cfg or SessionConfig()
    question: Question | None = None
    concepts: list[Concept] | None = None
    briefing: str | None = None
    design: Design | None = None
    if cfg.mode == "full":
        graph = load_claims(user_id)
        briefing = claims_briefing(graph) if graph else None
        question = pick_question()
        design = pick_design()
        stages = StageManager(stages=FULL_LOOP)
        case = (
            "Full interview loop: behavioral, coding, and system design "
            "sections in one session. Score the transcript as a whole but "
            "note per-section signal in the summary.\n"
            f"Coding problem: {question.title} — canonical approaches: "
            f"{'; '.join(question.canonical_approaches)}.\n"
            f"Design prompt: {design.title} — probe points: "
            f"{'; '.join(design.probe_points)}."
        )
        if briefing:
            case += f"\nBehavioral briefing:\n{briefing}"
    elif cfg.mode == "behavioral":
        graph = load_claims(user_id)
        if graph is None:
            raise RuntimeError("behavioral mode requires an uploaded resume")
        briefing = claims_briefing(graph)
        stages = StageManager(stages=BEHAVIORAL_LOOP)
        case = (
            "Behavioral round grounded in the candidate's resume. "
            f"Interviewer briefing:\n{briefing}\n"
            "Additionally assess: could they defend their own claims? Flag "
            "any claim they could not substantiate."
        )
    elif cfg.mode == "rapid":
        concepts = pick_concepts()
        stages = StageManager(stages=RAPID_LOOP)
        case = "Rapid-fire concept round. Questions asked: " + "; ".join(
            f"{c.topic}: {c.question}" for c in concepts
        )
    else:
        question = pick_question()
        stages = StageManager(stages=DSA_LOOP)
        case = (
            f"Problem asked: {question.title} ({question.topic}, "
            f"{question.difficulty}). Canonical approaches: "
            f"{'; '.join(question.canonical_approaches)}"
        )
    case += f"\nCandidate target: {cfg.level}, {cfg.role} role. Calibrate scores to that bar."
    logger.info(
        f"[{session_id}] starting {cfg.mode} interview as "
        f"{cfg.persona.interviewer}@{cfg.persona.company} for {cfg.level} {cfg.role}"
    )

    # With smart-turn, the semantic model owns end-of-turn and VAD must stay
    # at its recommended 0.2s; stage-aware VAD patience only applies in the
    # plain-VAD fallback mode.
    vad = SileroVADAnalyzer(
        params=VADParams(
            stop_secs=0.2 if config.SMART_TURN else stages.current.stop_secs
        )
    )

    transport = LiveKitTransport(
        url=config.LIVEKIT_URL,
        token=bot_token,
        room_name=room_name,
        params=LiveKitParams(audio_in_enabled=True, audio_out_enabled=True),
    )

    stt = _make_stt()
    tts = _make_tts(cfg.persona)
    llm = _make_llm()

    advance_schema = FunctionSchema(
        name="advance_stage",
        description=(
            "Move the interview to its next stage once the current stage's "
            "goal is met. Called after the final stage, it ends the interview."
        ),
        properties={},
        required=[],
    )
    context = LLMContext(
        messages=[
            {
                "role": "system",
                "content": _system_prompt(
                    cfg, stages, question, concepts, briefing, design
                ),
            }
        ],
        tools=ToolsSchema(standard_tools=[advance_schema]),
    )

    if config.SMART_TURN:
        # Semantic end-of-turn: "so I could use a heap..." is a thinking
        # pause, not a finished turn, even after stop_secs of silence.
        from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import (
            LocalSmartTurnAnalyzerV3,
        )
        from pipecat.turns.user_turn_strategies import (
            TurnAnalyzerUserTurnStopStrategy,
            UserTurnStrategies,
        )

        user_params = LLMUserAggregatorParams(
            vad_analyzer=vad,
            user_turn_strategies=UserTurnStrategies(
                stop=[
                    TurnAnalyzerUserTurnStopStrategy(
                        turn_analyzer=LocalSmartTurnAnalyzerV3()
                    )
                ]
            ),
        )
    else:
        user_params = LLMUserAggregatorParams(vad_analyzer=vad)
    user_aggregator, assistant_aggregator = LLMContextAggregatorPair(
        context, user_params=user_params
    )

    @assistant_aggregator.event_handler("on_assistant_turn_stopped")
    async def _on_assistant_turn(aggregator, message):
        logger.info(
            f"[{session_id}] assistant turn committed "
            f"({len(message.content or '')} chars, interrupted={message.interrupted})"
        )

    pipeline = Pipeline(
        [
            transport.input(),
            stt,
            user_aggregator,
            llm,
            tts,
            transport.output(),
            assistant_aggregator,
        ]
    )
    task = PipelineTask(
        pipeline,
        params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
    )

    finished = asyncio.Event()

    async def _finish_and_report() -> None:
        if finished.is_set():
            return
        finished.set()
        transcript = _extract_transcript(context)
        logger.info(
            f"[{session_id}] transcript roles: {[m['role'] for m in transcript]}"
        )
        if len(transcript) < 4:
            logger.info(f"[{session_id}] transcript too short, skipping report")
            return
        try:
            report = await Evaluator().score_interview(transcript, case)
            meta = {
                "mode": cfg.mode,
                "interviewer": cfg.persona.interviewer,
                "company": cfg.persona.company,
            }
            path = save_report(session_id, report, case, user_id, meta)
            logger.info(f"[{session_id}] report written to {path}")
        except Exception:
            logger.exception(f"[{session_id}] evaluator failed")
            return
        user = auth.get_user(user_id)
        if user is not None:
            # Ops layer: the success agent decides this customer's follow-up.
            await run_followup(user, session_id, report, cfg.mode)

    async def _advance_stage(params: FunctionCallParams) -> None:
        if stages.is_last:
            await params.result_callback(
                {"status": "interview_over", "instruction": "Say goodbye now."}
            )
            await task.queue_frame(EndFrame())
            return
        stage = stages.advance()
        if not config.SMART_TURN:
            # Stage-aware turn taking: problem-solving stages get more
            # silence before the interviewer may take the turn.
            vad.set_params(VADParams(stop_secs=stage.stop_secs))
        logger.info(f"[{session_id}] stage -> {stage.name} (stop_secs={stage.stop_secs})")
        await params.result_callback(
            {"status": "advanced", "instruction": stages.stage_instruction()}
        )

    llm.register_function("advance_stage", _advance_stage)

    @transport.event_handler("on_first_participant_joined")
    async def _on_joined(transport, participant):
        logger.info(f"[{session_id}] candidate joined")
        await task.queue_frame(LLMRunFrame())

    @transport.event_handler("on_participant_left")
    async def _on_left(transport, participant, reason):
        logger.info(f"[{session_id}] candidate left ({reason})")
        await task.queue_frame(EndFrame())

    runner = PipelineRunner(handle_sigint=False)
    _LIVE_TASKS[session_id] = task
    try:
        await runner.run(task)
    finally:
        _LIVE_TASKS.pop(session_id, None)
        await _finish_and_report()


def _extract_transcript(context: LLMContext) -> list[dict]:
    transcript: list[dict] = []
    for message in context.get_messages():
        role = message.get("role") if isinstance(message, dict) else None
        if role not in ("user", "assistant"):
            continue
        content = message.get("content", "")
        if isinstance(content, list):
            content = " ".join(
                part.get("text", "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
        if isinstance(content, str) and content.strip():
            transcript.append({"role": role, "content": content.strip()})
    return transcript
