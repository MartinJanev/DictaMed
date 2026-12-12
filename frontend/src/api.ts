// SHARED: mirrors backend/app/schema.py — keep both in sync.

export type Status = "SUPPORTED" | "CONTRADICTED" | "UNSUPPORTED" | "MISSING" | "REVIEW_REQUIRED";

export interface Report {
  symptoms: string[];
  duration_days: number | null;
  fever: boolean | null;
  spo2: number | null;
  allergies: string[];
  diagnosis: string | null;
  therapy: string | null;
}

export interface Fact {
  field: string;
  value: string | number | boolean | null;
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
