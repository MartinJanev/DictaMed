// OWNER: Member 3 (Martanac)
import type { Fact, Report, Status } from "../api";

const COLOR: Record<Status, string> = {
  SUPPORTED: "green",
  CONTRADICTED: "red",
  UNSUPPORTED: "orange",
  MISSING: "gray",
  REVIEW_REQUIRED: "goldenrod",
};

interface Props {
  transcript: string;
  report: Report | null;
  facts: Fact[];
  injectError: boolean;
  onInjectError: (v: boolean) => void;
}

export default function EvidencePanel({ facts, injectError, onInjectError }: Props) {
  // TODO(Member 3): "Одобри и извези DOCX" -> POST /export, show sha256 in the footer.
  return (
    <section>
      <h2>Докази</h2>
      <label>
        <input type="checkbox" checked={injectError} onChange={(e) => onInjectError(e.target.checked)} />
        Внеси грешка (симулирана)
      </label>
      <ul>
        {facts.map((f) => (
          <li key={f.field} style={{ borderLeft: `4px solid ${COLOR[f.status]}`, paddingLeft: 8 }}>
            <b>{f.field}</b>: {String(f.value)} — {f.status}
            {f.evidence && <div><small>„{f.evidence}“</small></div>}
          </li>
        ))}
      </ul>
      <button disabled>Одобри и извези DOCX</button>
    </section>
  );
}
