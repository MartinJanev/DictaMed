/// <reference types="vite/client" />
// OWNER: Member 2 (MakyBoss)
import { useEffect, useState } from "react";
import type { Medication, Report } from "../api";
import "./ReportPanel.css";

import ReportSource, { type ReportOrigin } from "./ReportSource";
import Terminology from "./Terminology";

interface Props {
  report: Report | null;
  transcript?: string;
  source?: ReportOrigin;
  onChange: (report: Report) => void;
  patient?: string; // name at the top of the report: from the dictation, or typed by the doctor
  onPatient?: (name: string) => void;
}

const numbers = [
  ["duration_days", "Траење", "дена"],
  ["temperature_c", "Температура", "°C"],
  ["spo2", "Сатурација", "%"],
  ["pulse_bpm", "Пулс", "уд./мин"],
  ["bp_systolic", "Систолен притисок", "mmHg"],
  ["bp_diastolic", "Дијастолен притисок", "mmHg"],
  ["follow_up_days", "Контрола по", "дена"],
] as const;

function ListField({ label, value, change }: {
  label: string; value: string[] | null; change: (next: string[] | null) => void;
}) {
  // Preserve a trailing comma while typing the next item.
  const [draft, setDraft] = useState(value?.join(", ") ?? "");
  // A new report (or an item removed with ✕) replaces the text, unless it already says the same.
  useEffect(() => {
    const typed = draft.split(",").map(s => s.trim()).filter(Boolean).join(", ");
    if (typed !== (value?.join(", ") ?? "")) setDraft(value?.join(", ") ?? "");
  }, [value]); // eslint-disable-line react-hooks/exhaustive-deps
  const none = value?.length === 0;
  return <div className="dm-list">
    <label>{label}
      <input disabled={none} value={draft} placeholder="Неспоменато"
        onChange={e => {
          const raw = e.target.value;
          setDraft(raw);
          const items = raw.split(",").map(s => s.trim()).filter(Boolean);
          change(items.length ? items : null);
        }}
        onBlur={() => setDraft(value?.join(", ") ?? "")} />
    </label>
    <label className="dm-check">
      <input type="checkbox" checked={none} disabled={!!value?.length}
        onChange={e => { setDraft(""); change(e.target.checked ? [] : null); }} />
      Нема
    </label>
    {!!value?.length && (
      <div className="dm-items" aria-label={`${label}: ставки`}>
        {value.map((item, i) => (
          <span className="dm-item" key={`${item}-${i}`}>
            {item}
            <button type="button" aria-label={`Отстрани „${item}“`} title="Отстрани"
              onClick={() => { const next = value.filter((_, j) => j !== i); change(next.length ? next : null); }}>✕</button>
          </span>
        ))}
      </div>
    )}
  </div>;
}

// ✕ next to a text field: drop the value (the field then reads "Неспоменато" and is checked again).
function Clear({ show, onClear, what }: { show: boolean; onClear: () => void; what: string }) {
  return show ? <button type="button" className="dm-clear" aria-label={`Отстрани ${what}`} title="Отстрани"
    onClick={onClear}>✕</button> : null;
}

function Medicines({ value, change }: {
  value: Medication[] | null; change: (next: Medication[] | null) => void;
}) {
  const [name, setName] = useState("");
  const meds = value ?? [];
  const none = value?.length === 0;
  const edit = (i: number, patch: Partial<Medication>) =>
    change(meds.map((med, index) => index === i ? { ...med, ...patch } : med));
  function add() {
    if (!name.trim() || none) return;
    change([...meds, { name: name.trim(), dose: null, unit: null, frequency: null }]);
    setName("");
  }
  return <fieldset>
    <legend>Лекови</legend>
    {meds.map((med, i) => <div className="dm-med" key={i} role="group" aria-label={"Лек " + (i+1)}>
      <label>Име<input value={med.name} required onChange={e => edit(i, { name: e.target.value })} /></label>
      <label>Доза<input type="number" min="0" step="any" placeholder="—" value={med.dose ?? ""}
        onChange={e => edit(i, { dose: e.target.value === "" ? null : e.target.valueAsNumber })} /></label>
      <label>Единица<input placeholder="—" value={med.unit ?? ""}
        onChange={e => edit(i, { unit: e.target.value || null })} /></label>
      <label>Честота<input placeholder="Неспоменато" value={med.frequency ?? ""}
        onChange={e => edit(i, { frequency: e.target.value || null })} /></label>
      <button type="button" onClick={() => change(meds.length === 1 ? null : meds.filter((_, j) => j !== i))}>
        Отстрани лек
      </button>
    </div>)}
    {!none && <div className="dm-add">
      <input aria-label="Нов лек" placeholder="Име на нов лек" value={name}
        onKeyDown={e => { if (e.key === "Enter") add(); }}
        onChange={e => setName(e.target.value)} />
      <button type="button" disabled={!name.trim()} onClick={add}>+ Додај лек</button>
    </div>}
    {!meds.length && <label className="dm-check">
      <input type="checkbox" checked={none} onChange={e => { setName(""); change(e.target.checked ? [] : null); }} />
      Изречно нема лекови
    </label>}
  </fieldset>;
}

export default function ReportPanel({ report, source, transcript, onChange, patient = "", onPatient }: Props) {
  if (!report) return <section className="dm-panel dm-report">
    <header className="dm-panel-head"><span className="dm-step">2</span><h2>Извештај</h2></header>
    <div className="dm-panel-body">
      <p className="dm-empty">По обработката на диктатот, тука ќе можете да ги уредите наодите.</p>
    </div>
  </section>;
  const update = (patch: Partial<Report>) => onChange({ ...report, ...patch });
  return <section className="dm-panel dm-report">
    <header className="dm-panel-head"><span className="dm-step">2</span><h2>Извештај</h2>
      <span className="dm-head-right"><ReportSource source={source} /></span></header>
    <div className="dm-panel-body">
    <div className="dm-patient">
      <label>Пациент
        <input value={patient} maxLength={120} placeholder="Име и презиме на пациентот"
          onChange={e => onPatient?.(e.target.value)} />
      </label>
      <small>{patient && transcript?.includes(patient) ? "Од диктатот, проверете" : patient ? "Внесено рачно" : "Не е кажано во диктатот, внесете рачно"}</small>
    </div>
    {source === "rules" && <p className="dm-warning">Проверете ги имињата и дозите на лековите со диктатот.</p>}
    <p>Секоја промена повторно се проверува. Празно поле значи дека податокот не е споменат.</p>
    {transcript && <Terminology key={transcript} transcript={transcript} />}
    <fieldset>
      <legend>Наоди и мерења</legend>
      <ListField label="Симптоми" value={report.symptoms} change={symptoms => update({ symptoms })} />
      <p>Одделете ги ставките со запирка. „Нема“ означете само при изречно негирање.</p>
      <div className="dm-fever">
        <label className="dm-check">
          <input type="checkbox" checked={report.fever === true}
            ref={el => { if (el) el.indeterminate = report.fever === null; }}
            onChange={e => update({ fever: e.target.checked })} />
          Треска
        </label>
        <span>{report.fever === null ? "Неспоменато" : report.fever ? "Да" : "Не"}</span>
        {report.fever !== null && <button type="button" onClick={() => update({ fever: null })}>Исчисти</button>}
      </div>
      <div className="dm-numbers">
        {numbers.map(([key, label, unit]) => <label key={key}>{label}
          <span className="dm-unit">
            <input type="number" aria-label={label} min="0" max={key === "spo2" ? 100 : undefined}
              step={key === "temperature_c" ? "any" : 1} placeholder="—" value={report[key] ?? ""}
              onChange={e => {
                if (e.target.validity.valid) update({ [key]: e.target.value === "" ? null : e.target.valueAsNumber });
              }} />
            <small>{unit}</small>
          </span>
        </label>)}
      </div>
      <ListField label="Алергии" value={report.allergies} change={allergies => update({ allergies })} />
    </fieldset>
    <Medicines value={report.medications} change={medications => update({ medications })} />
    <fieldset>
      <legend>Заклучок</legend>
      <label>Дијагноза<span className="dm-with-clear"><input value={report.diagnosis ?? ""} placeholder="Неспоменато"
        onChange={e => update({ diagnosis: e.target.value || null })} />
        <Clear show={!!report.diagnosis} what="дијагноза" onClear={() => update({ diagnosis: null })} /></span></label>
      <label>Терапија<span className="dm-with-clear"><textarea rows={2} value={report.therapy ?? ""} placeholder="Неспоменато"
        onChange={e => update({ therapy: e.target.value || null })} />
        <Clear show={!!report.therapy} what="терапија" onClear={() => update({ therapy: null })} /></span></label>
      <ListField label="Препораки" value={report.recommendations}
        change={recommendations => update({ recommendations })} />
    </fieldset>
    </div>
  </section>;
}
