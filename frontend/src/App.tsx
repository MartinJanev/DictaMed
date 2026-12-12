// SHARED: owns pipeline state and calls the endpoints in order 1 -> 2 -> 3.
import { useEffect, useState } from "react";
import { post, type Fact, type Report, type TranscriptSource } from "./api";
import RecorderPanel from "./panels/RecorderPanel";
import ReportPanel from "./panels/ReportPanel";
import { loadReport, type ReportOrigin } from "./panels/ReportSource";
import EvidencePanel from "./panels/EvidencePanel";
import DocumentPanel from "./panels/DocumentPanel";
import DoctorProfile from "./panels/DoctorProfile";
import { approvalLine, type Assignment } from "./doctors";

export default function App() {
  const [transcript, setTranscript] = useState("");
  const [transcriptSource, setTranscriptSource] = useState<TranscriptSource>("live");
  const [report, setReport] = useState<Report | null>(null);
  const [reportSource, setReportSource] = useState<ReportOrigin>();
  const [facts, setFacts] = useState<Fact[]>([]);
  const [injectError, setInjectError] = useState(false);
  const [selected, setSelected] = useState<[number, number] | null>(null); // clicked fact's evidence span
  const [error, setError] = useState("");
  const [profile, setProfile] = useState<Assignment | null>(null); // 2.4: demo profile, none until the doctor picks one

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

  return (
    <main style={{ fontFamily: "system-ui", padding: 16 }}>
      <h1>ДиктаМед Guard</h1>
      {error && <p role="alert" style={{ color: "crimson" }}>{error}</p>}
      <DoctorProfile value={profile} onChange={setProfile} />
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 16 }}>
        <div>
          <RecorderPanel transcript={transcript} highlight={selected} onTranscript={onTranscript} />
          <DocumentPanel report={report} />
        </div>
        <ReportPanel report={report} source={reportSource} onChange={setReport} />
        <EvidencePanel
          transcript={transcript}
          report={report}
          facts={facts}
          transcriptSource={transcriptSource}
          injectError={injectError}
          onInjectError={setInjectError}
          onSelect={setSelected}
          doctorProfile={profile ? approvalLine(profile) || undefined : undefined}
        />
      </div>
    </main>
  );
}
