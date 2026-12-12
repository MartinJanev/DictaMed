import type { Fact, Report } from "../api"
import type { ReportOrigin } from "../panels/ReportSource"
import type { Role } from "../doctors"

export const blank: Report = {
  symptoms:null, fever:null, duration_days:null, temperature_c:null, spo2:null, pulse_bpm:null,
  bp_systolic:null, bp_diastolic:null, allergies:null, medications:null, recommendations:null,
  follow_up_days:null, diagnosis:null, therapy:null
}

export interface Draft {
  report: Report
  injected_error?: boolean
  source: ReportOrigin
  fallback?: string
  unresolved?: string[]
}
interface Check { transcript: string; report: Report; role: Role }
interface ExportPayload extends Check {
  facts: Fact[]
  acknowledged: string[]
  patient: string
  doctor: string
  source: "cached" | "live"
  report_source: ReportOrigin | null
  transcript_original: string | null
}

async function send(path:string, payload:unknown, signal:AbortSignal) {
  const response = await fetch(path, {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload), signal
  })
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error("Барањето е одбиено (" + response.status + "). " +
      (typeof body?.detail === "string" ? body.detail : "Проверете ги внесените податоци."))
  }
  return response
}

// Keep fallback metadata local to the encounter, including unresolved sentences.
export async function generate(transcript:string, signal:AbortSignal):Promise<Draft> {
  const res = await send("/report?include_meta=true",{transcript},signal)
  const draft:Draft = await res.json()
  if (draft.injected_error || !draft.report || !["live","rules","cached"].includes(draft.source))
    throw Error("Нецелосен или симулиран нацрт.")
  return draft
}
export async function verify(payload:Check, signal:AbortSignal):Promise<Fact[]> {
  const result = await (await send("/verify",payload,signal)).json()
  if (result.source === "injected" || !Array.isArray(result.facts)) throw Error("Нецелосна или симулирана проверка.")
  return result.facts
}
export async function exportFile(payload:ExportPayload, signal:AbortSignal) {
  const res = await send("/export",payload,signal)
  const id = res.headers.get("X-Report-Id")
  const hash = res.headers.get("X-SHA256")
  const file = await res.blob()
  if (!id || !hash || !file.size) throw Error("Недостасува потврда за извозот.")
  return {id,hash,file}
}
