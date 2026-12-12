// OWNER: Member 1 (Lamp)
import { useEffect, useRef, useState } from "react";
import type { Sample, Transcript, TranscriptSource } from "../api";
import { HIDDEN, piiSpans } from "../pii";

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
  // The doctor edits or types the transcript; after a pause the report is drafted again from it.
  onEdit?: (t: string) => void;
}

async function postTranscribe(form: FormData): Promise<Transcript> {
  const r = await fetch("/transcribe", { method: "POST", body: form });
  if (!r.ok) throw new Error(`/transcribe: ${r.status} ${await r.text()}`);
  return r.json();
}

export default function RecorderPanel({ transcript, highlight = null, onTranscript, onEdit }: Props) {
  const [text, setText] = useState(transcript); // what is in the field; may run ahead of `transcript`
  const [focused, setFocused] = useState(false); // editing: plain text; otherwise evidence and hidden ЕМБГ
  useEffect(() => setText(transcript), [transcript]);
  // Draft again 2 s after the last keystroke, not per key: the team key allows a few reports a minute.
  useEffect(() => {
    if (!onEdit || text === transcript || !text.trim()) return;
    const id = setTimeout(() => onEdit(text), 2000);
    return () => clearTimeout(id);
  }, [text, transcript, onEdit]);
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
  const [showPii, setShowPii] = useState(false); // identifiers hidden by default, on screen only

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
          <span className="dm-transcript-tools">
            {highlight && <small className="dm-chip">Означен доказ</small>}
            {text !== transcript && text.trim() && <small className="dm-chip">Извештајот ќе се ажурира…</small>}
            {transcript && piiSpans(transcript).length > 0 && (
              <button type="button" className="dm-link" onClick={() => setShowPii((v) => !v)}>
                {showPii ? "Скриј ЕМБГ" : "Прикажи ЕМБГ"}
              </button>
            )}
          </span>
        </div>
        {focused || !text || !onEdit ? (
          <textarea className="dm-transcript dm-transcript-input" rows={6} value={text} autoFocus={focused}
                    aria-label="Транскрипт" readOnly={!onEdit}
                    placeholder="Снимете диктат, изберете пробен диктат или внесете го текстот тука."
                    onFocus={() => setFocused(true)} onBlur={() => setFocused(false)}
                    onChange={(e) => setText(e.target.value)} />
        ) : (
          <div className="dm-transcript dm-transcript-input" aria-live="polite" role="textbox" tabIndex={0}
               title="Кликнете за промена" onClick={() => setFocused(true)} onFocus={() => setFocused(true)}>
            {renderTranscript(text, text === transcript ? highlight : null,
                              showPii || text !== transcript ? [] : piiSpans(text), marked)}
          </div>
        )}
        {onEdit && (
          <small className="dm-hint">
            Текстот може да се менува во секое време; по пауза од 2 секунди извештајот се прави повторно.
          </small>
        )}
        </div>
        </div>
        {error && <p role="alert" className="dm-alert" style={{ marginTop: 12 }}>{error}</p>}
      </div>
    </section>
  );
}

// Cut the transcript at the evidence span and at hidden identifiers; offsets stay those of the original text.
function renderTranscript(text: string, highlight: Span | null, hidden: Span[],
                          marked: { current: HTMLElement | null }) {
  const hl = highlight && highlight[0] < highlight[1] && highlight[1] <= text.length ? highlight : null;
  const cuts = new Set([0, text.length, ...(hl ?? []), ...hidden.flat()]);
  const points = [...cuts].sort((a, b) => a - b);
  const out = [];
  for (let i = 0; i < points.length - 1; i++) {
    const [a, b] = [points[i], points[i + 1]];
    const isHidden = hidden.some(([x, y]) => a >= x && b <= y);
    const piece = isHidden ? <span className="dm-pii" title="ЕМБГ или телефон, скриен на екранот">{HIDDEN}</span>
                           : text.slice(a, b);
    const inHl = hl && a >= hl[0] && b <= hl[1];
    out.push(inHl ? <mark key={a} ref={a === hl![0] ? (el) => { marked.current = el; } : undefined}>{piece}</mark>
                  : <span key={a}>{piece}</span>);
  }
  return out;
}
