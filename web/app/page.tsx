"use client";

import {
  LiveKitRoom,
  RoomAudioRenderer,
  useVoiceAssistant,
} from "@livekit/components-react";
import { useCallback, useEffect, useState } from "react";

const AGENT_SERVER =
  process.env.NEXT_PUBLIC_AGENT_SERVER ?? "http://localhost:8000";

type Session = {
  url: string;
  token: string;
  session_id: string;
  interviewer: string;
  company: string;
};

type Competency = { competency: string; score: number; rationale: string };
type Report = {
  summary: string;
  readiness_score: number;
  strengths: string[];
  gaps: string[];
  competencies: Competency[];
  next_drills: string[];
};

const MODES = [
  {
    key: "dsa",
    title: "Verbal DSA round",
    desc: "Talk through one algorithm problem out loud — hint ladder, no code.",
    enabled: true,
  },
  {
    key: "rapid",
    title: "Rapid concept check",
    desc: "Quick-fire spoken concept questions with a verbal scorecard (~8 min).",
    enabled: true,
  },
  {
    key: "full",
    title: "Full interview",
    desc: "Intro → coding → design → feedback (~60 min).",
    enabled: false,
  },
  {
    key: "topics",
    title: "Topic knowledge check",
    desc: "Pick topics — laddered from warm-up to deep.",
    enabled: false,
  },
];

const COMPANIES = [
  { key: "google", label: "Google", who: "with Maya", dot: "#4f8cff" },
  { key: "amazon", label: "Amazon", who: "with Ray", dot: "#ff9900" },
  { key: "microsoft", label: "Microsoft", who: "with Ingrid", dot: "#7fba00" },
  { key: "meta", label: "Meta", who: "with Leo", dot: "#0082fb" },
  { key: "netflix", label: "Netflix", who: "with Zara", dot: "#e50914" },
  { key: "bigtech", label: "Big Tech", who: "with Alex", dot: "#a78bfa" },
];

const LEVELS = ["L3 · New grad / SDE I", "L4 · SDE II", "L5 · Senior"];
const ROLES = ["Backend", "Frontend", "Full-stack", "ML"];

function InterviewerState() {
  const { state } = useVoiceAssistant();
  return <div className="speaking">{state ?? "connecting"}</div>;
}

function ReportView({
  sessionId,
  onDone,
}: {
  sessionId: string;
  onDone: () => void;
}) {
  const [report, setReport] = useState<Report | null>(null);
  const [gaveUp, setGaveUp] = useState(false);

  useEffect(() => {
    let cancelled = false;
    let tries = 0;
    const poll = async () => {
      while (!cancelled && tries < 30) {
        tries += 1;
        try {
          const res = await fetch(`${AGENT_SERVER}/report/${sessionId}`);
          if (res.ok) {
            const data = await res.json();
            if (!cancelled) setReport(data.report);
            return;
          }
        } catch {}
        await new Promise((r) => setTimeout(r, 3000));
      }
      if (!cancelled) setGaveUp(true);
    };
    poll();
    return () => {
      cancelled = true;
    };
  }, [sessionId]);

  if (!report && !gaveUp) {
    return (
      <main>
        <h1>Writing your report…</h1>
        <p className="sub">
          The evaluator is scoring your transcript against the rubric. This
          usually takes under a minute.
        </p>
      </main>
    );
  }
  if (!report) {
    return (
      <main>
        <h1>No report this time</h1>
        <p className="sub">
          The session was too short to score — a few exchanges are needed
          before the rubric means anything.
        </p>
        <button className="primary" onClick={onDone}>
          Back to setup
        </button>
      </main>
    );
  }
  return (
    <main className="report">
      <h1>
        Readiness: <span className="score">{report.readiness_score}/100</span>
      </h1>
      <p className="sub">{report.summary}</p>
      <div className="comps">
        {report.competencies.map((c) => (
          <div key={c.competency} className="comp">
            <span>{c.competency.replace("_", " ")}</span>
            <strong>{c.score}/5</strong>
          </div>
        ))}
      </div>
      {report.gaps.length > 0 && (
        <>
          <div className="section-label">Work on</div>
          <ul>
            {report.gaps.map((g) => (
              <li key={g}>{g}</li>
            ))}
          </ul>
        </>
      )}
      {report.next_drills.length > 0 && (
        <>
          <div className="section-label">Next drills</div>
          <ul>
            {report.next_drills.map((d) => (
              <li key={d}>{d}</li>
            ))}
          </ul>
        </>
      )}
      <button className="primary" onClick={onDone}>
        New session
      </button>
    </main>
  );
}

export default function Home() {
  const [mode, setMode] = useState("dsa");
  const [company, setCompany] = useState("bigtech");
  const [level, setLevel] = useState(LEVELS[0]);
  const [role, setRole] = useState(ROLES[0]);
  const [session, setSession] = useState<Session | null>(null);
  const [endedSession, setEndedSession] = useState<string | null>(null);
  const [status, setStatus] = useState("");

  const start = useCallback(async () => {
    setStatus("Setting up your session…");
    try {
      const res = await fetch(`${AGENT_SERVER}/session`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode, company, level, role }),
      });
      if (!res.ok) throw new Error(`agent server returned ${res.status}`);
      setSession(await res.json());
      setStatus("");
    } catch (err) {
      setStatus(
        `Could not reach the agent server at ${AGENT_SERVER} — is it running? (${err})`
      );
    }
  }, [mode, company, level, role]);

  const hangUp = useCallback(() => {
    if (session) setEndedSession(session.session_id);
    setSession(null);
  }, [session]);

  if (endedSession) {
    return (
      <ReportView sessionId={endedSession} onDone={() => setEndedSession(null)} />
    );
  }

  if (session) {
    return (
      <main>
        <h1>
          {session.interviewer} · {session.company}
        </h1>
        <LiveKitRoom
          serverUrl={session.url}
          token={session.token}
          connect
          audio
          video={false}
          onDisconnected={hangUp}
        >
          <InterviewerState />
          <RoomAudioRenderer />
        </LiveKitRoom>
        <p className="sub">
          Think out loud — silence reads as thinking, talking over the
          interviewer is allowed.
        </p>
        <button className="primary" onClick={hangUp}>
          End interview
        </button>
      </main>
    );
  }

  return (
    <main className="setup">
      <h1>Set up your session</h1>
      <p className="sub">Pick a mode, choose your interviewer, start talking.</p>

      <div className="section-label">1 · Mode</div>
      <div className="grid grid2">
        {MODES.map((m) => (
          <button
            key={m.key}
            className={`card ${mode === m.key ? "selected" : ""} ${m.enabled ? "" : "disabled"}`}
            onClick={() => m.enabled && setMode(m.key)}
            disabled={!m.enabled}
          >
            <div className="card-title">
              {m.title} {!m.enabled && <span className="badge">soon</span>}
            </div>
            <div className="card-desc">{m.desc}</div>
          </button>
        ))}
      </div>

      <div className="section-label">2 · Company panel</div>
      <div className="grid grid3">
        {COMPANIES.map((c) => (
          <button
            key={c.key}
            className={`card ${company === c.key ? "selected" : ""}`}
            onClick={() => setCompany(c.key)}
          >
            <div className="card-title">
              <span className="dot" style={{ background: c.dot }} /> {c.label}
            </div>
            <div className="card-desc">{c.who}</div>
          </button>
        ))}
      </div>

      <div className="section-label">3 · Details</div>
      <div className="row">
        <label>
          Level
          <select value={level} onChange={(e) => setLevel(e.target.value)}>
            {LEVELS.map((l) => (
              <option key={l}>{l}</option>
            ))}
          </select>
        </label>
        <label>
          Role
          <select value={role} onChange={(e) => setRole(e.target.value)}>
            {ROLES.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </label>
      </div>

      <button className="primary wide" onClick={start}>
        Start session
      </button>
      {status && <div className="status">{status}</div>}
    </main>
  );
}
