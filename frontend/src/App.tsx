// SHARED: owns pipeline state and calls the endpoints in order 1 -> 2 -> 3.
import { useEffect, useState } from "react";
import { post, type Fact, type Report, type TranscriptSource } from "./api";
import RecorderPanel from "./panels/RecorderPanel";
import ReportPanel from "./panels/ReportPanel";
import { loadReport, type ReportOrigin } from "./panels/ReportSource";
import EvidencePanel from "./panels/EvidencePanel";

export default function App() {
  const [transcript, setTranscript] = useState("");
  const [transcriptSource, setTranscriptSource] = useState<TranscriptSource>("live");
  const [report, setReport] = useState<Report | null>(null);
  const [reportSource, setReportSource] = useState<ReportOrigin>();
  const [facts, setFacts] = useState<Fact[]>([]);
  const [injectError, setInjectError] = useState(false);
  const [error, setError] = useState("");

  async function onTranscript(t: string, source: TranscriptSource = "live") {
    setTranscript(t);
    setTranscriptSource(source);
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
      .then((r) => setFacts(r.facts))
      .catch((e) => setError(String(e)));
  }, [transcript, report, injectError]);

  return (
    <main style={{ fontFamily: "system-ui", padding: 16 }}>
      <h1>ДиктаМед Guard</h1>
      {error && <p role="alert" style={{ color: "crimson" }}>{error}</p>}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 16 }}>
        <RecorderPanel transcript={transcript} onTranscript={onTranscript} />
        <ReportPanel report={report} source={reportSource} onChange={setReport} />
        <EvidencePanel
          transcript={transcript}
          report={report}
          facts={facts}
          transcriptSource={transcriptSource}
          injectError={injectError}
          onInjectError={setInjectError}
        />
      </div>
    </main>
  );
}
