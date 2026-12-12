// What the doctor still has to do, per report field: the same facts as the check, pointed at the field to edit.
import type { Fact } from "./api";

export type Need = "fill" | "fix" | "check";
export const NEED: Record<Need, string> = { fill: "Пополнете", fix: "Поправете", check: "Проверете" };

// "symptoms[0]" -> the symptoms field; a drug keeps its row and part ("medications[0].frequency").
export const target = (field: string) => (field.startsWith("medications[") ? field : field.replace(/\[\d+\]$/, ""));

export function needOf(f: Fact): Need | null {
  if (f.status === "MISSING" && f.reason?.startsWith("задолжително")) return "fill"; // the report minimum
  if (f.status === "CONTRADICTED" || f.status === "MISSING") return "fix";
  if (f.status === "REVIEW_REQUIRED" || f.status === "UNSUPPORTED") return "check";
  return null;
}

// One need per field; filling in or fixing outranks a doubt.
export function needs(facts: Fact[]): Map<string, Need> {
  const out = new Map<string, Need>();
  for (const f of facts) {
    const n = needOf(f), key = target(f.field), had = out.get(key);
    if (n && (!had || had === "check")) out.set(key, n);
  }
  return out;
}
