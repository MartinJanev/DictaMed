import type { Encounter, PatientReference, PatientProvider, MedicalDocument } from "./types"
import type { Assignment, Doctor } from "../doctors"

export function provider(patients: PatientReference[], documents: MedicalDocument[]): PatientProvider {
  return {
    list: () => patients,
    documents: id => documents.filter(d => d.patient_id === id && d.encounter_id &&
      !documents.some(other => other.encounter_id === d.encounter_id && other.patient_id !== id))
      .sort((a,b) => b.date.localeCompare(a.date))
  }
}
export function search(list: PatientReference[], query: string) {
  return list.filter(p => (p.name + " " + p.patient_id).toLowerCase().includes(query.trim().toLowerCase()))
}
export function approvedHistory(docs: MedicalDocument[]) {
  const history = docs.filter(d => d.status === "APPROVED")
  const measurements = history.flatMap(d => d.observations.filter(o => o.unit).map(o => ({d,o})))
    .sort((a,b) => a.o.label.localeCompare(b.o.label) || b.d.date.localeCompare(a.d.date))
  return {history, measurements}
}
export function start(patient: PatientReference, doctor: Doctor, site: Assignment): Encounter {
  if (doctor.id !== site.doctorId) throw Error("Проверете го лекарот.")
  return {
    encounter_id: crypto.randomUUID(), patient_id: patient.patient_id, doctor_id: doctor.id,
    specialty: doctor.specialty, organization: site.institution, created_at: new Date().toISOString(),
    report_reference: null, status: "NEW"
  }
}

// Each encounter owns its requests. Also reject responses from mocks/transports that ignore abort.
export function requestScope() {
  let current: AbortController | undefined
  return {
    cancel() { current?.abort() },
    async run<T>(send: (signal: AbortSignal) => Promise<T>, receive: (data:T) => void, fail: (error:unknown) => void) {
      current?.abort()
      current = new AbortController()
      const {signal} = current
      try {
        const data = await send(signal)
        if (!signal.aborted) receive(data)
      } catch (error) {
        if (!signal.aborted) fail(error)
      }
    }
  }
}
