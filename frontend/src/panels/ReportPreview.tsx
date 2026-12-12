// Independent development page for Member 2. No changes to the shared application.
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import type { Report, Sample } from "../api";
import { approvalLine, type Assignment } from "../doctors";
import DoctorProfile from "./DoctorProfile";
import PreviewApproval from "./PreviewApproval";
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
  const [profile, setProfile] = useState<Assignment | null>(null);
  const doctor = profile ? approvalLine(profile) : "";
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    fetch("/samples").then(r => r.json()).then(setSamples)
      .catch(() => setError("Не се достапни примерите."));
  }, []);

  async function run(transcript: string) {
    setText(transcript);
    setBusy(true);
    setError("");
    setReport(null);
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
    <DoctorProfile value={profile} onChange={setProfile} />
    <section className="dm-report">
      <h1>ДиктаМед Guard</h1>
      <p>Само за синтетички диктат од еден лекар по прегледот. Разговор за време на прегледот не е поддржан.</p>
      <div className="dm-add">{samples.map(s =>
        <button key={s.id} disabled={busy} onClick={() => run(s.reference_transcript)}>{s.id}</button>
      )}</div>
      <label>Транскрипт
        <textarea rows={6} maxLength={4000} disabled={busy} value={text}
          onChange={e => { setText(e.target.value); setReport(null); }} />
      </label>
      <button disabled={!text.trim() || busy} onClick={() => run(text)}>
        {busy ? "Се обработува…" : "Подготви извештај"}
      </button>
      {error && <p role="alert">{error}</p>}
      {report && <PreviewApproval key={JSON.stringify([doctor, revision])}
        doctor={doctor} transcript={original} report={report} source={source} />}
    </section>
    <ReportPanel key={doctor} report={report} source={source} transcript={original}
      onChange={next => { setReport(next); setRevision(v => v + 1); }} />
  </main>;
}

createRoot(document.getElementById("report-root")!).render(<ReportPreview />);
