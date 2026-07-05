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
DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY", "")
CARTESIA_API_KEY = os.getenv("CARTESIA_API_KEY", "")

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
