import type { Report } from "../api";

const labels = { live: "Во живо", cached: "Кеширан резултат", rules: "Локални правила" };
export type ReportOrigin = keyof typeof labels;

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
  const source: ReportOrigin | undefined =
    origin === "live" || origin === "cached" || origin === "rules" ? origin : undefined;
  const report: Report = await response.json();
  return { report, source };
}

export default function ReportSource({ source }: { source?: ReportOrigin }) {
  return <span data-source={source} role="status">
    {source ? labels[source] : "Изворот не е пренесен"}
  </span>;
}
