// OWNER: Member 1 (Lamp)
import { useEffect, useRef, useState } from "react";
import type { Sample, Transcript, TranscriptSource } from "../api";

const mmss = (s: number) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
const MAX_SECONDS = 300; // backend answers 413 beyond this (routers/transcribe.py)

type Span = [number, number];

const SPECIALTY: Record<string, string> = {
  pulmonology: "Пулмологија", cardiology: "Кардиологија", general: "Општа медицина",
  general_medicine: "Општа медицина", endocrinology: "Ендокринологија", neurology: "Неврологија",
  gastroenterology: "Гастроентерологија",
};

const Mic = () => (
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
    <rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
  </svg>
);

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
  const marked = useRef<HTMLElement | null>(null);

  // A clicked fact far below the transcript: bring its evidence into view.
  useEffect(() => {
    if (highlight) marked.current?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [highlight]);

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

  const mmss = (n: number) => `${Math.floor(n / 60)}:${String(n % 60).padStart(2, "0")}`;
  return (
    <section className="dm-panel dm-recorder">
      <header className="dm-panel-head">
        <span className="dm-step">1</span><h2>Диктат</h2>
        {source && transcript && (
          <span className={"dm-head-right dm-chip " + (source === "cached" ? "dm-chip-cached" : "dm-chip-live")}>
            {source === "cached" ? "Зачуван пример" : "Whisper во живо"}
          </span>
        )}
      </header>
      <div className="dm-panel-body">
        <p className="dm-hint">Диктирајте по прегледот, еден говорник. Разговор за време на прегледот не е поддржан.</p>
        <div className="dm-rec-grid">
        <div className="dm-rec-actions">
          {recording ? (
            <button className="dm-btn dm-btn-danger dm-btn-block" onClick={stopRecording}>Заврши снимање</button>
          ) : (
            <button className="dm-btn dm-btn-primary dm-btn-block" onClick={startRecording} disabled={busy}>
              <Mic /> Започни диктат
            </button>
          )}
          {recording && (
            <div className="dm-recording" role="status">
              <span className="dm-dot" aria-hidden="true" /> Се снима · {mmss(elapsed)} / {mmss(MAX_SECONDS)}
            </div>
          )}
          {busy && <div className="dm-busy" role="status">Се транскрибира…</div>}
          <p className="dm-samples-label">Пробни диктати (синтетички)</p>
          <div className="dm-samples">
            {samples.map((s) => (
              <button className="dm-btn" key={s.id} onClick={() => trySample(s.id)} disabled={busy || recording}>
                {SPECIALTY[s.specialty] ?? s.specialty}
              </button>
            ))}
          </div>
        </div>
        <div className="dm-rec-text">
        <div className="dm-transcript-label">
          <span>Транскрипт</span>
          {highlight && <small className="dm-chip">Означен доказ</small>}
        </div>
        <div className="dm-transcript" aria-live="polite">
          {!transcript ? (
            <span className="dm-hint">Транскриптот ќе се појави тука по снимањето или по избор на пробен диктат.</span>
          ) : highlight && highlight[0] < highlight[1] && highlight[1] <= transcript.length ? (
            <>
              {transcript.slice(0, highlight[0])}
              <mark ref={marked}>{transcript.slice(highlight[0], highlight[1])}</mark>
              {transcript.slice(highlight[1])}
            </>
          ) : (
            transcript
          )}
        </div>
        </div>
        </div>
        {error && <p role="alert" className="dm-alert" style={{ marginTop: 12 }}>{error}</p>}
      </div>
    </section>
  );
}
