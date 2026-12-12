// OWNER: Member 1 (Lamp). Multimodal: a prior medical document read with OCR on VEZILKA, compared with the dictation.
import { useEffect, useState } from "react";
import { post, type Report } from "../api";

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
  onText?: (text: string) => void; // no dictation yet: the masked document text becomes the source of the report
}

export default function DocumentPanel({ report, onText }: Props) {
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
    try {
      const r = await fetch("/document", { method: "POST", body: form });
      const body = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(body.detail ?? `HTTP ${r.status}`);
      setDoc(body as DocumentResult);
      // /report refuses text that already holds mask tags, so they become a neutral word (identifiers stay gone).
      if (!report && onText && body.text?.trim()) onText(body.text.replace(/\[[A-Z]+_\d+\]/g, "(скриено)"));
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
    <section className="dm-panel" style={{ marginTop: 16 }}>
      <header className="dm-panel-head">
        <h2>Претходен документ</h2>
        <span className="dm-head-right dm-chip">OCR · ВЕЗИЛКА</span>
      </header>
      <div className="dm-panel-body">
      <p className="dm-hint">
        Отпусна листа, упат или наод (слика или PDF). Без диктат, извештајот се прави од документот; со диктат,
        документот само се споредува со него.
      </p>
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        <label>
          📄 Додај документ{" "}
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp,application/pdf"
            disabled={busy}
            onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])}
          />
        </label>
        <button className="dm-btn" onClick={trySample} disabled={busy}>
          Пример документ
        </button>
        <select value={engine} onChange={(e) => setEngine(e.target.value)} disabled={busy}>
          {ENGINES.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
      </div>
      {busy && <p>Се чита документот…</p>}
      {error && <p role="alert" style={{ color: "crimson" }}>{error}</p>}

      {doc && (
        <>
          <p>
            <small style={{ padding: "2px 6px", borderRadius: 4, background: "#e7f1ff" }}>
              Од документ ({doc.engine}), не од диктатот. Личните податоци се маскирани.
            </small>
          </p>
          {warnings.map((w, i) => (
            <div
              key={i}
              style={{
                borderLeft: `4px solid ${w.level === "danger" ? "red" : "#6c8ebf"}`,
                paddingLeft: 8,
                margin: "6px 0",
                color: w.level === "danger" ? "crimson" : undefined,
              }}
            >
              {w.level === "danger" ? "⚠ " : ""}
              {w.message}
              <div>
                <small style={{ color: "#555" }}>„{w.evidence}“</small>
              </div>
            </div>
          ))}
          {(Object.keys(LABEL) as Kind[]).map(
            (k) =>
              byKind(k).length > 0 && (
                <div key={k}>
                  <b>{LABEL[k]}</b>
                  <ul style={{ margin: "4px 0 8px" }}>
                    {byKind(k).map((s, i) => (
                      <li key={i}>
                        {s.text}
                        {s.terms.length > 0 && <small style={{ color: "#555" }}> [{s.terms.join(", ")}]</small>}
                      </li>
                    ))}
                  </ul>
                </div>
              ),
          )}
          {doc.sections.length === 0 && <p>Во документот не се најдени познати наслови (Дијагноза:, Алергии:…).</p>}
          <button className="dm-btn" onClick={() => setShowText((v) => !v)}>{showText ? "Скриј" : "Прикажи"} го целиот текст</button>
          {showText && <pre style={{ whiteSpace: "pre-wrap", fontSize: 12, background: "#f6f6f6", padding: 8 }}>{doc.text}</pre>}
        </>
      )}
      </div>
    </section>
  );
}
