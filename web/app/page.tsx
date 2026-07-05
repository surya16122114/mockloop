"use client";

import {
  LiveKitRoom,
  RoomAudioRenderer,
  useVoiceAssistant,
} from "@livekit/components-react";
import { useCallback, useEffect, useRef, useState } from "react";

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

type Stats = {
  sessions: number;
  readiness: number | null;
  delta: number | null;
  trend: number[];
  weakest: string | null;
  weakest_avg: number | null;
};

type ClaimsGraph = {
  name: string | null;
  headline: string | null;
  skills: string[];
  projects: { name: string; summary: string; technologies: string[]; claims: string[]; probes: string[] }[];
  employment: { company: string; role: string; duration: string; highlights: string[]; probes: string[] }[];
};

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

function Sparkline({ points }: { points: number[] }) {
  if (points.length < 2) return null;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const span = max - min || 1;
  const coords = points
    .map((v, i) => {
      const x = (i / (points.length - 1)) * 140;
      const y = 26 - ((v - min) / span) * 22;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg width="100%" height="28" viewBox="0 0 140 28" aria-hidden="true">
      <polyline points={coords} fill="none" stroke="#6d7cff" strokeWidth="2" />
    </svg>
  );
}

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

function ResumeSection({
  graph,
  onGraph,
}: {
  graph: ClaimsGraph | null;
  onGraph: (g: ClaimsGraph) => void;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const upload = useCallback(
    async (file: File) => {
      setBusy(true);
      setError("");
      try {
        const form = new FormData();
        form.append("file", file);
        const res = await fetch(`${AGENT_SERVER}/resume`, {
          method: "POST",
          body: form,
        });
        if (!res.ok) {
          const detail = await res.json().catch(() => null);
          throw new Error(detail?.detail ?? `server returned ${res.status}`);
        }
        onGraph(await res.json());
      } catch (err) {
        setError(`${err}`);
      } finally {
        setBusy(false);
      }
    },
    [onGraph]
  );

  const totalClaims = graph
    ? graph.projects.reduce((n, p) => n + p.claims.length, 0) +
      graph.employment.reduce((n, e) => n + e.highlights.length, 0)
    : 0;

  const cards = graph
    ? [
        ...graph.projects.map((p) => ({
          title: p.name,
          desc: p.summary,
          probe: p.probes[0],
        })),
        ...graph.employment.map((e) => ({
          title: `${e.company}`,
          desc: `${e.role} · ${e.duration}`,
          probe: e.probes[0],
        })),
      ].slice(0, 3)
    : [];

  return (
    <>
      <div className="section-label">Your story, under cross-examination</div>
      <input
        ref={fileRef}
        type="file"
        accept=".pdf,.docx,.txt,.md"
        style={{ display: "none" }}
        onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
      />
      <div className="filecard">
        <span className="fileicon">CV</span>
        <div style={{ flex: 1 }}>
          {busy ? (
            <>
              <div className="file-title">Reading your resume like a bar-raiser…</div>
              <div className="file-sub">Extracting claims and writing probes (~30s)</div>
            </>
          ) : graph ? (
            <>
              <div className="file-title">{graph.name ?? "Resume parsed"}</div>
              <div className="file-sub">
                {graph.projects.length + graph.employment.length} items ·{" "}
                {totalClaims} claims extracted · probes ready
              </div>
            </>
          ) : (
            <>
              <div className="file-title">Upload your resume</div>
              <div className="file-sub">
                The interviewer preps from it — pdf, docx, txt. Stays on your
                machine.
              </div>
            </>
          )}
        </div>
        <button
          className="ghost"
          disabled={busy}
          onClick={() => fileRef.current?.click()}
        >
          {graph ? "Re-upload" : "Upload"}
        </button>
      </div>
      {error && <div className="status">{error}</div>}
      {cards.length > 0 && (
        <div className="grid grid3" style={{ marginTop: "0.7rem" }}>
          {cards.map((c) => (
            <div key={c.title} className="card static">
              <div className="card-title">{c.title}</div>
              <div className="card-desc">{c.desc}</div>
              {c.probe && <div className="probe">Will probe: {c.probe}</div>}
            </div>
          ))}
        </div>
      )}
    </>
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
  const [stats, setStats] = useState<Stats | null>(null);
  const [graph, setGraph] = useState<ClaimsGraph | null>(null);

  useEffect(() => {
    fetch(`${AGENT_SERVER}/stats`)
      .then((r) => (r.ok ? r.json() : null))
      .then(setStats)
      .catch(() => {});
    fetch(`${AGENT_SERVER}/resume`)
      .then((r) => (r.ok ? r.json() : null))
      .then(setGraph)
      .catch(() => {});
  }, []);

  const modes = [
    {
      key: "behavioral",
      title: "Behavioral · your resume",
      desc: graph
        ? "Cross-examined on your own projects and claims."
        : "Upload a resume above to unlock.",
      enabled: !!graph,
    },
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
      desc: "Behavioral → coding → design → feedback (~60 min).",
      enabled: false,
    },
  ];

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
      <div className="topbar">
        <span className="wordmark">mockloop</span>
        {stats?.readiness != null && (
          <span className="pill accent">readiness {stats.readiness}</span>
        )}
      </div>

      {stats && stats.sessions > 0 && (
        <div className="metrics">
          <div className="metric">
            <div className="metric-label">Readiness</div>
            <div className="metric-value">
              {stats.readiness}
              {stats.delta != null && (
                <span className={stats.delta >= 0 ? "up" : "down"}>
                  {" "}
                  {stats.delta >= 0 ? "+" : ""}
                  {stats.delta}
                </span>
              )}
            </div>
            <Sparkline points={stats.trend} />
          </div>
          <div className="metric">
            <div className="metric-label">Sessions</div>
            <div className="metric-value">{stats.sessions}</div>
          </div>
          <div className="metric">
            <div className="metric-label">Weakest signal</div>
            <div className="metric-value small">
              {stats.weakest ? stats.weakest.replace("_", " ") : "—"}
            </div>
            {stats.weakest_avg != null && (
              <div className="file-sub">{stats.weakest_avg}/5 rolling</div>
            )}
          </div>
        </div>
      )}

      <ResumeSection graph={graph} onGraph={setGraph} />

      <div className="section-label">Mode</div>
      <div className="grid grid2">
        {modes.map((m) => (
          <button
            key={m.key}
            className={`card ${mode === m.key ? "selected" : ""} ${m.enabled ? "" : "disabled"}`}
            onClick={() => m.enabled && setMode(m.key)}
            disabled={!m.enabled}
          >
            <div className="card-title">
              {m.title} {!m.enabled && m.key === "full" && <span className="badge">soon</span>}
            </div>
            <div className="card-desc">{m.desc}</div>
          </button>
        ))}
      </div>

      <div className="section-label">Company panel</div>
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

      <div className="section-label">Details</div>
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
