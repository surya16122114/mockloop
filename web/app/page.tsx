"use client";

import {
  LiveKitRoom,
  RoomAudioRenderer,
  TrackToggle,
  useLocalParticipant,
  useRemoteParticipants,
  useSpeakingParticipants,
} from "@livekit/components-react";
import { Track } from "livekit-client";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import "@excalidraw/excalidraw/index.css";

const Excalidraw = dynamic(
  async () => (await import("@excalidraw/excalidraw")).Excalidraw,
  { ssr: false }
);
const MonacoEditor = dynamic(
  async () => (await import("@monaco-editor/react")).Editor,
  { ssr: false }
);

const CODE_LANGS = ["python", "java", "cpp", "javascript", "go"];
const CODE_STARTERS: Record<string, string> = {
  python: "# talk while you type — the interviewer is watching\n\n",
  java: "// talk while you type — the interviewer is watching\n\n",
  cpp: "// talk while you type — the interviewer is watching\n\n",
  javascript: "// talk while you type — the interviewer is watching\n\n",
  go: "// talk while you type — the interviewer is watching\n\n",
};

const AGENT_SERVER =
  process.env.NEXT_PUBLIC_AGENT_SERVER ?? "http://localhost:8000";

type Auth = { token: string; name: string };
type Billing = {
  balance: number;
  offers: { id: string; sessions: number; usd_cents: number; label: string }[];
  payments_enabled: boolean;
};
type Session = {
  url: string;
  token: string;
  session_id: string;
  interviewer: string;
  company: string;
};
type Competency = { competency: string; score: number };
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
  streak: number;
  xp: number;
};
type ClaimsGraph = {
  name: string | null;
  projects: { name: string; probes: string[] }[];
  employment: { company: string; role: string; probes: string[] }[];
};
type RecentCall = {
  session_id: string;
  readiness: number;
  interviewer: string;
  mode: string;
  at: string;
};

const COMPANIES = [
  { key: "google", label: "Google", who: "Maya", bg: "#1d2b45", fg: "#9fc3e8" },
  { key: "amazon", label: "Amazon", who: "Ray", bg: "#3a2d18", fg: "#f0c380" },
  { key: "microsoft", label: "Microsoft", who: "Ingrid", bg: "#1e3327", fg: "#9fe0b4" },
  { key: "meta", label: "Meta", who: "Leo", bg: "#1d2b45", fg: "#9fc3e8" },
  { key: "netflix", label: "Netflix", who: "Zara", bg: "#3a1d1d", fg: "#f0a3a3" },
  { key: "bigtech", label: "Big Tech", who: "Alex", bg: "#292339", fg: "#c3b3f0" },
];

const LEVELS = ["L3 · New grad / SDE I", "L4 · SDE II", "L5 · Senior"];
const ROLES = ["Backend", "Frontend", "Full-stack", "ML"];

const TAGLINES: Record<string, (has: boolean) => string> = {
  behavioral: () => "has read your resume. All of it.",
  dsa: () => "brought an algorithm problem. And opinions.",
  rapid: () => "six quick questions. No warm-up.",
  full: (has) =>
    has
      ? "the whole loop: your resume, a problem, a design. ~45 min."
      : "the whole loop: background, a problem, a design. ~45 min.",
};

const DRILLS: Record<string, string> = {
  verification: "Verification — trace edge cases out loud before saying done",
  communication: "Communication — state your plan before touching the problem",
  problem_solving: "Problem solving — brute force first, then improve aloud",
  technical_depth: "Depth — justify every complexity claim you make",
};

function authHeaders(auth: Auth | null): Record<string, string> {
  return auth ? { Authorization: `Bearer ${auth.token}` } : {};
}

function AuthScreen({ onAuth }: { onAuth: (a: Auth) => void }) {
  const [mode, setMode] = useState<"login" | "signup">("signup");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = useCallback(async () => {
    setBusy(true);
    setError("");
    try {
      const res = await fetch(`${AGENT_SERVER}/auth/${mode}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(
          mode === "signup" ? { email, name, password } : { email, password }
        ),
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.detail ?? "something went wrong");
      onAuth({ token: body.token, name: body.name });
    } catch (err) {
      setError(`${err}`.replace("Error: ", ""));
    } finally {
      setBusy(false);
    }
  }, [mode, email, name, password, onAuth]);

  return (
    <main className="authwrap">
      <div className="tile authcard">
        <div className="wordmark">mockloop</div>
        <p className="dim" style={{ margin: "0.4rem 0 1.4rem" }}>
          Interviewers who call you, cross-examine your resume, and score you
          like a real debrief.
        </p>
        <div className="authtoggle">
          <button
            className={mode === "signup" ? "on" : ""}
            onClick={() => setMode("signup")}
          >
            Create account
          </button>
          <button
            className={mode === "login" ? "on" : ""}
            onClick={() => setMode("login")}
          >
            Sign in
          </button>
        </div>
        {mode === "signup" && (
          <input
            placeholder="Your name"
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        )}
        <input
          placeholder="name@company.com"
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <input
          placeholder="Password (8+ characters)"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
        />
        <button className="cta" disabled={busy} onClick={submit}>
          {busy ? "One sec…" : mode === "signup" ? "Create account" : "Sign in"}
        </button>
        {error && <div className="err">{error}</div>}
      </div>
    </main>
  );
}

function summarizeScene(elements: readonly any[]): string {
  const alive = elements.filter((e) => !e.isDeleted);
  const byId = new Map(alive.map((e) => [e.id, e]));
  const labelOf = (el: any): string => {
    if (!el) return "?";
    if (el.type === "text") return (el.text ?? "").slice(0, 40) || "?";
    const bound = (el.boundElements ?? []).find((b: any) => b.type === "text");
    const t = bound ? byId.get(bound.id) : null;
    return ((t as any)?.text ?? "").slice(0, 40) || el.type;
  };
  const shapes = alive.filter((e) =>
    ["rectangle", "ellipse", "diamond"].includes(e.type)
  );
  const arrows = alive.filter((e) => e.type === "arrow");
  const freeText = alive.filter((e) => e.type === "text" && !e.containerId);
  const parts: string[] = [];
  if (shapes.length)
    parts.push(`boxes: ${shapes.map(labelOf).join(", ")}`);
  if (arrows.length)
    parts.push(
      `arrows: ${arrows
        .map(
          (a) =>
            `${labelOf(byId.get(a.startBinding?.elementId))} -> ${labelOf(
              byId.get(a.endBinding?.elementId)
            )}`
        )
        .join("; ")}`
    );
  if (freeText.length)
    parts.push(
      `notes/code: ${freeText
        .map((t) => (t.text ?? "").slice(0, 400))
        .join(" ||| ")}`
    );
  return parts.join(". ");
}

function Whiteboard({ auth, sessionId }: { auth: Auth; sessionId: string }) {
  const last = useRef("");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  return (
    <div className="wbpanel">
      <Excalidraw
        theme="dark"
        onChange={(elements: readonly any[]) => {
          if (timer.current) clearTimeout(timer.current);
          timer.current = setTimeout(() => {
            const summary = summarizeScene(elements);
            if (!summary || summary === last.current) return;
            last.current = summary;
            fetch(`${AGENT_SERVER}/whiteboard/${sessionId}`, {
              method: "POST",
              headers: {
                "Content-Type": "application/json",
                ...authHeaders(auth),
              },
              body: JSON.stringify({ summary }),
            }).catch(() => {});
          }, 2000);
        }}
      />
    </div>
  );
}

function CodePanel({ auth, sessionId }: { auth: Auth; sessionId: string }) {
  const [lang, setLang] = useState("python");
  const [code, setCode] = useState(CODE_STARTERS.python);
  const last = useRef("");
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const send = useCallback(
    (language: string, value: string) => {
      const trimmed = value.trim();
      if (!trimmed || trimmed === last.current) return;
      last.current = trimmed;
      fetch(`${AGENT_SERVER}/code/${sessionId}`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders(auth) },
        body: JSON.stringify({ language, code: value }),
      }).catch(() => {});
    },
    [auth, sessionId]
  );

  return (
    <div className="wbpanel codepanel">
      <div className="codebar">
        <select
          value={lang}
          onChange={(e) => {
            setLang(e.target.value);
            setCode(CODE_STARTERS[e.target.value] ?? "");
            last.current = "";
          }}
        >
          {CODE_LANGS.map((l) => (
            <option key={l}>{l}</option>
          ))}
        </select>
        <span className="dim tiny">the interviewer sees your code live</span>
      </div>
      <MonacoEditor
        height="calc(100% - 42px)"
        language={lang}
        theme="vs-dark"
        value={code}
        onChange={(value: string | undefined) => {
          setCode(value ?? "");
          if (timer.current) clearTimeout(timer.current);
          timer.current = setTimeout(() => send(lang, value ?? ""), 3000);
        }}
        options={{
          minimap: { enabled: false },
          fontSize: 14,
          scrollBeyondLastLine: false,
          wordWrap: "on",
        }}
      />
    </div>
  );
}

type PanelKind = "none" | "wb" | "code";

function CallScreen({
  auth,
  session,
  onEnd,
}: {
  auth: Auth;
  session: Session;
  onEnd: () => void;
}) {
  const [panel, setPanel] = useState<PanelKind>("none");
  const persona = COMPANIES.find((c) => c.label === session.company);
  return (
    <main className={panel !== "none" ? "callwrap wide" : "callwrap"}>
      <LiveKitRoom
        serverUrl={session.url}
        token={session.token}
        connect
        audio
        video={false}
        onDisconnected={onEnd}
      >
        <div className={panel !== "none" ? "callgrid" : ""}>
          <CallBody
            name={session.interviewer}
            company={session.company}
            bg={persona?.bg ?? "#243447"}
            fg={persona?.fg ?? "#9fc3e8"}
            onEnd={onEnd}
            panel={panel}
            onPanel={setPanel}
          />
          {panel === "wb" && (
            <Whiteboard auth={auth} sessionId={session.session_id} />
          )}
          {panel === "code" && (
            <CodePanel auth={auth} sessionId={session.session_id} />
          )}
        </div>
        <RoomAudioRenderer />
      </LiveKitRoom>
    </main>
  );
}

function CallBody({
  name,
  company,
  bg,
  fg,
  onEnd,
  panel,
  onPanel,
}: {
  name: string;
  company: string;
  bg: string;
  fg: string;
  onEnd: () => void;
  panel: PanelKind;
  onPanel: (p: PanelKind) => void;
}) {
  const remotes = useRemoteParticipants();
  const speakers = useSpeakingParticipants();
  const { localParticipant } = useLocalParticipant();
  const interviewer = remotes.find((p) => p.identity === "interviewer");
  const state = !interviewer
    ? "ringing…"
    : speakers.some((p) => p.identity === "interviewer")
      ? `${name} is speaking`
      : speakers.some((p) => p.identity === localParticipant?.identity)
        ? "hearing you"
        : "listening…";
  return (
    <div className="callbody">
      <div className="dim mono">{state}</div>
      <div
        className="bigavatar"
        style={{ background: bg, color: fg }}
      >
        {name[0]}
      </div>
      <div className="callname">{name}</div>
      <div className="dim">{company}</div>
      <p className="dim callhint">
        {panel === "wb"
          ? "Sketch it — the interviewer can see your board."
          : panel === "code"
            ? "Type away — snapshots reach the interviewer as you pause."
            : "Think out loud. Silence reads as thinking — cutting in is allowed."}
      </p>
      <div className="callcontrols">
        <TrackToggle source={Track.Source.Microphone} showIcon={false}>
          mic
        </TrackToggle>
        <button onClick={() => onPanel(panel === "wb" ? "none" : "wb")}>
          {panel === "wb" ? "hide board" : "whiteboard"}
        </button>
        <button onClick={() => onPanel(panel === "code" ? "none" : "code")}>
          {panel === "code" ? "hide code" : "code"}
        </button>
        <button className="hangup" onClick={onEnd} aria-label="End interview">
          end
        </button>
      </div>
    </div>
  );
}

function ReportView({
  auth,
  sessionId,
  onDone,
}: {
  auth: Auth;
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
          const res = await fetch(`${AGENT_SERVER}/report/${sessionId}`, {
            headers: authHeaders(auth),
          });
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
  }, [sessionId, auth]);

  return (
    <main className="reportwrap">
      <div className="tile" style={{ padding: "1.6rem" }}>
        {!report && !gaveUp && (
          <>
            <h1>Writing your debrief…</h1>
            <p className="dim">
              The evaluator is scoring the transcript against the rubric.
              Under a minute, usually.
            </p>
          </>
        )}
        {!report && gaveUp && (
          <>
            <h1>No report this time</h1>
            <p className="dim">
              That one was too short to score — a few real exchanges are
              needed before the rubric means anything.
            </p>
          </>
        )}
        {report && (
          <>
            <div className="dim mono">debrief</div>
            <div className="debrief">
              <div className="dleft">
                <div className="label">Readiness</div>
                <div className="big" style={{ fontSize: "3rem" }}>
                  {report.readiness_score}
                  <span className="dim" style={{ fontSize: "1rem" }}>
                    /100
                  </span>
                </div>
                <div className="comprows">
                  {report.competencies.map((c) => (
                    <div key={c.competency} className="comprow">
                      <span>{c.competency.replace("_", " ")}</span>
                      <span
                        style={{
                          color:
                            c.score >= 4
                              ? "#5ee9b5"
                              : c.score <= 2
                                ? "#f09595"
                                : "#c9c9d1",
                        }}
                      >
                        {c.score}/5
                      </span>
                    </div>
                  ))}
                </div>
              </div>
              <div className="dright">
                <div className="dcard">
                  <div className="label">Summary</div>
                  <p>{report.summary}</p>
                </div>
                {report.gaps.length > 0 && (
                  <div className="dcard amber">
                    <div className="label amber">Work on</div>
                    <ul>
                      {report.gaps.map((g) => (
                        <li key={g}>{g}</li>
                      ))}
                    </ul>
                  </div>
                )}
                {report.next_drills.length > 0 && (
                  <div className="dcard green">
                    <div className="label green">Next drill</div>
                    <p>{report.next_drills[0]}</p>
                  </div>
                )}
              </div>
            </div>
          </>
        )}
        <button className="cta" onClick={onDone}>
          Back home
        </button>
      </div>
    </main>
  );
}

export default function Home() {
  const [auth, setAuth] = useState<Auth | null | undefined>(undefined);
  const [stats, setStats] = useState<Stats | null>(null);
  const [billing, setBilling] = useState<Billing | null>(null);
  const [recent, setRecent] = useState<RecentCall[]>([]);
  const [showBuy, setShowBuy] = useState(false);
  const [graph, setGraph] = useState<ClaimsGraph | null>(null);
  const [mode, setMode] = useState("dsa");
  const [companyIdx, setCompanyIdx] = useState(1);
  const [level, setLevel] = useState(LEVELS[0]);
  const [role, setRole] = useState(ROLES[0]);
  const [session, setSession] = useState<Session | null>(null);
  const [endedSession, setEndedSession] = useState<string | null>(null);
  const [quip, setQuip] = useState("");
  const [probeIdx, setProbeIdx] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const saved = localStorage.getItem("mockloop_auth");
    setAuth(saved ? JSON.parse(saved) : null);
    const params = new URLSearchParams(window.location.search);
    if (params.get("purchase") === "success") {
      setQuip("payment received — credits added to your account");
      window.history.replaceState(null, "", window.location.pathname);
    }
  }, []);

  const signOut = useCallback(() => {
    localStorage.removeItem("mockloop_auth");
    setAuth(null);
    setStats(null);
    setGraph(null);
  }, []);

  const refresh = useCallback(async (a: Auth) => {
    try {
      const [s, r, b, h] = await Promise.all([
        fetch(`${AGENT_SERVER}/stats`, { headers: authHeaders(a) }),
        fetch(`${AGENT_SERVER}/resume`, { headers: authHeaders(a) }),
        fetch(`${AGENT_SERVER}/billing`, { headers: authHeaders(a) }),
        fetch(`${AGENT_SERVER}/sessions`, { headers: authHeaders(a) }),
      ]);
      if (s.status === 401) return signOut();
      setStats(s.ok ? await s.json() : null);
      setGraph(r.ok ? await r.json() : null);
      setBilling(b.ok ? await b.json() : null);
      setRecent(h.ok ? (await h.json()).sessions : []);
    } catch {}
  }, [signOut]);

  useEffect(() => {
    if (auth) refresh(auth);
  }, [auth, refresh]);

  const onAuth = useCallback((a: Auth) => {
    localStorage.setItem("mockloop_auth", JSON.stringify(a));
    setAuth(a);
  }, []);

  const probes: string[] = graph
    ? [
        ...graph.projects.flatMap((p) => p.probes),
        ...graph.employment.flatMap((e) => e.probes),
      ]
    : [];

  const persona = COMPANIES[companyIdx];

  const accept = useCallback(async () => {
    if (!auth) return;
    setError("");
    try {
      const res = await fetch(`${AGENT_SERVER}/session`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...authHeaders(auth) },
        body: JSON.stringify({ mode, company: persona.key, level, role }),
      });
      const body = await res.json();
      if (res.status === 402) setShowBuy(true);
      if (!res.ok) throw new Error(body.detail ?? `error ${res.status}`);
      setSession(body);
    } catch (err) {
      setError(`${err}`.replace("Error: ", ""));
    }
  }, [auth, mode, persona.key, level, role]);

  const buy = useCallback(
    async (offerId: string) => {
      if (!auth) return;
      setError("");
      try {
        const res = await fetch(`${AGENT_SERVER}/billing/checkout`, {
          method: "POST",
          headers: { "Content-Type": "application/json", ...authHeaders(auth) },
          body: JSON.stringify({ offer_id: offerId }),
        });
        const body = await res.json();
        if (!res.ok) throw new Error(body.detail ?? `error ${res.status}`);
        window.location.href = body.url;
      } catch (err) {
        setError(`${err}`.replace("Error: ", ""));
      }
    },
    [auth]
  );

  const decline = useCallback(() => {
    setQuip(
      `${persona.who} will call again. Your streak might not survive the wait.`
    );
    setCompanyIdx((i) => (i + 1) % COMPANIES.length);
  }, [persona.who]);

  const upload = useCallback(
    async (file: File) => {
      if (!auth) return;
      setUploading(true);
      setError("");
      try {
        const form = new FormData();
        form.append("file", file);
        const res = await fetch(`${AGENT_SERVER}/resume`, {
          method: "POST",
          headers: authHeaders(auth),
          body: form,
        });
        const body = await res.json();
        if (!res.ok) throw new Error(body.detail ?? "upload failed");
        setGraph(body);
        setProbeIdx(0);
      } catch (err) {
        setError(`${err}`.replace("Error: ", ""));
      } finally {
        setUploading(false);
      }
    },
    [auth]
  );

  if (auth === undefined) return null;
  if (!auth) return <AuthScreen onAuth={onAuth} />;
  if (endedSession)
    return (
      <ReportView
        auth={auth}
        sessionId={endedSession}
        onDone={() => {
          setEndedSession(null);
          refresh(auth);
        }}
      />
    );
  if (session)
    return (
      <CallScreen
        auth={auth}
        session={session}
        onEnd={() => {
          setEndedSession(session.session_id);
          setSession(null);
        }}
      />
    );

  const trend = stats?.trend ?? [];
  const lo = Math.min(...trend);
  const hi = Math.max(...trend);
  const trendPts = trend
    .map((v, i) => {
      const x = (i / Math.max(trend.length - 1, 1)) * 220;
      const y = hi === lo ? 23 : 40 - ((v - lo) / (hi - lo)) * 34;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  const probeWindow =
    probes.length > 0
      ? [0, 1, 2].slice(0, Math.min(3, probes.length)).map(
          (o) => probes[(probeIdx + o) % probes.length]
        )
      : [];

  return (
    <main className="home">
      <input
        ref={fileRef}
        type="file"
        accept=".pdf,.docx,.txt,.md"
        style={{ display: "none" }}
        onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
      />
      <div className="topbar">
        <span className="wordmark">mockloop</span>
        <span className="dim" style={{ fontSize: "0.72rem" }}>
          {billing != null && (
            <button
              className="linkbtn amber"
              onClick={() => setShowBuy((v) => !v)}
            >
              {billing.balance} credit{billing.balance === 1 ? "" : "s"}
            </button>
          )}{" "}
          {auth.name} · {level.split(" ")[0]} · {role.toLowerCase()}{" "}
          <button className="linkbtn" onClick={signOut}>
            sign out
          </button>
        </span>
      </div>

      <div className="layout">
        <div className="col">
          <div className="tile hero">
            <div
              className="avatar"
              style={{ background: persona.bg, color: persona.fg }}
            >
              {persona.who[0]}
            </div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div className="dim" style={{ fontSize: "0.72rem" }}>
                incoming interview…
              </div>
              <div className="heroname">
                {persona.who} · {persona.label}
              </div>
              <div className="tagline">{TAGLINES[mode]?.(!!graph) ?? ""}</div>
            </div>
            <div className="callbtns">
              <button
                className="ring red"
                onClick={decline}
                aria-label="Decline"
              >
                ✕
              </button>
              <button
                className="ring green"
                onClick={accept}
                aria-label="Accept"
              >
                ✓
              </button>
            </div>
          </div>

          <div className="duo">
            <div className="tile">
              <div className="rowsplit">
                <span className="label">Readiness</span>
                {stats?.delta != null && (
                  <span
                    className="tiny"
                    style={{ color: stats.delta >= 0 ? "#5ee9b5" : "#f09595" }}
                  >
                    {stats.delta >= 0 ? "+" : ""}
                    {stats.delta} this week
                  </span>
                )}
              </div>
              <div className="big">{stats?.readiness ?? "—"}</div>
              {trend.length > 1 ? (
                <svg
                  className="trend"
                  viewBox="0 0 220 46"
                  preserveAspectRatio="none"
                  aria-hidden="true"
                >
                  <polyline
                    points={trendPts}
                    fill="none"
                    stroke="#5ee9b5"
                    strokeWidth="2"
                  />
                </svg>
              ) : (
                <div className="dim tiny" style={{ marginTop: "auto" }}>
                  first call sets your baseline
                </div>
              )}
            </div>
            <div className="tile">
              <div className="label">Recent calls</div>
              <div className="recent">
                {recent.length > 0 ? (
                  recent.slice(0, 4).map((r) => (
                    <button
                      key={r.session_id}
                      className="recentrow"
                      onClick={() => setEndedSession(r.session_id)}
                    >
                      <span>
                        {r.interviewer} · {r.mode}
                      </span>
                      <span
                        style={{
                          color:
                            r.readiness >= 75
                              ? "#5ee9b5"
                              : r.readiness >= 60
                                ? "#c9c9d1"
                                : "#f09595",
                        }}
                      >
                        {r.readiness}
                      </span>
                    </button>
                  ))
                ) : (
                  <div className="dim tiny">your debriefs will land here</div>
                )}
              </div>
            </div>
          </div>
        </div>

        <div className="col side">
          <div
            className="tile amber clickable"
            onClick={() =>
              graph
                ? setProbeIdx((i) => (i + 3) % Math.max(probes.length, 1))
                : fileRef.current?.click()
            }
          >
            <div className="rowsplit">
              <span className="label amber">
                {graph ? "They will ask" : "Unlock the cross-exam"}
              </span>
              {graph && (
                <span className="label amber">{probes.length} probes</span>
              )}
            </div>
            {uploading ? (
              <div className="amberbody">
                Reading your resume like a bar-raiser…
              </div>
            ) : graph ? (
              <div className="probelist">
                {probeWindow.map((p, i) => (
                  <div key={`${probeIdx}-${i}`} className="proberow">
                    {p}
                  </div>
                ))}
              </div>
            ) : (
              <div className="amberbody">
                Upload your resume — every claim becomes a question.
              </div>
            )}
            <div className="label amber">
              {graph ? (
                <>
                  tap for next ·{" "}
                  <span
                    className="linkbtn amber"
                    onClick={(e) => {
                      e.stopPropagation();
                      fileRef.current?.click();
                    }}
                  >
                    re-upload
                  </span>
                </>
              ) : (
                "pdf · docx · txt"
              )}
            </div>
          </div>

          <div className="tile green slim">
            <div className="label green">Drill of the day</div>
            <div className="greenbody">
              {stats?.weakest
                ? (DRILLS[stats.weakest] ?? stats.weakest.replace("_", " ")) +
                  (stats.weakest_avg != null
                    ? ` ${stats.weakest_avg}/5 rolling.`
                    : "")
                : "Finish one session and I'll find your weak spot."}
            </div>
          </div>

          <div className="tile purple slim streakrow">
            <span className="streaknum">{stats?.streak ?? 0}</span>
            <span className="label purple" style={{ flex: 1, margin: 0 }}>
              day streak · {stats?.xp ?? 0} xp
            </span>
            <span className="xpbar" style={{ width: "80px" }}>
              <span
                style={{ width: `${((stats?.xp ?? 0) % 200) / 2}%` }}
              />
            </span>
          </div>
        </div>
      </div>

      <div className="tile bar">
          <span className="dim tiny">Round:</span>
          {[
            { k: "full", label: "Full loop", need: true },
            { k: "behavioral", label: "Behavioral · resume", need: !!graph },
            { k: "dsa", label: "Verbal DSA", need: true },
            { k: "rapid", label: "Rapid check", need: true },
          ].map((m) => (
            <button
              key={m.k}
              className={`chip ${mode === m.k ? "on" : ""}`}
              disabled={!m.need}
              title={m.need ? "" : "upload a resume first"}
              onClick={() => setMode(m.k)}
            >
              {m.label}
            </button>
          ))}
          <span style={{ flex: 1 }} />
          {COMPANIES.map((c, i) => (
            <button
              key={c.key}
              className={`mini ${i === companyIdx ? "on" : ""}`}
              style={{ background: c.bg, color: c.fg }}
              title={`${c.who} · ${c.label}`}
              onClick={() => setCompanyIdx(i)}
            >
              {c.who[0]}
            </button>
          ))}
          <select value={level} onChange={(e) => setLevel(e.target.value)}>
            {LEVELS.map((l) => (
              <option key={l}>{l}</option>
            ))}
          </select>
          <select value={role} onChange={(e) => setRole(e.target.value)}>
            {ROLES.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </div>

      {(quip || error) && (
        <div className={error ? "err" : "quip"}>{error || quip}</div>
      )}
      {showBuy && (
        <div className="quip">
          {billing?.payments_enabled
            ? billing.offers.map((o) => (
                <button
                  key={o.id}
                  className="linkbtn amber"
                  style={{ marginRight: "0.9rem" }}
                  onClick={() => buy(o.id)}
                >
                  {o.label} — ${(o.usd_cents / 100).toFixed(0)}
                </button>
              ))
            : "payments open soon — session packs will be available right here"}
        </div>
      )}
    </main>
  );
}
