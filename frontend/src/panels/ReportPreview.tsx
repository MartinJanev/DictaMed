// Independent development page for Member 2. No changes to the shared application.
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { post, type Fact, type Report, type Sample } from "../api";
import ReportPanel from "./ReportPanel";
import { loadReport, type ReportOrigin } from "./ReportSource";

function ReportPreview() {
  const [samples, setSamples] = useState<Sample[]>([]);
  const [text, setText] = useState("");
  const [original, setOriginal] = useState("");
  const [report, setReport] = useState<Report | null>(null);
  const [source, setSource] = useState<ReportOrigin>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [facts, setFacts] = useState<Fact[]>([]);

  useEffect(() => {
    fetch("/samples").then(r => r.json()).then(setSamples)
      .catch(() => setError("Не се достапни примерите."));
  }, []);

  useEffect(() => {
    if (!report) return;
    let active = true;
    setError("");
    setFacts([]);
    post<{ facts: Fact[] }>("/verify", { transcript: original, report, inject_error: false })
      .then(result => { if (active) setFacts(result.facts); })
      .catch(() => { if (active) setError("Проверката не успеа."); });
    return () => { active = false; };
  }, [report, original]);

  async function run(transcript: string) {
    setText(transcript);
    setBusy(true);
    setError("");
    setReport(null);
    setFacts([]);
    try {
      const result = await loadReport(transcript);
      setOriginal(transcript);
      setSource(result.source);
      setReport(result.report);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Обработката не успеа.");
    } finally {
      setBusy(false);
    }
  }

  return <main className="dm-preview">
    <section className="dm-report">
      <h1>ДиктаМед Guard</h1>
      <p>Само за синтетички примери. Изберете диктат или внесете свој текст.</p>
      <div className="dm-add">{samples.map(s =>
        <button key={s.id} disabled={busy} onClick={() => run(s.reference_transcript)}>{s.id}</button>
      )}</div>
      <label>Транскрипт
        <textarea rows={6} maxLength={4000} disabled={busy} value={text}
          onChange={e => { setText(e.target.value); setReport(null); setFacts([]); }} />
      </label>
      <button disabled={!text.trim() || busy} onClick={() => run(text)}>
        {busy ? "Се обработува…" : "Подготви извештај"}
      </button>
      {error && <p role="alert">{error}</p>}
      {report && <><h2>Проверка на наодите</h2>
        <div aria-live="polite">{facts.map(f =>
          <div key={f.field} className="dm-fact" data-ok={f.status === "SUPPORTED"}>
            <strong>{f.field} · {f.status}</strong>
            <div>{f.evidence}</div><small>{f.reason}</small>
          </div>)}</div></>}
    </section>
    <ReportPanel report={report} source={source} onChange={setReport} />
  </main>;
}

createRoot(document.getElementById("report-root")!).render(<ReportPreview />);
