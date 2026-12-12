import { useState } from "react"
import DoctorProfile from "../panels/DoctorProfile"
import { doctors, approvalLine, type Assignment } from "../doctors"
import patients from "./patients.json"
import documents from "./documents.json"
import { provider, search, start } from "./workspace"
import type { Encounter, PatientReference, PatientProvider } from "./types"
import EncounterPanel from "./EncounterPanel"
import HistoryTimeline from "./HistoryTimeline"

const demo = provider(patients, documents)
export default function ClinicalWorkspace({ data = demo }: {data?: PatientProvider}) {
  const [site, setSite] = useState<Assignment|null>(null)
  const doctor = doctors.find(d => d.id === site?.doctorId)
  const [patient, setPatient] = useState<PatientReference|null>(null)
  const [visit, setVisit] = useState<Encounter|null>(null)
  const [confirmed, confirmPatient] = useState(false)
  const [query, setQuery] = useState("")
  const [audit, setAudit] = useState(false)
  const matches = search(data.list(), query)
  function leave() {
    if (visit && !window.confirm("Да се затвори прегледот? Незачуваниот нацрт и документите од сесијата ќе се изгубат.")) return false
    setVisit(null)
    confirmPatient(false)
    return true
  }
  return <div className="cw">
    <header className="cw-head"><strong>ДиктаМед Guard</strong> Клинички простор · Само синтетички податоци</header>
    <nav>
      <a href="#patients">Пациенти</a>
      {patient && <><a href="#overview">Преглед</a><a href="#documents">Документи</a><a href="#follow">Контроли</a>
        <a href={visit ? "#visit" : "#new"}>{visit ? audit ? "Независна проверка" : "Диктирање" : "Нов преглед"}</a></>}
      <a href="#privacy">Приватност</a>
    </nav>
    <details id="privacy" className="cw-card">
      <summary>Приватност · Само за синтетички податоци</summary>
      <p>Аудиото се испраќа преку серверот кон Whisper на ВЕЗИЛКА. Сликите и PDF документите се обработуваат преку OCR на ВЕЗИЛКА.</p>
      <p>Серверот го псевдонимизира текстот пред Qwen. Маскирањето може да пропушти лични податоци.
        Политиката за задржување податоци кај надворешните сервиси треба да се потврди.</p>
      <p>Лекарскиот профил е демонстративен. Нема продукциска автентикација или трајна медицинска архива.
        Преземениот DOCX останува на уредот.</p>
    </details>
    <DoctorProfile value={site} onChange={value => { if (leave()) setSite(value) }} />
    <div className="cw-layout">
      <aside className="cw-card" id="patients">
        <h2>Пациенти · {data.list().length}</h2>
        <input type="search" aria-label="Пребарај пациенти" placeholder="Име или демо број" value={query} onChange={e => setQuery(e.target.value)} />
        {!matches.length && <p>Нема совпаѓања.</p>}
        {matches.map(p => <button className="cw-person" key={p.patient_id} aria-pressed={patient?.patient_id === p.patient_id}
          onClick={() => { if (patient?.patient_id !== p.patient_id && leave()) setPatient(p) }}>
          <strong>{p.name}</strong><small>{p.patient_id} · {p.age} год.</small>
        </button>)}
        <p>Активни прегледи · {visit ? 1 : 0}</p>
        <p>Синтетички пациенти и документи. Промените се само во оваа сесија.</p>
      </aside>
      <main>
        {!patient ? <section className="cw-card">Изберете лекар и пациент за нов преглед.</section> : <>
          <section className="cw-card" id="overview" key={patient.patient_id + site?.doctorId}>
            <h1>{patient.name} · {patient.age} год.</h1>
            <strong>{patient.patient_id} · Синтетички профил</strong>
            <HistoryTimeline docs={data.documents(patient.patient_id)} specialty={doctor?.specialty}/>
          </section>
          {visit && doctor && site ? <>
            <button className="dm-btn" onClick={leave}>Затвори преглед</button>
            <EncounterPanel key={visit.encounter_id} initial={visit} patient={patient} doctor={doctor} site={site} audit={audit}/>
          </> : <section className="cw-card" id="new">
            <h2>Нов медицински преглед</h2>
            {!doctor && <p>Прво изберете лекар.</p>}
            <div className="cw-row">
              <label><input type="radio" name="mode" checked={!audit} onChange={() => setAudit(false)}/> Диктирање и генерирање</label>
              <label><input type="radio" name="mode" checked={audit} onChange={() => setAudit(true)}/> Независна проверка на извештај</label>
            </div>
            <label><input type="checkbox" checked={confirmed} onChange={e => confirmPatient(e.target.checked)}/> Потврдувам дека пациентот е {patient.name} ({patient.patient_id})</label>
            <button className="dm-btn dm-btn-primary" disabled={!confirmed || !site || !approvalLine(site)}
              onClick={() => site && doctor && confirmed && setVisit(start(patient,doctor,site))}>Започни преглед</button>
          </section>}
        </>}
      </main>
    </div>
  </div>
}
