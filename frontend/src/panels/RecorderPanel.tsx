// OWNER: Member 1 (Lamp)
import { useEffect, useRef, useState } from "react";
import type { Sample, Transcript, TranscriptSource } from "../api";

const SPECIALTY: Record<string, string> = {
  pulmonology: "Пулмологија",
  cardiology: "Кардиологија",
  general: "Општа медицина",
};
const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const MAX_SECONDS = 300; // backend answers 413 beyond this (routers/transcribe.py)

type Span = [number, number];

interface Props {
  transcript: string;
  highlight?: Span | null; // evidence of the fact clicked in EvidencePanel; spans index the original transcript
  // `source` is optional so App.tsx can keep `(t: string) => void`; pass it on to label cached results.
  onTranscript: (t: string, source?: TranscriptSource) => void;
}

async function postTranscribe(form: FormData): Promise<Transcript> {
  const r = await fetch("/transcribe", { method: "POST", body: form });
  if (!r.ok) throw new Error(`/transcribe: ${r.status} ${await r.text()}`);
  return r.json();
}

export default function RecorderPanel({ transcript, highlight = null, onTranscript }: Props) {
  const [samples, setSamples] = useState<Sample[]>([]);
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState<TranscriptSource | null>(null);
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const [elapsed, setElapsed] = useState(0);
  const timer = useRef<number | null>(null);

  useEffect(() => {
    fetch("/samples").then((r) => r.json()).then(setSamples).catch((e) => setError(String(e)));
  }, []);

  async function send(form: FormData) {
    setBusy(true);
    setError("");
    try {
      const t = await postTranscribe(form);
      setSource(t.source);
      onTranscript(t.transcript, t.source);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function startRecording() {
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      chunks.current = [];
      rec.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunks.current, { type: rec.mimeType || "audio/webm" });
        const form = new FormData();
        form.append("audio", blob, "recording.webm");
        send(form);
      };
      rec.start();
      recorder.current = rec;
      setRecording(true);
      setElapsed(0);
      const started = Date.now();
      timer.current = window.setInterval(() => {
        const s = Math.floor((Date.now() - started) / 1000);
        setElapsed(s);
        if (s >= MAX_SECONDS) stopRecording(); // auto-stop at the server limit
      }, 250);
    } catch (e) {
      setError(`Микрофонот не е достапен: ${e}`);
    }
  }

  function stopRecording() {
    if (timer.current !== null) window.clearInterval(timer.current);
    timer.current = null;
    if (recorder.current?.state === "recording") recorder.current.stop();
    setRecording(false);
  }

  function trySample(id: string) {
    const form = new FormData();
    form.append("sample_id", id); // no audio -> stored Whisper output, returned instantly
    send(form);
  }

  return (
    <section>
      <h2>Транскрипт</h2>
      <p>
        <small>Диктирајте по прегледот. Снимање разговор за време на прегледот не е поддржано.</small>
      </p>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {recording ? (
          <button onClick={stopRecording}>⏹ Заврши снимање</button>
        ) : (
          <button onClick={startRecording} disabled={busy}>🎙 Започни снимање</button>
        )}
        {samples.map((s) => (
          <button key={s.id} onClick={() => trySample(s.id)} disabled={busy || recording}>
            Пример: {SPECIALTY[s.specialty] ?? s.specialty}
          </button>
        ))}
      </div>
      {recording && (
        <p>
          <b style={{ color: "crimson" }}>● Се снима… {mmss(elapsed)} / {mmss(MAX_SECONDS)}</b>
          <br />
          <small>Диктирајте, па притиснете „Заврши снимање“.</small>
        </p>
      )}
      {busy && <p><b>⏳ Се обработува…</b> <small>препознавање говор (VEZILKA Whisper)</small></p>}
      {error && <p role="alert" style={{ color: "crimson" }}>{error}</p>}
      {source && transcript && (
        <p>
          <small
            style={{
              padding: "2px 6px",
              borderRadius: 4,
              background: source === "cached" ? "#fff3cd" : "#d1e7dd",
            }}
          >
            {source === "cached" ? "Кеширан излез од Whisper (пример)" : "Whisper во живо"}
          </small>
        </p>
      )}
      <p>
        {highlight && highlight[0] < highlight[1] && highlight[1] <= transcript.length ? (
          <>
            {transcript.slice(0, highlight[0])}
            <mark>{transcript.slice(highlight[0], highlight[1])}</mark>
            {transcript.slice(highlight[1])}
          </>
        ) : (
          transcript
        )}
      </p>
    </section>
  );
}
