import type { Report } from "../api";

const labels = { live: "Во живо", cached: "Кеширан резултат", rules: "Локални правила" };
export type ReportOrigin = keyof typeof labels;
const reasons: Record<string, string> = {
  no_key: "нема клуч на серверот",
  timeout: "моделот не одговори навреме",
  gateway_error: "грешка на gateway-от",
  invalid_draft: "неважечки одговор од моделот",
};
// ponytail: last response's reason, kept here so the shared App.tsx state stays unchanged.
// Pass it as a prop instead if App.tsx ever carries it.
let lastFallback: string | null = null;

export async function loadReport(transcript: string, signal?: AbortSignal) {
  const response = await fetch("/report", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ transcript }),
    signal,
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => null);
    throw new Error(typeof detail?.detail === "string" ? detail.detail : "Извештајот не е достапен.");
  }
  const origin = response.headers.get("X-Report-Source");
  lastFallback = response.headers.get("X-Report-Fallback");
  const source: ReportOrigin | undefined =
    origin === "live" || origin === "cached" || origin === "rules" ? origin : undefined;
  const report: Report = await response.json();
  return { report, source };
}

export default function ReportSource({ source }: { source?: ReportOrigin }) {
  const reason = source && source !== "live" && lastFallback ? reasons[lastFallback] : undefined;
  return <span data-source={source} role="status">
    {source ? labels[source] : "Изворот не е пренесен"}
    {reason && <><br /><small>{reason}</small></>}
  </span>;
}
