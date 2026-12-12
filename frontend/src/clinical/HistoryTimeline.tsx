import { useState } from "react"
import type { MedicalDocument } from "./types"
import Continuity from "./Continuity"
import { approvedHistory } from "./workspace"

const views = ["Општа медицина","Пулмологија","Кардиологија","Гастроентерологија","Ендокринологија"]
const cite = (d: MedicalDocument) => <small>{d.date} · {d.source} · {d.id}</small>

export default function HistoryTimeline({docs, specialty}: {docs: MedicalDocument[]; specialty?: string}) {
  const [view, setView] = useState(specialty ?? "")
  const {history:approved} = approvedHistory(docs)
  const relevant = approved.filter(d => d.specialty === view)
  const ordered = [...relevant,...approved.filter(d => d.specialty !== view)]
  const controls = approved.filter(d => d.followUps.length)
  return <>
    <div className="cw-row">
      <h2>Медицинска историја</h2>
      <label>Прво прикажи <select value={view} onChange={e => setView(e.target.value)}>
        <option value="">По датум</option>
        {views.map(v => <option key={v}>{v}</option>)}
      </select></label>
    </div>
    <p>Претходните наоди важат за наведениот датум. Проверете ја тековната состојба одделно.</p>
    {view && !relevant.length && <p>Нема одобрени наоди за избраната специјалност.</p>}
    <div className="cw-grid">
      {ordered.map(d => <article key={d.id}>
        <strong>{d.specialty}</strong> {cite(d)}
        {d.observations.map(o => <div key={o.label}>{o.label} · <b>{o.value} {o.unit}</b></div>)}
      </article>)}
    </div>
    <h2 id="documents">Претходни документи · {docs.length}</h2>
    {!docs.length && <p>Нема претходна документација.</p>}
    {docs.map(d => <details className="cw-doc" key={d.id}>
      <summary>{d.date} · {d.specialty} · {d.type} · {d.status === "APPROVED" ? "Одобрен" : "Непотврден"} · {d.source} {d.id}</summary>
      <p>{d.doctor} · {d.organization} · {d.patient_id} / {d.encounter_id}</p>
      <strong>{d.summary}</strong>
      {d.observations.map(o => <div key={o.label}>{o.label} · {o.value} {o.unit}</div>)}
      {d.followUps.map(f => <div key={f.text}>{f.kind} · {f.text}</div>)}
    </details>)}
    <h2 id="follow">Контроли и упати</h2>
    {!controls.length && <p>Нема документирани контроли или упати.</p>}
    {controls.map(d => d.followUps.map(f => <div key={d.id + f.text}>{f.kind} · {f.text} {cite(d)}</div>))}
    <Continuity docs={docs}/>
  </>
}
