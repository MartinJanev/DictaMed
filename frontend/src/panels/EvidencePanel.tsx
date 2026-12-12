// OWNER: Member 3 (Martanac)
import { useState } from "react";
import type { Fact, Report, Status } from "../api";

const COLOR: Record<Status, string> = {
  SUPPORTED: "green",
  CONTRADICTED: "red",
  UNSUPPORTED: "orange",
  MISSING: "gray",
  REVIEW_REQUIRED: "goldenrod",
};

interface Props {
  transcript: string;
  report: Report | null;
  facts: Fact[];
  injectError: boolean;
  onInjectError: (v: boolean) => void;
}

export default function EvidencePanel({ transcript, report, facts, injectError, onInjectError }: Props) {
  const [doctor, setDoctor] = useState("");
  const [sha, setSha] = useState("");
  const [error, setError] = useState("");

  async function exportDocx() {
    setError("");
    // Not api.post(): that parses JSON, this is a binary DOCX.
    const r = await fetch("/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript, report, facts, injected_error: injectError, doctor }),
    });
    if (!r.ok) return setError(`/export: ${r.status} ${await r.text()}`);
    setSha(r.headers.get("X-SHA256") ?? "");
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await r.blob());
    a.download = "izvestaj.docx";
    a.click();
    URL.revokeObjectURL(a.href);
  }

  return (
    <section>
      <h2>Докази</h2>
      <label>
        <input type="checkbox" checked={injectError} onChange={(e) => onInjectError(e.target.checked)} />
        Внеси грешка (симулирана, само за демо)
      </label>
      <ul>
        {facts.map((f) => (
          <li key={f.field} style={{ borderLeft: `4px solid ${COLOR[f.status]}`, paddingLeft: 8 }}>
            <b>{f.field}</b>: {String(f.value)} — {f.status}
            {f.evidence && <div><small>„{f.evidence}“</small></div>}
            {f.reason && f.status !== "SUPPORTED" && <div><small style={{ color: COLOR[f.status] }}>{f.reason}</small></div>}
          </li>
        ))}
      </ul>
      <input placeholder="Име на доктор" value={doctor} onChange={(e) => setDoctor(e.target.value)} />
      <button disabled={!report || !doctor.trim()} onClick={exportDocx}>
        Одобри и извези DOCX
      </button>
      {error && <p role="alert" style={{ color: "crimson" }}>{error}</p>}
      {sha && <footer><small>SHA-256: <code>{sha}</code></small></footer>}
    </section>
  );
}
