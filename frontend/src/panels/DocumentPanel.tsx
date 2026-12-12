// OWNER: Member 1 (Lamp). Multimodal: a prior medical document read with OCR on VEZILKA, compared with the dictation.
import { useEffect, useState } from "react";
import { post, type Report } from "../api";
import "./DocumentPanel.css";

type Kind = "diagnoses" | "history" | "allergies" | "medications" | "recommendations";

interface Section {
  kind: Kind;
  text: string; // verbatim OCR line, identifiers masked
  terms: string[];
}

interface DocumentResult {
  text: string;
  engine: string;
  sections: Section[];
  patient_match: boolean | null; // the report's patient named in the document; null: cannot tell
}

interface Warning {
  level: "danger" | "info";
  message: string;
  evidence: string;
}

const LABEL: Record<Kind, string> = {
  diagnoses: "Дијагнози",
  history: "Медицинска историја",
  allergies: "Алергии",
  medications: "Терапија",
  recommendations: "Препораки",
};

const ENGINES = [
  ["paddleocr-v8", "PaddleOCR"],
  ["dots.mocr", "dots.mocr"],
] as const;

interface Props {
  report: Report | null;
  patient?: string; // compared with the raw document on the server; the document's own name never comes back
}

export default function DocumentPanel({ report, patient = "" }: Props) {
  const [doc, setDoc] = useState<DocumentResult | null>(null);
  const [engine, setEngine] = useState<string>(ENGINES[0][0]);
  const [warnings, setWarnings] = useState<Warning[]>([]);
  const [busy, setBusy] = useState(false);
  const [showText, setShowText] = useState(false);
  const [error, setError] = useState("");

  async function upload(file: File) {
    setBusy(true);
    setError("");
    setDoc(null);
    const form = new FormData();
    form.append("file", file);
    form.append("engine", engine);
    form.append("patient", patient); // ponytail: checked at upload; a name typed later needs a re-upload
    try {
      const r = await fetch("/document", { method: "POST", body: form });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.detail ?? `HTTP ${r.status}`);
      setDoc(body as DocumentResult);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function trySample() {
    const blob = await (await fetch("/primer-dokument.png")).blob(); // fictional patient, shipped with the app
    upload(new File([blob], "primer-dokument.png", { type: "image/png" }));
  }

  // Compare the document with the dictated report whenever either changes. Warnings never edit the report.
  useEffect(() => {
    if (!doc) return setWarnings([]);
    post<Warning[]>("/document/check", { sections: doc.sections, report: report ?? {} })
      .then(setWarnings)
      .catch((e) => setError(String(e)));
  }, [doc, report]);

  const byKind = (k: Kind) => doc?.sections.filter((s) => s.kind === k) ?? [];

  return (
    <section className="dm-panel dm-document">
      <header className="dm-panel-head">
        <h2>Претходен документ</h2>
        <span className="dm-head-right dm-chip">{doc ? `Од документ (${doc.engine}), не од диктатот` : "OCR · ВЕЗИЛКА"}</span>
      </header>
      <div className="dm-panel-body">
      <p className="dm-hint">
        Отпусна листа, упат или наод (слика или PDF). Документот само се споредува со диктатот и предупредува;
        не го пополнува извештајот. Личните податоци се маскираат.
      </p>
      <div className="dm-doc-actions">
        <label className={"dm-btn dm-btn-primary" + (busy ? " dm-disabled" : "")}>
          Додај документ
          <input
            className="dm-visually-hidden"
            type="file"
            accept="image/png,image/jpeg,image/webp,application/pdf"
            disabled={busy}
            onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
          />
        </label>
        <button className="dm-btn" onClick={trySample} disabled={busy}>
          Пример документ
        </button>
        <label className="dm-doc-engine">OCR
        <select value={engine} onChange={(e) => setEngine(e.target.value)} disabled={busy}>
          {ENGINES.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
        </label>
      </div>
      {busy && <div className="dm-busy" role="status">Се чита документот…</div>}
      {error && <p role="alert" className="dm-alert">{error}</p>}

      {doc && (
        <>
          {doc.patient_match === false && (
            <div className="dm-doc-warning danger" role="alert">
              ⚠ Пациентот „{patient}“ не е именуван во документот. Проверете дали документот е за овој пациент.
            </div>
          )}
          {warnings.map((w, i) => (
            <div key={i} className={"dm-doc-warning" + (w.level === "danger" ? " danger" : "")}>
              {w.level === "danger" ? "⚠ " : ""}
              {w.message}
              <div className="dm-fact-evidence">„{w.evidence}“</div>
            </div>
          ))}
          {(Object.keys(LABEL) as Kind[]).map(
            (k) =>
              byKind(k).length > 0 && (
                <div key={k} className="dm-doc-section">
                  <b>{LABEL[k]}</b>
                  <ul>
                    {byKind(k).map((s, i) => (
                      <li key={i}>
                        {s.text}
                        {s.terms.length > 0 && <small className="dm-hint"> [{s.terms.join(", ")}]</small>}
                      </li>
                    ))}
                  </ul>
                </div>
              ),
          )}
          {doc.sections.length === 0 && <p className="dm-hint">Во документот не се најдени познати наслови (Дијагноза:, Алергии:…).</p>}
          <button className="dm-btn" onClick={() => setShowText((v) => !v)}>{showText ? "Скриј" : "Прикажи"} го целиот текст</button>
          {showText && <pre className="dm-doc-text">{doc.text}</pre>}
        </>
      )}
      </div>
    </section>
  );
}
