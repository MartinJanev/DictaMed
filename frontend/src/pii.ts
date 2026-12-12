// Display-only hiding of patient identifiers in the transcript and evidence quotes.
// The server keeps the original text (evidence spans index it); masking for the model happens server-side.
// ponytail: patterns for synthetic demos (ID numbers, phones, a name after „пациент…“/„име“), not a full PII detector.
const PATTERNS = [
  /(?<!\d)(?:\d[ -]?){10,14}\d(?!\d)/g, // ЕМБГ, also as Whisper splits it („0901958 453113“)
  /(?<!\d)0[2-7]\d(?:[ /-]?\d){5,6}(?!\d)/g, // phone
];
const NAME = /(?:[Пп]ациент(?:от|ка(?:та)?)?|[Ии]ме(?: и презиме)?)\s*:?\s+((?:[А-ШЃЌЅЈЉЊЏ][а-шѓќѕјљњџ]+)(?:\s+[А-ШЃЌЅЈЉЊЏ][а-шѓќѕјљњџ]+){0,2})/g;

export function piiSpans(text: string): [number, number][] {
  const spans: [number, number][] = [];
  for (const re of PATTERNS) for (const m of text.matchAll(re)) spans.push([m.index!, m.index! + m[0].length]);
  for (const m of text.matchAll(NAME)) {
    const start = m.index! + m[0].length - m[1].length;
    spans.push([start, start + m[1].length]);
  }
  spans.sort((a, b) => a[0] - b[0]);
  const merged: [number, number][] = [];
  for (const s of spans) {
    const last = merged[merged.length - 1];
    if (last && s[0] <= last[1]) last[1] = Math.max(last[1], s[1]);
    else merged.push([s[0], s[1]]);
  }
  return merged;
}

/** The patient's name as dictated („Пациентот Марко Петровски…“), or null. */
export function patientName(text: string): string | null {
  for (const m of text.matchAll(NAME)) return m[1];
  return null;
}

export const HIDDEN = "[скриено]";

export function maskText(text: string): string {
  let out = "", at = 0;
  for (const [a, b] of piiSpans(text)) { out += text.slice(at, a) + HIDDEN; at = b; }
  return out + text.slice(at);
}
