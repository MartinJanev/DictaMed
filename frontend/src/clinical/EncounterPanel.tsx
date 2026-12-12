import { useLayoutEffect, useState } from "react"
import { approvalLine, type Assignment, type Doctor } from "../doctors"
import type { Fact, Report, Transcript } from "../api"
import { patientName } from "../pii"
import DocumentPanel from "../panels/DocumentPanel"
import Dictation from "./Dictation"
import ReportPanel from "../panels/ReportPanel"
import type { Encounter, PatientReference } from "./types"
import { requestScope } from "./workspace"
import { blank, generate, verify, exportFile, type Draft } from "./services"
import Review from "./Review"

interface Props {initial: Encounter; patient: PatientReference; doctor: Doctor; site: Assignment; audit: boolean}
const labels = {NEW:"Нов",DRAFT:"Нацрт",UNDER_REVIEW:"На проверка",APPROVED:"Одобрен",EXPORTED:"Извезен"}
const fallback:Record<string,string> = {
  no_key:"недостасува серверски клуч", timeout:"истече времето за одговор",
  gateway_error:"сервисот е недостапен", invalid_draft:"неважечки одговор"
}
export default function EncounterPanel({initial, patient, doctor, site, audit}: Props) {
  const [visit, setVisit] = useState(initial)
  const [requests] = useState(requestScope)
  const [original,setOriginal] = useState<Transcript|null>(null)
  const [text,setText] = useState("")
  const [report,setReport] = useState<Report|null>(audit ? blank : null)
  const [meta,setMeta] = useState<Draft|null>(null)
  const [revision, setRevision] = useState(0)
  const [facts,setFacts] = useState<Fact[]|null>(null)
  const [checked,setChecked] = useState<string[]>([])
  const [stale,setStale] = useState(false)
  const [busy,setBusy] = useState("")
  const [error,setError] = useState("")
  const [receipt,setReceipt] = useState("")
  const edited = original && text !== original.transcript
  const named = patientName(text)
  const mismatch = named && named.toLowerCase() !== patient.name.toLowerCase()
  const usable = !!text.trim() && !mismatch
  useLayoutEffect(() => {
    function warn(e: BeforeUnloadEvent) { e.preventDefault(); e.returnValue = true }
    window.addEventListener("beforeunload", warn)
    return () => { requests.cancel(); window.removeEventListener("beforeunload", warn) }
  }, [requests])

  function invalidate() {
    requests.cancel()
    setBusy("")
    setFacts(null)
    setChecked([])
    setReceipt("")
    setError("")
    setVisit(v => ({...v, status:"DRAFT",report_reference: v.status==="EXPORTED" ? null : v.report_reference}))
  }
  function editText(next:string) {
    invalidate()
    setText(next)
    if (report && (!audit || facts)) setStale(true)
  }
  function run<T>(message:string, send:(s:AbortSignal)=>Promise<T>, receive:(data:T)=>void) {
    setBusy(message)
    setError("")
    void requests.run(send, value => {
      setBusy("")
      receive(value)
    }, err => {
      setBusy("")
      setError(err instanceof Error && !(err instanceof TypeError) ? err.message : "Нема врска со серверот. Обидете се повторно.")
    })
  }
  function draft() {
    if (!usable || audit || (report && !window.confirm("Да се замени тековниот нацрт?"))) return
    invalidate()
    run("Се подготвува нацрт…", s => generate(text,s), data => {
      setMeta(data)
      setRevision(n => n+1)
      setReport(data.report)
      setStale(false)
      setVisit({...visit,status:"DRAFT",report_reference:{id:crypto.randomUUID(),source:data.source}})
    })
  }
  function check() {
    if (!report || !usable || (!audit && stale)) return
    invalidate()
    run("Се проверуваат фактите…", s => verify({transcript:text,report,role:doctor.role},s), data => {
      setFacts(data)
      setStale(false)
      setVisit(v => ({...v,status:"UNDER_REVIEW",
        report_reference:v.report_reference ?? {id:crypto.randomUUID(),source:meta?.source ?? "manual"}}))
    })
  }
  function download() {
    if (!facts || !report || !usable || stale || !approvalLine(site)) return
    run("Серверска проверка пред извоз…", s => exportFile({
      report, facts, transcript:text, patient:patient.name + " · " + patient.patient_id + " (синтетички податоци)", role:doctor.role,
      doctor:approvalLine(site), acknowledged:checked, source:original?.source ?? "live",
      report_source:meta?.source ?? null, transcript_original:edited ? original.transcript : null
    },s), ({id,hash,file}) => {
      const a = document.createElement("a")
      a.href = URL.createObjectURL(file)
      a.download = id + ".docx"
      a.click()
      window.setTimeout(() => URL.revokeObjectURL(a.href),1000)
      setReceipt(id + " · SHA-256 " + hash)
      setVisit({...visit,status:"EXPORTED",report_reference:{id,source:meta?.source ?? "manual"}})
    })
  }
  return <>
    <section className="cw-card" id="visit">
      <h2>{patient.name} · {visit.specialty} · {labels[visit.status]}</h2>
      <small>{visit.encounter_id} · {visit.organization} · {new Date(visit.created_at).toLocaleString("mk-MK")}</small>
      <h2>{audit ? "Независна проверка на извештај" : "Диктирање или рачен внес"}</h2>
      <p>Користете само синтетички материјал за {patient.patient_id} од истиот преглед.</p>
      {!audit && !original && !text && <Dictation accept={recording => {
        setOriginal(recording)
        editText(recording.transcript)
      }}/>}
      {original && <details><summary>Оригинал · {original.source==="cached" ? "Кеширан резултат" : "Whisper"}</summary>
        <p>{original.transcript}</p></details>}
      <label>Изворен текст · {edited ? "Коригиран од лекар" : !original ? "Рачен внес" :
        original.source === "cached" ? "Кеширан резултат" : "ASR транскрипт"}
        <textarea aria-label="Изворен текст" rows={5} value={text} disabled={!!busy}
          placeholder="Внесете или залепете го текстот од овој преглед." onChange={e => editText(e.target.value)}/>
      </label>
      {mismatch && <p className="dm-alert" role="alert">Името во текстот не се совпаѓа со пациентот. Проверете го изворот.</p>}
      {!audit && <button className="dm-btn dm-btn-primary" disabled={!usable || !!busy} onClick={draft}>
        {report ? "Генерирај повторно" : "Генерирај извештај"}</button>}
      {stale && <p className="dm-alert" role="alert">Застарен нацрт. {audit ? "Проверете го повторно." : "Генерирајте и проверете повторно."}</p>}
    </section>
    <fieldset disabled={!!busy} className="cw-form">
      {report && <>
        {audit && <p>Рачен извештај · Внесете го постојниот извештај во полињата. Изворниот текст е задолжителен.</p>}
        {meta?.fallback && <p>Причина за резервниот режим · {fallback[meta.fallback] ?? meta.fallback}</p>}
        {meta?.unresolved?.map((line,i) => <p key={i}>Непренесен текст · {line}</p>)}
        <div className={audit ? "cw-manual" : undefined}>
          <ReportPanel key={revision}
            patient={patient.name} report={report} transcript={text} source={meta?.source}
            onChange={next => { invalidate(); setReport(next) }}/>
        </div>
        <button className="dm-btn dm-btn-primary" disabled={!usable || (!audit && stale) || !Object.values(report).some(x=>x!==null)}
          onClick={check}>Провери извештај</button>
      </>}
      {facts && !receipt && <Review facts={facts} checked={checked} toggle={setChecked} download={download}/>}
    </fieldset>
    {busy && <p role="status" className="dm-busy">{busy}</p>}
    {error && <p role="alert" className="dm-alert">{error}</p>}
    {receipt && <p role="status" className="cw-card">Извезен демо извештај · {receipt}</p>}
    <section className="cw-card">
      <p>Само синтетички документи. Проверете рачно дали документот е за {patient.name}, особено ако нема јасно совпаѓање.</p>
      <DocumentPanel patient={patient.name} report={stale ? null : report}/>
    </section>
  </>
}
