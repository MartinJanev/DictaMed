// OWNER: Member 3 (Martanac)
// App.tsx re-runs /verify after every report edit; confirmations reset with each new set of facts.
import { useEffect, useState } from "react";
import type { Fact, Report, Status, TranscriptSource } from "../api";
import { maskText } from "../pii";
import { NEED, needOf, target } from "../need";
import { ROLE, ROLE_NEEDS, type Role } from "../doctors";
import "./EvidencePanel.css";

// Display only: plain Macedonian labels; the status codes stay in the data and the title attribute.
const STATUS: Record<Status, string> = {
  SUPPORTED: "Потврдено во диктатот",
  CONTRADICTED: "Противречи на диктатот",
  UNSUPPORTED: "Нема доказ",
  MISSING: "Испуштено од извештајот",
  REVIEW_REQUIRED: "Потребна проверка",
};
const FIELD: Record<string, string> = {
  symptoms: "Симптоми", duration_days: "Траење (дена)", fever: "Треска", temperature_c: "Температура",
  spo2: "Сатурација", pulse_bpm: "Пулс", bp_systolic: "Систолен притисок", bp_diastolic: "Дијастолен притисок",
  allergies: "Алергии", medications: "Лекови", recommendations: "Препораки", follow_up_days: "Контрола по (дена)",
  diagnosis: "Дијагноза", therapy: "Терапија", measurements: "Мерења", document: "Претходен документ",
};
const PART: Record<string, string> = { name: "име", dose: "доза", unit: "единица", frequency: "честота" };

function label(field: string) {
  const m = field.match(/^(\w+)(?:\[(\d+)\])?(?:\.(\w+))?$/);
  if (!m) return field;
  const base = m[1] === "medications" && m[2] !== undefined ? `Лек ${+m[2] + 1}` : FIELD[m[1]] ?? m[1];
  if (m[3]) return `${base} · ${PART[m[3]] ?? m[3]}`;
  return m[2] !== undefined && m[1] !== "medications" ? `${base} · ${+m[2] + 1}` : base;
}

interface Props {
  transcript: string;
  report: Report | null;
  facts: Fact[];
  transcriptSource?: TranscriptSource; // "cached" -> DOCX says "Извор: кеширан пример"
  injectError: boolean;
  omitFact?: boolean; // demo: a dictated fact dropped from the report
  onOmitFact?: (v: boolean) => void;
  onInjectError: (v: boolean) => void;
  patient?: string; // header of the DOCX
  onSelect?: (span: [number, number] | null) => void; // 3.3: click a fact -> App marks its evidence in the transcript
  reportSource?: string; // live / cached / rules: who drafted the report; printed in the DOCX
  role?: Role | null; // general / specialist: the server re-checks what the role needs
  onRole?: (role: Role | null) => void;
  transcriptOriginal?: string | null; // ASR text before the doctor corrected it; both go into the DOCX
  previousDocument?: object | null; // signed sections of the previous document; the server re-checks them
  verifying?: boolean; // /verify in flight: the facts on screen belong to the previous report
}

const show = (v: Fact["value"]) =>
  Array.isArray(v) ? "изречно нема" : v === true ? "да" : v === false ? "не" : v == null ? "—" : String(v);

// Scroll the report to a field and put the cursor in it (fields carry data-field, see ReportPanel).
function goTo(field: string) {
  const el = document.querySelector<HTMLElement>(`[data-field="${CSS.escape(field)}"]`);
  el?.scrollIntoView({ block: "center", behavior: "smooth" });
  el?.querySelector<HTMLElement>("input:not([type=checkbox]):not(:disabled), textarea")?.focus({ preventScroll: true });
}

export default function EvidencePanel({
  transcript, report, facts, transcriptSource = "live", injectError, onInjectError, omitFact = false, onOmitFact, patient = "", onSelect,
  reportSource, role = null, onRole, transcriptOriginal = null, previousDocument = null, verifying = false,
}: Props) {
  // Fill-in-the-blanks with demo defaults, so the export works at once; the doctor overwrites any blank.
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, "0");
  const [signerFields, setSignerFields] = useState({
    name: "д-р Демо Лекар",
    site: "Демо клиника, општа медицина",
    date: `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`,
    time: `${pad(now.getHours())}:${pad(now.getMinutes())}`,
  });
  const setField = (k: keyof typeof signerFields) => (e: { target: { value: string } }) =>
    setSignerFields((f) => ({ ...f, [k]: e.target.value }));
  const [y, mo, d] = signerFields.date.split("-");
  const doctor = signerFields.name.trim()
    ? [signerFields.name.trim(), signerFields.site.trim(),
       signerFields.date ? `Термин: ${d}.${mo}.${y} ${signerFields.time}`.trim() : ""].filter(Boolean).join("\n")
    : "";
  const [acknowledged, setAcknowledged] = useState<string[]>([]);
  const [sha, setSha] = useState("");
  const [reportId, setReportId] = useState("");
  const [error, setError] = useState("");

  // An edit invalidates every confirmation at once, not only when the new facts arrive.
  useEffect(() => {
    setAcknowledged([]);
    setSha("");
    setReportId("");
  }, [facts, report]);
  const signer = doctor;

  // Whole-report status, derived from the facts: says "matches the dictation", never "medically correct".
  const empty = !!report && Object.values(report).every((v) => v == null); // the server refuses it too (409)
  const has = (...s: Status[]) => facts.some((f) => s.includes(f.status));
  // A contradiction or an omission is fixed in the report (or the transcript), never ticked; only doubts are confirmed.
  const mustFix = (f: Fact) => f.status === "CONTRADICTED" || f.status === "MISSING";
  // The report minimum (server: required_facts): filled in by the doctor, never ticked.
  const required = (f: Fact) => f.status === "MISSING" && !!f.reason?.startsWith("задолжително");
  const overall: [string, string] | null = !report ? null
    : empty ? ["bad", "Празен извештај"]
    : facts.some((f) => mustFix(f) && !required(f)) ? ["bad", "Неусогласен со диктатот: противречност или испуштен факт"]
    : facts.some(required) ? ["bad", "Нецелосен извештај: пополнете ги задолжителните полиња"]
    : has("UNSUPPORTED", "REVIEW_REQUIRED") ? ["warn", "Потребна е проверка"]
    : ["ok", "Усогласен со диктатот"];
  const counts = (Object.keys(STATUS) as Status[])
    .map((st) => [st, facts.filter((f) => f.status === st).length] as const)
    .filter(([, n]) => n > 0);
  const toFix = facts.filter(mustFix).length;
  // Problems first: what blocks the export (fill in / fix), then doubts, then the green ones.
  const order = (f: Fact) => { const n = needOf(f); return n === "check" ? 1 : n ? 0 : 2; };
  const todo = facts.filter((f) => needOf(f) && !acknowledged.includes(f.field)).sort((a, b) => order(a) - order(b));
  const sorted = [...facts].sort((a, b) => order(a) - order(b));
  const tally = (n: string) => todo.filter((f) => needOf(f) === n).length;
  const pending = facts.filter((f) => f.status !== "SUPPORTED" && !mustFix(f) && !acknowledged.includes(f.field)).length;

  async function exportDocx() {
    setError("");
    // Not api.post(): that parses JSON, this is a binary DOCX. The server re-verifies and answers 409 if unconfirmed.
    const r = await fetch("/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ transcript, report, facts, source: injectError || omitFact ? "injected" : transcriptSource, doctor: signer, patient: patient || null, acknowledged, report_source: reportSource ?? null, role,
        transcript_original: transcriptOriginal, document: previousDocument }),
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
    <section className="dm-panel">
      <header className="dm-panel-head">
        <span className="dm-step">3</span><h2>Проверка и одобрување</h2>
      </header>
      <div className="dm-panel-body">
        <label className="dm-toggle">
          <input type="checkbox" checked={injectError} onChange={(e) => onInjectError(e.target.checked)} />
          Внеси грешка (симулирана, само за демо)
        </label>
        {onOmitFact && (
          <label className="dm-toggle">
            <input type="checkbox" checked={omitFact} onChange={(e) => onOmitFact(e.target.checked)} />
            Испушти факт (симулиран пропуст, само за демо)
          </label>
        )}
        {omitFact && <p className="dm-sim">Симулиран пропуст: еден факт е тргнат од самиот извештај. Исклучете го копчето за да се врати.</p>}
        {injectError && <p className="dm-sim">Симулирана грешка: резултатите се означени како внесена грешка.</p>}
        {!report && <p className="dm-empty" style={{ marginTop: 12 }}>Наодите ќе се проверат кога ќе има извештај.</p>}
        {report && todo.length > 0 && (
          // The to-do list: one button per open problem; a click jumps to the field in the report.
          <div role="alert" className={"dm-todo " + (todo.some((f) => needOf(f) !== "check") ? "fix" : "check")}
               key={todo.length}>
            <b>⚠ Не е готово за извоз</b>
            <small>{[tally("fill") && `${tally("fill")} да се пополнат`, tally("fix") && `${tally("fix")} да се поправат`,
                     tally("check") && `${tally("check")} да се потврдат`].filter(Boolean).join(" · ")}</small>
            <div className="dm-todo-items">
              {todo.map((f) => (
                <button type="button" key={f.field} className={"dm-todo-item " + needOf(f)}
                        onClick={() => { goTo(target(f.field)); onSelect?.(f.span ?? null); }}>
                  {label(f.field)}: {NEED[needOf(f)!]}
                </button>
              ))}
            </div>
          </div>
        )}
        {overall && !todo.length && (
          <div role="status" className={"dm-overall " + overall[0]}>
            <div>
              <b>{overall[1]}</b>
              <small>Проверка наспроти транскриптот, не медицинска проценка.</small>
            </div>
          </div>
        )}
        {counts.length > 0 && (
          <div className="dm-counts">
            {counts.map(([st, n]) => <span key={st} className={"dm-badge st-" + st}>{STATUS[st]}: {n}</span>)}
          </div>
        )}
        <ul className="dm-facts">
          {sorted.map((f) => (
            <li key={f.field} className={"dm-fact st-" + f.status} onClick={() => onSelect?.(f.span ?? null)}
                title={f.evidence ? "Клик за да се означи доказот во транскриптот" : undefined}>
              <div className="dm-fact-top">
                <span className="dm-fact-field">{label(f.field)}</span>
                <span className="dm-fact-value">{show(f.value)}{f.unit && ` ${f.unit}`}</span>
                <span className={"dm-badge st-" + f.status} title={f.status}>{required(f) ? "Задолжително" : STATUS[f.status]}</span>
              </div>
              {f.evidence && <div className="dm-fact-evidence">„{maskText(f.evidence)}“</div>}
              {f.reason && f.status !== "SUPPORTED" && (
                <div className={"dm-fact-reason dm-reason-" + f.status}>{f.reason}</div>
              )}
              {mustFix(f) && (
                <div className="dm-fact-ack">{required(f)
                  ? "Задолжително: пополнете го полето во извештајот."
                  : "Поправете ја вредноста во извештајот, или транскриптот ако Whisper погрешил."}</div>
              )}
              {f.status !== "SUPPORTED" && !mustFix(f) && (
                <label className="dm-fact-ack" onClick={(e) => e.stopPropagation()}>
                  <input
                    type="checkbox"
                    checked={acknowledged.includes(f.field)}
                    onChange={(e) =>
                      setAcknowledged((a) => (e.target.checked ? [...a, f.field] : a.filter((x) => x !== f.field)))
                    }
                  />
                  Прегледав, потврдувам
                </label>
              )}
            </li>
          ))}
        </ul>
        <div className="dm-sign">
          <fieldset className="dm-signer-fields">
                <legend>Лекар и термин (се пишува во DOCX)</legend>
                <label>Лекар<input value={signerFields.name} onChange={setField("name")} placeholder="д-р Име Презиме" /></label>
                <label>Установа, одделение
                  <input value={signerFields.site} onChange={setField("site")} placeholder="Установа, одделение" />
                </label>
                <label>Датум на термин<input type="date" value={signerFields.date} onChange={setField("date")} /></label>
                <label>Час<input type="time" value={signerFields.time} onChange={setField("time")} /></label>
                <label>Улога
                  <select value={role ?? ""} onChange={(e) => onRole?.((e.target.value || null) as Role | null)}>
                    <option value="">—</option>
                    {(Object.keys(ROLE) as Role[]).map((r) => <option key={r} value={r}>{ROLE[r]}</option>)}
                  </select>
                </label>
                {role && <small className="dm-hint">За извоз: {ROLE_NEEDS[role]}.</small>}
          </fieldset>
          <button className="dm-btn dm-btn-primary dm-btn-block"
                  disabled={!report || empty || !signer.trim() || pending > 0 || toFix > 0 || verifying || injectError || omitFact} onClick={exportDocx}>
            {toFix > 0 ? `Поправете ${toFix} ${toFix === 1 ? "поле" : "полиња"} пред извоз`
              : pending > 0 ? `Потврдете ${pending} ${pending === 1 ? "поле" : "полиња"} пред извоз`
              : "Одобри и извези DOCX"}
          </button>
          {(() => {
            // Say why the button is disabled: a silent grey button looks broken.
            const why = [
              !report && "нема извештај: изберете пробен диктат или снимете",
              report && empty && "извештајот е празен",
              report && !signer.trim() && "внесете име на лекар",
              toFix > 0 && `поправете ги противречните и испуштените полиња (${toFix})`,
              pending > 0 && `штиклирајте „Прегледав, потврдувам“ кај секое означено поле (${pending})`,
              verifying && "проверката е во тек",
              injectError && "исклучете „Внеси грешка“ (симулацијата не се извезува)",
              omitFact && "исклучете „Испушти факт“ (симулацијата не се извезува)",
            ].filter(Boolean);
            return why.length > 0 && <p className="dm-pending">За извоз: {why.join("; ")}.</p>;
          })()}
          {error && <p role="alert" className="dm-alert">{error}</p>}
          {sha && (
            <div className="dm-receipt" role="status">
              <div className="dm-receipt-head">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round"
                     strokeLinejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" /></svg>
                <div>
                  <b>Извештајот е одобрен и преземен</b>
                  <span>Датотеката „izvestaj.docx“ е во преземањата.</span>
                </div>
              </div>
              <dl>
                <dt>Број на извештај</dt><dd>{reportId}</dd>
              </dl>
              <details>
                <summary>Проверка на интегритет</summary>
                <p>SHA-256 на одобрените податоци. Секоја подоцнежна промена дава друг отпечаток.</p>
                <code>{sha}</code>
              </details>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
