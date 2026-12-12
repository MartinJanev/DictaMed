// OWNER: Member 1 (Lamp)
import { useEffect, useRef, useState } from "react";
import type { Sample, Transcript, TranscriptSource } from "../api";

interface Props {
  transcript: string;
  // `source` is optional so App.tsx can keep `(t: string) => void`; pass it on to label cached results.
  onTranscript: (t: string, source?: TranscriptSource) => void;
}

async function postTranscribe(form: FormData): Promise<Transcript> {
  const r = await fetch("/transcribe", { method: "POST", body: form });
  if (!r.ok) throw new Error(`/transcribe: ${r.status} ${await r.text()}`);
  return r.json();
}

export default function RecorderPanel({ transcript, onTranscript }: Props) {
  const [samples, setSamples] = useState<Sample[]>([]);
  const [recording, setRecording] = useState(false);
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState<TranscriptSource | null>(null);
  const [error, setError] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);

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
    } catch (e) {
      setError(`Микрофонот не е достапен: ${e}`);
    }
  }

  function stopRecording() {
    recorder.current?.stop();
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
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {recording ? (
          <button onClick={stopRecording}>⏹ Стоп</button>
        ) : (
          <button onClick={startRecording} disabled={busy}>🎙 Сними</button>
        )}
        {samples.map((s) => (
          <button key={s.id} onClick={() => trySample(s.id)} disabled={busy || recording}>
            Пробај: {s.specialty}
          </button>
        ))}
      </div>
      {recording && <p>Се снима… кажи го диктатот, па притисни Стоп.</p>}
      {busy && <p>Се транскрибира…</p>}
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
      <p>{transcript}</p>
    </section>
  );
}
