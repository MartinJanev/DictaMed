import { useState } from "react"
import type { MedicalDocument } from "./types"
import { approvedHistory } from "./workspace"

const plain:Record<string,string> = {
  "SpO₂":"Заситеност на крвта со кислород",
  "FEV1":"Воздух издишан во првата секунда при форсирано издишување",
  "HbA1c":"Гликиран хемоглобин (HbA1c)",
  "Последна потврдена терапија":"Терапија потврдена на датумот на прегледот"
}

export default function Continuity({docs}:{docs:MedicalDocument[]}) {
  const [patientView, setPatientView] = useState(false)
  const {history, measurements} = approvedHistory(docs)
  if (!history.length) return null
  return <>
    {!!measurements.length && <details className="cw-doc">
      <summary>Мерења низ времето · {measurements.length}</summary>
      <p>Историски вредности без автоматско толкување.</p>
      <div className="cw-table"><table>
        <thead><tr><th>Параметар</th><th>Вредност</th><th>Датум</th><th>Извор</th></tr></thead>
        <tbody>{measurements.map(({d,o},index) => <tr key={index}>
          <td>{o.label}</td><td>{o.value} {o.unit}</td><td>{d.date}</td><td>{d.source} · {d.id}</td>
        </tr>)}</tbody>
      </table></div>
    </details>}
    <details className="cw-doc">
      <summary>Резиме за следниот лекар и за пациентот</summary>
      <p>Потребен е лекарски преглед пред употреба. Ова резиме не е испратено.</p>
      <div className="cw-row">
        <button className="dm-btn" aria-pressed={!patientView} onClick={() => setPatientView(false)}>За лекарот</button>
        <button className="dm-btn" aria-pressed={patientView} onClick={() => setPatientView(true)}>За пациентот</button>
      </div>
      {history.map(d => <article key={d.id}>
        <h3>{d.date} · {d.specialty}</h3>
        <small>{d.source} · {d.id} · {d.doctor} · {d.organization}</small>
        <p>{patientView ? "Причина за вашата посета" : "Причина"} · {d.summary}</p>
        <ul>
          {d.observations.map(o => <li key={o.label}>{patientView ? plain[o.label] ?? o.label : o.label} · {o.value} {o.unit}</li>)}
          {d.followUps.map(f => <li key={f.text}>{patientView ? "Лекарот навел" : f.kind} · {f.text}</li>)}
        </ul>
      </article>)}
    </details>
  </>
}
