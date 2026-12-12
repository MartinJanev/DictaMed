// OWNER: Member 3 (Martanac)
// App.tsx re-runs /verify after every report edit; confirmations reset with each new set of facts.
import { useEffect, useState } from "react";
import type { Fact, Report, Status, TranscriptSource } from "../api";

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
  transcriptSource?: TranscriptSource; // "cached" -> DOCX says "Извор: кеширан пример"
  injectError: boolean;
  onInjectError: (v: boolean) => void;
  doctorProfile?: string; // 2.4: the chosen demo profile; without it the doctor types a name
  onSelect?: (span: [number, number] | null) => void; // 3.3: click a fact -> App marks its evidence in the transcript
}

const show = (v: Fact["value"]) => (Array.isArray(v) ? "[] (експлицитно нема)" : String(v));

export default function EvidencePanel({
  transcript, report, facts, transcriptSource = "live", injectError, onInjectError, doctorProfile, onSelect,
}: Props) {
  // Demo value so the export works at once; the doctor overwrites it.
  const [doctor, setDoctor] = useState(
    `д-р Демо Лекар\nДемо клиника, општа медицина\nТермин: ${new Date().toLocaleDateString("mk-MK")} ${new Date().toLocaleTimeString("mk-MK", { hour: "2-digit", minute: "2-digit" })}`,
  );
  const [acknowledged, setAcknowledged] = useState<string[]>([]);
  const [sha, setSha] = useState("");
  const [reportId, setReportId] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    setAcknowledged([]);
    setSha("");
    setReportId("");
  }, [facts]);
  const signer = doctorProfile ?? doctor;

  // Whole-report status, derived from the facts: says "matches the dictation", never "medically correct".
  const empty = !!report && Object.values(report).every((v) => v == null); // the server refuses it too (409)
  const has = (...s: Status[]) => facts.some((f) => s.includes(f.status));
  const overall: [string, string] | null = !report ? null
    : empty ? ["red", "Празен извештај"]
    : has("CONTRADICTED", "MISSING") ? ["red", "Неусогласен со диктатот: противречност или испуштен факт"]
    : has("UNSUPPORTED", "REVIEW_REQUIRED") ? ["goldenrod", "Потребна е проверка"]
    : ["green", "Усогласен со диктатот"];
  const pending = facts.filter((f) => f.status !== "SUPPORTED" && !acknowledged.includes(f.field)).length;

  async function exportDocx() {
    setError("");
    // Not api.post(): that parses JSON, this is a binary DOCX. The server re-verifies and answers 409 if unconfirmed.
    const r = await fetch("/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript, report, facts, source: injectError ? "injected" : transcriptSource, doctor: signer, acknowledged }),
    });
    if (!r.ok) {
      const body = await r.text();
      let detail = body;
      try { const d = JSON.parse(body).detail; if (typeof d === "string") detail = d; } catch { /* not JSON */ }
      return setError(`Извозот е одбиен (${r.status}): ${detail}`);
    }
    setSha(r.headers.get("X-SHA256") ?? "");
    setReportId(r.headers.get("X-Report-Id") ?? "");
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
      {injectError && (
        <p><mark>СИМУЛИРАНА ГРЕШКА: резултатите се означени source: injected</mark></p>
      )}
      {overall && (
        <p role="status" style={{ borderLeft: `6px solid ${overall[0]}`, paddingLeft: 8 }}>
          <b>{overall[1]}</b>
          <br /><small>Проверка наспроти транскриптот, не медицинска проценка.</small>
        </p>
      )}
      <ul>
        {facts.map((f) => (
          <li key={f.field} onClick={() => onSelect?.(f.span ?? null)}
              style={{ borderLeft: `4px solid ${COLOR[f.status]}`, paddingLeft: 8, cursor: onSelect ? "pointer" : undefined }}>
            <b>{f.field}</b>: {show(f.value)}{f.unit && ` ${f.unit}`} — {f.status}
            {f.evidence && <div><small>„{f.evidence}“</small></div>}
            {f.reason && f.status !== "SUPPORTED" && <div><small style={{ color: COLOR[f.status] }}>{f.reason}</small></div>}
            {f.status !== "SUPPORTED" && (
              <label>
                <input
                  type="checkbox"
                  checked={acknowledged.includes(f.field)}
                  onChange={(e) =>
                    setAcknowledged((a) => (e.target.checked ? [...a, f.field] : a.filter((x) => x !== f.field)))
                  }
                />
                Потврдувам
              </label>
            )}
          </li>
        ))}
      </ul>
      {doctorProfile
        ? <p style={{ whiteSpace: "pre-line" }}><small>{doctorProfile}</small></p>
        : (
          <label style={{ display: "block" }}>
            <small>Лекар и термин (се пишува во DOCX)</small>
            <textarea
              rows={3}
              style={{ display: "block", width: "100%", boxSizing: "border-box" }}
              placeholder={"д-р Име Презиме\nУстанова, одделение\nТермин: датум и час"}
              value={doctor}
              onChange={(e) => setDoctor(e.target.value)}
            />
          </label>
        )}
      <button disabled={!report || empty || !signer.trim() || pending > 0} onClick={exportDocx}>
        Одобри и извези DOCX
      </button>
      {(() => {
        // Say why the button is disabled: a silent grey button looks broken.
        const why = [
          !report && "нема извештај: кликнете „Пример: …“ или снимете диктат",
          report && empty && "извештајот е празен",
          report && !signer.trim() && "внесете „Лекар и термин“",
          pending > 0 && `штиклирајте „Потврдувам“ кај означените полиња (${pending})`,
        ].filter(Boolean);
        return why.length > 0 && (
          <p style={{ color: "#8a5a00" }}><small>За извоз: {why.join("; ")}.</small></p>
        );
      })()}
      {error && <p role="alert" style={{ color: "crimson" }}>{error}</p>}
      {sha && <footer><small>Број на извештај: <code>{reportId}</code> · SHA-256: <code>{sha}</code></small></footer>}
    </section>
  );
}
