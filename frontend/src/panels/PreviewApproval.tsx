// Standalone /report.html only. The main application owns its EvidencePanel.
import { useEffect, useState } from "react";
import { post, type Fact, type Report } from "../api";
import type { ReportOrigin } from "./ReportSource";

type Props = {
  doctor: string;
  report: Report;
  transcript: string;
  source?: ReportOrigin;
};

const statuses: Record<Fact["status"], string> = {
  SUPPORTED: "Поткрепено",
  CONTRADICTED: "Противречност",
  MISSING: "Пропуштено",
  UNSUPPORTED: "Нема доказ",
  REVIEW_REQUIRED: "Потребен е преглед",
};

export default function PreviewApproval({ doctor, report, transcript, source }: Props) {
  const [facts, setFacts] = useState<Fact[]>();
  const [checked, setChecked] = useState<string[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    post<{ facts: Fact[] }>("/verify", { transcript, report, inject_error: false })
      .then(result => { if (active) setFacts(result.facts); })
      .catch(() => { if (active) setError("Проверката не успеа."); });
    return () => { active = false; };
  }, [report, transcript]);

  const canExport = Boolean(doctor && facts?.length && Object.values(report).some(v => v !== null)
    && facts.every(f => f.status === "SUPPORTED" || checked.includes(f.field)));

  async function download() {
    if (!canExport || busy) return;
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/export", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ transcript, report, facts, doctor, acknowledged: checked,
          source: source === "cached" ? "cached" : "live" }),
      });
      if (!response.ok) throw new Error();
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "DiktaMed-demo.docx";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      setError("Извозот не успеа. Проверете го извештајот и потврдите.");
    } finally {
      setBusy(false);
    }
  }

  return <>
    <h2>Проверка на наодите</h2>
    <div aria-live="polite">
      {!facts && !error && <p>Се проверува…</p>}
      {facts?.length === 0 && <p>Нема наоди за извоз.</p>}
      {facts?.map(f => <div key={f.field} className="dm-fact" data-ok={f.status === "SUPPORTED"}>
        <strong>{f.field} · {statuses[f.status]}</strong>
        <div>{f.evidence}</div><small>{f.reason}</small>
        {f.status !== "SUPPORTED" && <label className="dm-check">
          <input type="checkbox" checked={checked.includes(f.field)}
            onChange={e => setChecked(e.target.checked ? [...checked, f.field] : checked.filter(k => k !== f.field))} />
          Потврдувам
        </label>}
      </div>)}
    </div>
    <div className="dm-signoff">{doctor}</div>
    <button disabled={!canExport || busy} onClick={download}>Одобри и извези DOCX</button>
    {error && <p role="alert">{error}</p>}
  </>;
}
