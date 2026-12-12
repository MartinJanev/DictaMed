// SHARED: owns pipeline state and calls the endpoints in order 1 -> 2 -> 3.
import { useEffect, useState } from "react";
import { post, type Fact, type Report, type TranscriptSource } from "./api";
import RecorderPanel from "./panels/RecorderPanel";
import ReportPanel from "./panels/ReportPanel";
import { loadReport, type ReportOrigin } from "./panels/ReportSource";
import EvidencePanel from "./panels/EvidencePanel";
import DoctorProfile from "./panels/DoctorProfile";
import DocumentPanel from "./panels/DocumentPanel";
import { patientName } from "./pii";
import { approvalLine, doctors, type Assignment } from "./doctors";

export default function App() {
  const [transcript, setTranscript] = useState("");
  const [transcriptSource, setTranscriptSource] = useState<TranscriptSource>("live");
  const [report, setReport] = useState<Report | null>(null);
  const [reportSource, setReportSource] = useState<ReportOrigin>();
  const [facts, setFacts] = useState<Fact[]>([]);
  const [injectError, setInjectError] = useState(false);
  const [selected, setSelected] = useState<[number, number] | null>(null); // clicked fact's evidence span
  const [error, setError] = useState("");
  // 2.4: demo profile, not authentication. Nothing preselected (multimodal): without it the doctor types name and appointment at export.
  const [profile, setProfile] = useState<Assignment | null>(null);

  const [patient, setPatient] = useState(""); // shown at the top of the report; prefilled from the dictation

  async function onTranscript(t: string, source: TranscriptSource = "live") {
    setPatient(patientName(t) ?? "");
    setTranscript(t);
    setTranscriptSource(source);
    setSelected(null);
    setReport(null);
    setReportSource(undefined);
    setFacts([]);
    try {
      const r = await loadReport(t); // body + X-Report-Source (live / cached / rules)
      setReportSource(r.source);
      setReport(r.report);
    } catch (e) {
      setError(friendly(e));
    }
  }

  const doctor = profile ? doctors.find((d) => d.id === profile.doctorId) : undefined;
  const role = doctor?.role ?? null;
  const [verifying, setVerifying] = useState(false); // export waits: old facts must not approve a new report

  // Re-verify whenever the report is (re)generated, edited, the inject toggle flips or the role changes.
  useEffect(() => {
    if (!report) return;
    setVerifying(true);
    post<{ facts: Fact[] }>("/verify", { transcript, report, inject_error: injectError, role })
      .then((r) => {
        setFacts(r.facts);
        setSelected(null); // a span from the old facts may point at a different sentence
      })
      .catch((e) => setError(friendly(e)))
      .finally(() => setVerifying(false));
  }, [transcript, report, injectError, role]);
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
          <span>{doctor && profile ? `${doctor.name} · ${profile.department}` : "Не е избран демо лекар"}</span>
          <span className="dm-demo-chip">Демо, синтетички податоци</span>
        </div>
      </header>
      <main className="dm-page">
        <div className="dm-page-title">
          <h1>Нов извештај од преглед</h1>
          <p>{today} · Диктирајте по прегледот, проверете ги наодите и одобрете.</p>
        </div>
        {error && <p role="alert" className="dm-alert">{error}</p>}
        <DoctorProfile value={profile} onChange={setProfile} />
        <RecorderPanel transcript={transcript} highlight={selected} onTranscript={onTranscript} />
        <DocumentPanel report={report} patient={patient} />
        <div className="dm-workspace">
          <ReportPanel patient={patient} onPatient={setPatient} report={report} source={reportSource} transcript={transcript} onChange={setReport} />
          <EvidencePanel
            patient={patient}
            transcript={transcript}
            report={report}
            facts={facts}
            transcriptSource={transcriptSource}
            injectError={injectError}
            onInjectError={setInjectError}
            onSelect={setSelected}
            doctorProfile={profile ? approvalLine(profile) : undefined}
            reportSource={reportSource}
            role={role}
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
