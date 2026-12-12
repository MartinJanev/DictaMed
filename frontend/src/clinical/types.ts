export interface PatientReference {
  patient_id: string
  name: string
  age: number
}
export interface ReportReference {
  id: string
  source: "live" | "rules" | "cached" | "manual" | "fixture"
}
export interface Encounter {
  encounter_id: string
  patient_id: string
  doctor_id: string
  specialty: string
  organization: string
  created_at: string
  report_reference: ReportReference | null
  status: "NEW" | "DRAFT" | "UNDER_REVIEW" | "APPROVED" | "EXPORTED"
}
export interface HistoricalObservation {
  label: string
  value: string
  unit?: string
}
export interface FollowUpReference {
  kind: string
  text: string
}
export interface MedicalDocument {
  patient_id: string
  encounter_id: string
  id: string
  date: string
  specialty: string
  doctor: string
  organization: string
  type: string
  status: string
  source: string
  summary: string
  observations: HistoricalObservation[]
  followUps: FollowUpReference[]
}
export interface PatientProvider {
  list(): PatientReference[]
  documents(patientId: string): MedicalDocument[]
}
