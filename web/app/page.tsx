"use client";

import {
  LiveKitRoom,
  RoomAudioRenderer,
  useVoiceAssistant,
} from "@livekit/components-react";
import { useCallback, useState } from "react";

const AGENT_SERVER =
  process.env.NEXT_PUBLIC_AGENT_SERVER ?? "http://localhost:8000";

type Session = { url: string; token: string; session_id: string };

function InterviewerState() {
  const { state } = useVoiceAssistant();
  return <div className="speaking">{state ?? "connecting"}</div>;
}

export default function Home() {
  const [session, setSession] = useState<Session | null>(null);
  const [status, setStatus] = useState<string>("");

  const start = useCallback(async () => {
    setStatus("Requesting a session…");
    try {
      const res = await fetch(`${AGENT_SERVER}/session`, { method: "POST" });
      if (!res.ok) throw new Error(`agent server returned ${res.status}`);
      setSession(await res.json());
      setStatus("");
    } catch (err) {
      setStatus(
        `Could not reach the agent server at ${AGENT_SERVER} — is it running? (${err})`
      );
    }
  }, []);

  if (!session) {
    return (
      <main>
        <h1>MockLoop</h1>
        <p className="sub">
          A voice-first mock interviewer. One DSA round, out loud, with a real
          feedback report at the end.
        </p>
        <button className="primary" onClick={start}>
          Start interview
        </button>
        {status && <div className="status">{status}</div>}
      </main>
    );
  }

  return (
    <main>
      <h1>Interview in progress</h1>
      <LiveKitRoom
        serverUrl={session.url}
        token={session.token}
        connect
        audio
        video={false}
        onDisconnected={() => setSession(null)}
      >
        <InterviewerState />
        <RoomAudioRenderer />
      </LiveKitRoom>
      <p className="sub">
        Talk through your approach out loud. Hang up when you&apos;re done and
        your report will be written to the agent&apos;s reports directory.
      </p>
      <button className="primary" onClick={() => setSession(null)}>
        End interview
      </button>
    </main>
  );
}
