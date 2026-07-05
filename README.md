# MockLoop

A voice-first AI mock interviewer you talk to out loud, in real time — built as a
composed realtime pipeline, not an API wrapper.

## What makes it different

- **Full-duplex voice with barge-in** — WebRTC via LiveKit; Silero VAD detects
  speech in 30 ms frames; interrupting the interviewer cancels TTS mid-sentence.
- **Stage-aware turn-taking** — the interview state machine sets how patient the
  interviewer is per stage: quick cut-ins during intro, 2.5 s of thinking room
  during problem-solving. A local smart-turn model adds semantic end-of-turn
  detection ("so I could use a heap..." is a pause, not a finished turn).
- **Two agents, not one** — the interviewer (fast model, persona, hint ladder)
  never grades; a silent evaluator (frontier model, adaptive thinking, structured
  outputs) scores the transcript against an explicit rubric with verbatim
  evidence quotes and produces the readiness report.
- **Cost engineering** — prompt caching on the growing transcript (cache reads at
  ~0.1x input price), model routing per job.

## Model routing

Providers resolve per component: the premium stack is used when its key is
present, and anything missing falls back to OpenAI — so a single
`OPENAI_API_KEY` runs the whole loop.

| Job | Premium (per-component keys) | OpenAI fallback (one key) |
|---|---|---|
| Interviewer (voice loop) | `claude-sonnet-5`, thinking off | `gpt-5.3-chat-latest` (TTFT-benchmarked ~0.8 s; the gpt-5.x reasoning minis pay ~1.8 s) |
| Evaluator (async report) | `claude-opus-4-8`, adaptive thinking | `gpt-5.5` structured outputs |
| STT | Deepgram streaming | `gpt-4o-mini-transcribe` |
| TTS | Cartesia streaming | `gpt-4o-mini-tts` |
| Rapid-fire drills (planned) | `claude-haiku-4-5` | `gpt-5.4-nano` |

Expect noticeably snappier turn-taking on the premium path — segmented OpenAI
STT adds latency versus Deepgram's word-level streaming.

A third LLM path targets Gemini: with `GEMINI_API_KEY` set (or
`LLM_PROVIDER=google` pinned), the interviewer runs on `gemini-2.5-flash` and
the evaluator on `gemini-2.5-pro` structured outputs — models overridable via
`GEMINI_INTERVIEWER_MODEL` / `GEMINI_EVALUATOR_MODEL`. Auto-resolution order is
anthropic > google > openai; the deployed app pins `LLM_PROVIDER=google`.

## Architecture

```
Browser (Next.js + LiveKit client)
        │ WebRTC audio
LiveKit server (docker)
        │
Pipecat pipeline (agent/):
  transport.in → Silero VAD → Deepgram STT → user agg ┐
                                                      ├→ Claude (interviewer)
  transport.out ← Cartesia TTS ←──────────────────────┘
        │ on hangup / final stage
  Evaluator (Claude, structured outputs) → reports/<session>.json
```

The interviewer controls stage progression by calling an `advance_stage` tool;
each transition retunes VAD patience and injects the next stage's goal.

## Run it

Prereqs: docker, Python 3.11+, Node 18+, and at minimum an OpenAI API key
(or Anthropic + Deepgram + Cartesia keys for the lower-latency stack).

```bash
cp .env.example .env          # fill in your key(s)
docker compose up -d          # LiveKit dev server (+ redis for later)

cd agent
python3.12 -m venv .venv && .venv/bin/pip install -e .
cp ../.env .env
.venv/bin/python -m mockloop.server   # session server on :8000

cd ../web
npm install && npm run dev            # UI on :3000
```

Open http://localhost:3000, click Start interview, and talk. Hang up and fetch
your report at `GET localhost:8000/report/<session_id>`.

## Roadmap

- **M1**: code editor + sandboxed execution streamed to the interviewer as diff
  events; pgvector question bank with semantic no-repeat; interview replay
  timeline (event-sourced).
- **M2**: Elo-style readiness model across sessions; resume-grounded behavioral
  rounds; whiteboard as Excalidraw scene JSON; eval harness (persona replays,
  LLM-as-judge) in CI; per-stage latency histograms.
