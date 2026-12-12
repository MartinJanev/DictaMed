// SHARED: mirrors backend/app/schema.py — keep both in sync.

export type Status = "SUPPORTED" | "CONTRADICTED" | "UNSUPPORTED" | "MISSING" | "REVIEW_REQUIRED";

// null = not mentioned; false / [] = explicitly none.
export interface Medication {
  name: string;
  dose: number | null;
  unit: string | null;
  frequency: string | null;
}

export interface Report {
  symptoms: string[] | null;
  duration_days: number | null;
  fever: boolean | null;
  temperature_c: number | null;
  spo2: number | null;
  pulse_bpm: number | null;
  bp_systolic: number | null;
  bp_diastolic: number | null;
  allergies: string[] | null;
  medications: Medication[] | null;
  recommendations: string[] | null;
  follow_up_days: number | null;
  diagnosis: string | null;
  therapy: string | null;
}

export type Source = "live" | "cached" | "injected";

export interface Fact {
  field: string;
  value: string | number | boolean | string[] | null;
  unit: string | null;
  status: Status;
  evidence: string | null;
  span: [number, number] | null;
  reason: string | null;
}

export type TranscriptSource = "live" | "cached";

export interface Transcript {
  transcript: string;
  source: TranscriptSource;
}

export interface Sample {
  id: string;
  specialty: string;
  reference_transcript: string;
  gold_report: Report;
  critical_facts: string[];
}

export async function post<T>(path: string, body: unknown): Promise<T> {
  const r = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(`${path}: ${r.status} ${await r.text()}`);
  return r.json();
}
