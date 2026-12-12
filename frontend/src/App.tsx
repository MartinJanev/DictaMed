// SHARED: owns pipeline state and calls the endpoints in order 1 -> 2 -> 3.
import { useEffect, useRef, useState } from "react";
import { post, type Fact, type Report, type TranscriptSource } from "./api";
import RecorderPanel from "./panels/RecorderPanel";
import ReportPanel from "./panels/ReportPanel";
import { loadReport, type ReportOrigin } from "./panels/ReportSource";
import EvidencePanel from "./panels/EvidencePanel";
import DocumentPanel, { type DocumentResult } from "./panels/DocumentPanel";
import { patientName } from "./pii";
import type { Role } from "./doctors";

export default function App() {
  const [transcript, setTranscript] = useState("");
  const [transcriptSource, setTranscriptSource] = useState<TranscriptSource>("live");
  const [report, setReport] = useState<Report | null>(null);
  const [reportSource, setReportSource] = useState<ReportOrigin>();
  const [facts, setFacts] = useState<Fact[]>([]);
  const [injectError, setInjectError] = useState(false);
  const [omitFact, setOmitFact] = useState(false); // demo: one fact removed from the report itself
  const beforeOmit = useRef<Report | null>(null); // the report as it was, restored when the demo is switched off

  // "Испушти факт": take the first present fact out of the report (panel, check and DOCX all see it gone);
  // switching it off puts the report back. The check then reports the dictated fact as MISSING.
  function toggleOmit(on: boolean) {
    setOmitFact(on);
    if (!report) return;
    if (!on) {
      if (beforeOmit.current) setReport(beforeOmit.current);
      beforeOmit.current = null;
      return;
    }
    const order: (keyof Report)[] = ["allergies", "medications", "diagnosis", "spo2", "temperature_c", "symptoms",
      "recommendations", "duration_days", "follow_up_days", "pulse_bpm", "therapy"];
    const field = order.find((k) => { const v = report[k]; return v !== null && !(Array.isArray(v) && !v.length); });
    if (!field) return;
    beforeOmit.current = report;
    setReport({ ...report, [field]: null, ...(field === "medications" ? { therapy: null } : {}) });
  }
  const [selected, setSelected] = useState<[number, number] | null>(null); // clicked fact's evidence span
  const [error, setError] = useState("");
  const [role, setRole] = useState<Role | null>(null); // chosen at signing; none: no role checks
  // The previous document as a second witness: only its signed sections go to the check, never into the report.
  const [prevDoc, setPrevDoc] = useState<DocumentResult | null>(null);
  const docContext = prevDoc && { sections: prevDoc.sections, patient_match: prevDoc.patient_match, sig: prevDoc.sig };
  const [asrTranscript, setAsrTranscript] = useState(""); // what Whisper (or the cache) wrote, before any correction

  const [patient, setPatient] = useState(""); // shown at the top of the report; prefilled from the dictation

  const latest = useRef(0); // only the newest report request may land: edits can overtake each other

  async function onTranscript(t: string, source: TranscriptSource = "live") {
    const id = ++latest.current;
    setPatient(patientName(t) ?? "");
    setTranscript(t);
    setOmitFact(false); beforeOmit.current = null; // a new text means a new report: the demo starts over
    setAsrTranscript(t);
    setTranscriptSource(source);
    setSelected(null);
    setReport(null);
    setReportSource(undefined);
    setFacts([]);
    try {
      const r = await loadReport(t); // body + X-Report-Source (live / cached / rules)
      if (id !== latest.current) return;
      setReportSource(r.source);
      setReport(r.report);
    } catch (e) {
      setError(friendly(e));
    }
  }

  // The doctor changed the text: draft the report again from it. The old report stays until the new one
  // arrives; the DOCX annex keeps what Whisper wrote (asrTranscript), or the typed text if there was none.
  async function onEditTranscript(t: string) {
    const id = ++latest.current;
    setTranscript(t);
    setOmitFact(false); beforeOmit.current = null; // a new text means a new report: the demo starts over
    setAsrTranscript((a) => a || t);
    setSelected(null);
    setError("");
    try {
      const r = await loadReport(t);
      if (id !== latest.current) return;
      setReportSource(r.source);
      setReport(r.report);
    } catch (e) {
      if (id === latest.current) setError(friendly(e));
    }
  }

  const [verifying, setVerifying] = useState(false); // export waits: old facts must not approve a new report

  // Re-verify whenever the report is (re)generated, edited, the inject toggle flips or the role changes.
  useEffect(() => {
    if (!report) return;
    setVerifying(true);
    post<{ facts: Fact[] }>("/verify", { transcript, report, inject_error: injectError, role, document: docContext })
      .then((r) => {
        setFacts(r.facts);
        setSelected(null); // a span from the old facts may point at a different sentence
      })
      .catch((e) => setError(friendly(e)))
      .finally(() => setVerifying(false));
  }, [transcript, report, injectError, role, docContext]);
  const today = new Date().toLocaleDateString("mk-MK", { day: "2-digit", month: "2-digit", year: "numeric" });

  return (
    <>
      <header className="dm-topbar">
        <div className="dm-brand">
          <span className="dm-brand-mark" aria-hidden="true">
            <svg viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M7 3h7l4 4v14H7z" /><path d="M14 3v4h4" /><path d="M10 13l2 2 4-4" />
            </svg>
          </span>
          ДиктаМед Guard<small>медицинска документација</small>
        </div>
        <nav aria-label="Главно мени">
          <span aria-current="page">Нов преглед</span>
        </nav>
        <div className="dm-topbar-right">
          <span className="dm-demo-chip">Демо, синтетички податоци</span>
        </div>
      </header>
      <main className="dm-page">
        <div className="dm-page-title">
          <h1>Нов извештај од преглед</h1>
          <p>{today} · Диктирајте по прегледот, проверете ги наодите и одобрете.</p>
        </div>
        {error && <p role="alert" className="dm-alert">{error}</p>}
        <RecorderPanel transcript={transcript} highlight={selected} onTranscript={onTranscript}
                       onEdit={onEditTranscript} />
        <section data-field="document"><DocumentPanel report={report} patient={patient} onDocument={setPrevDoc} /></section>
        <div className="dm-workspace">
          <ReportPanel patient={patient} onPatient={setPatient} report={report} source={reportSource} transcript={transcript} onChange={setReport} facts={facts} />
          <EvidencePanel
            patient={patient}
            transcript={transcript}
            report={report}
            facts={facts}
            transcriptSource={transcriptSource}
            injectError={injectError}
            omitFact={omitFact}
            onOmitFact={toggleOmit}
            onInjectError={setInjectError}
            onSelect={setSelected}
            reportSource={reportSource}
            role={role}
            onRole={setRole}
            transcriptOriginal={asrTranscript !== transcript ? asrTranscript : null}
            previousDocument={docContext}
            verifying={verifying}
          />
        </div>
        <footer className="dm-footer">
          Проверката е наспроти транскриптот, не медицинска проценка. Конечната одлука е на лекарот.
        </footer>
      </main>
    </>
  );
}

// The team key serves one model request at a time; say so instead of a raw "Error: …".
function friendly(e: unknown): string {
  const text = e instanceof Error ? e.message : String(e);
  if (/Во тек е друго барање|429/.test(text))
    return "Моделот моментално обработува друго барање (едно по едно за тимот). Обидете се повторно за неколку секунди.";
  return text;
}
