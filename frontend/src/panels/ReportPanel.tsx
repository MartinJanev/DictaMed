// OWNER: Member 2 (MakyBoss)
import type { Report } from "../api";

interface Props {
  report: Report | null;
  onChange: (r: Report) => void;
}

export default function ReportPanel({ report }: Props) {
  // TODO(Member 2): one editable input per field; call onChange with the edited report.
  return (
    <section>
      <h2>Извештај</h2>
      <pre>{report ? JSON.stringify(report, null, 2) : "—"}</pre>
    </section>
  );
}
