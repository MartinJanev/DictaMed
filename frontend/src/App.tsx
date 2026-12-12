// SHARED: owns pipeline state and calls the endpoints in order 1 -> 2 -> 3.
import { useEffect, useState } from "react";
import { post, type Fact, type Report, type TranscriptSource } from "./api";
import RecorderPanel from "./panels/RecorderPanel";
import ReportPanel from "./panels/ReportPanel";
import { loadReport, type ReportOrigin } from "./panels/ReportSource";
import EvidencePanel from "./panels/EvidencePanel";
import DoctorProfile from "./panels/DoctorProfile";
import { approvalLine, assignment, doctors } from "./doctors";

export default function App() {
  const [transcript, setTranscript] = useState("");
  const [transcriptSource, setTranscriptSource] = useState<TranscriptSource>("live");
  const [report, setReport] = useState<Report | null>(null);
  const [reportSource, setReportSource] = useState<ReportOrigin>();
  const [facts, setFacts] = useState<Fact[]>([]);
  const [injectError, setInjectError] = useState(false);
  const [selected, setSelected] = useState<[number, number] | null>(null); // clicked fact's evidence span
  const [error, setError] = useState("");
  const [profile, setProfile] = useState(() => assignment(doctors[0])); // 2.4: demo profile, not authentication

  async function onTranscript(t: string, source: TranscriptSource = "live") {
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
      setError(String(e));
    }
  }

  // Re-verify whenever the report is (re)generated, edited, or the inject toggle flips.
  useEffect(() => {
    if (!report) return;
    post<{ facts: Fact[] }>("/verify", { transcript, report, inject_error: injectError })
      .then((r) => {
        setFacts(r.facts);
        setSelected(null); // a span from the old facts may point at a different sentence
      })
      .catch((e) => setError(String(e)));
  }, [transcript, report, injectError]);

  const doctor = doctors.find((d) => d.id === profile.doctorId);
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
          <span>{doctor?.name} · {profile.department}</span>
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
        <div className="dm-workspace">
          <ReportPanel report={report} source={reportSource} transcript={transcript} onChange={setReport} />
          <EvidencePanel
            transcript={transcript}
            report={report}
            facts={facts}
            transcriptSource={transcriptSource}
            injectError={injectError}
            onInjectError={setInjectError}
            onSelect={setSelected}
            doctorProfile={approvalLine(profile)}
          />
        </div>
        <footer className="dm-footer">
          Проверката е наспроти транскриптот, не медицинска проценка. Конечната одлука е на лекарот.
        </footer>
      </main>
    </>
  );
}
