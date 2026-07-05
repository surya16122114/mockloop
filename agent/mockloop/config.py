import os

from dotenv import load_dotenv

load_dotenv()

# Model routing: one model per job.
# Interviewer runs in the realtime voice loop -> fast time-to-first-token matters.
# Evaluator runs async after turns/interview -> judgment quality matters, latency doesn't.
INTERVIEWER_MODEL = os.getenv("INTERVIEWER_MODEL", "claude-sonnet-5")
EVALUATOR_MODEL = os.getenv("EVALUATOR_MODEL", "claude-opus-4-8")
RAPID_FIRE_MODEL = os.getenv("RAPID_FIRE_MODEL", "claude-haiku-4-5")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "") or os.getenv("GEMINI_API_KEY", "")
DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "")
CARTESIA_API_KEY = os.getenv("CARTESIA_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# Per-component provider resolution: the premium stack (Claude + Deepgram +
# Cartesia) is used when its key is present; anything missing falls back to
# OpenAI so a single OPENAI_API_KEY runs the whole loop. LLM_PROVIDER
# (anthropic|google|openai) overrides resolution — the deployed app pins
# LLM_PROVIDER=google.
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "").lower() or (
    "anthropic" if ANTHROPIC_API_KEY else "google" if GOOGLE_API_KEY else "openai"
)
STT_PROVIDER = "deepgram" if DEEPGRAM_API_KEY else "openai"
TTS_PROVIDER = "cartesia" if CARTESIA_API_KEY else "openai"

# OpenAI fallback models. Interviewer choice is TTFT-benchmarked: the
# gpt-5.x reasoning minis pay ~1.8s to first token, chat-latest ~0.8s.
OPENAI_INTERVIEWER_MODEL = os.getenv("OPENAI_INTERVIEWER_MODEL", "gpt-5.3-chat-latest")
OPENAI_EVALUATOR_MODEL = os.getenv("OPENAI_EVALUATOR_MODEL", "gpt-5.5")
OPENAI_STT_MODEL = os.getenv("OPENAI_STT_MODEL", "gpt-4o-mini-transcribe")
OPENAI_TTS_MODEL = os.getenv("OPENAI_TTS_MODEL", "gpt-4o-mini-tts")
OPENAI_TTS_VOICE = os.getenv("OPENAI_TTS_VOICE", "alloy")

# Gemini models. Flash keeps the voice loop's TTFT budget; Pro takes the
# async evaluator where judgment beats latency. Overridable to gemini-3-*.
GEMINI_INTERVIEWER_MODEL = os.getenv("GEMINI_INTERVIEWER_MODEL", "gemini-2.5-flash")
GEMINI_EVALUATOR_MODEL = os.getenv("GEMINI_EVALUATOR_MODEL", "gemini-2.5-pro")

# Ops agents (customer success, support, growth) run async off the hot path;
# routed by LLM_PROVIDER like everything else, one cheap model per provider.
OPS_MODEL_ANTHROPIC = os.getenv("OPS_MODEL_ANTHROPIC", "claude-haiku-4-5")
OPS_MODEL_GOOGLE = os.getenv("OPS_MODEL_GOOGLE", "gemini-2.5-flash")
OPS_MODEL_OPENAI = os.getenv("OPS_MODEL_OPENAI", "gpt-5.4-mini")

# Billing: Stripe Checkout with dynamic price_data — no dashboard products
# needed. Payments stay disabled (checkout 503s) until the keys are set.
STRIPE_SECRET_KEY = os.getenv("STRIPE_SECRET_KEY", "")
STRIPE_WEBHOOK_SECRET = os.getenv("STRIPE_WEBHOOK_SECRET", "")
PUBLIC_WEB_URL = os.getenv("PUBLIC_WEB_URL", "http://localhost:3000")
FREE_SESSIONS = int(os.getenv("FREE_SESSIONS", "1"))

LIVEKIT_URL = os.getenv("LIVEKIT_URL", "ws://localhost:7880")
LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "devkey")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "secret")

CARTESIA_VOICE_ID = os.getenv(
    "CARTESIA_VOICE_ID", "79a125e8-cd45-4c13-8a67-188112f4dd22"
)

# Semantic end-of-turn detection (local smart-turn ONNX model) on top of
# stage-aware VAD patience. Set SMART_TURN=0 if turn-taking misbehaves.
SMART_TURN = os.getenv("SMART_TURN", "1") == "1"

REPORTS_DIR = os.getenv("REPORTS_DIR", os.path.join(os.path.dirname(__file__), "..", "reports"))
