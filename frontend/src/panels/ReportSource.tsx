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
let lastUnresolved: string[] = []; // rules mode: masked sentences the draft does not represent

export async function loadReport(transcript: string, signal?: AbortSignal) {
  const response = await fetch("/report?include_meta=true", {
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
  const body = await response.json();
  lastUnresolved = Array.isArray(body.unresolved) ? body.unresolved : [];
  const report: Report = body.report;
  return { report, source };
}

export default function ReportSource({ source }: { source?: ReportOrigin }) {
  // Live is the normal case: no badge. Cached and rules stay visible: the doctor must know the draft is limited.
  if (!source || source === "live") return null;
  const reason = source && source !== "live" && lastFallback ? reasons[lastFallback] : undefined;
  return <span data-source={source} role="status">
    {source ? labels[source] : "Изворот не е пренесен"}
    {reason && <><br /><small>{reason}</small></>}
    {source === "rules" && (
      <span style={{ display: "block", marginTop: 6, color: "#8a5a00" }}>
        <small>
          <b>Ограничен режим.</b> Локалните правила не се еквивалент на моделот и можат да испуштат факти.
          {lastUnresolved.length > 0 && <> Реченици што не се во нацртот ({lastUnresolved.length}):</>}
        </small>
        {lastUnresolved.length > 0 && (
          <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
            {lastUnresolved.map((s, i) => <li key={i}><small>„{s}“</small></li>)}
          </ul>
        )}
      </span>
    )}
  </span>;
}
