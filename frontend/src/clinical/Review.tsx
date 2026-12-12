import type { Fact } from "../api"
import { maskText } from "../pii"

const labels = {
  SUPPORTED:"Потврдено во текстот", CONTRADICTED:"Противречност", UNSUPPORTED:"Без доказ",
  MISSING:"Недостасува податок", REVIEW_REQUIRED:"Потребна проверка"
}

interface Props {
  facts: Fact[]
  checked: string[]
  toggle: (fields:string[]) => void
  download: () => void
}
export default function Review({facts, checked, toggle, download}:Props) {
  return <section className="cw-card">
    <h2>Лекарска проверка</h2>
    <p>Споредба со изворниот текст. Медицинската точност ја оценува лекарот.</p>
    {!facts.length && <p>Нема факти за проверка.</p>}
    {facts.map((f,i) => <article key={i} className="cw-fact" data-ok={f.status==="SUPPORTED"}>
      <strong>{f.field} · {Array.isArray(f.value) ? f.value.join(", ") || "изречно нема" :
        typeof f.value === "boolean" ? f.value ? "да" : "не" : f.value ?? "—"} {f.unit}</strong>
      <small>{labels[f.status]} · <span>{f.status}</span></small>
      {(f.status==="MISSING" || f.status==="CONTRADICTED") && <b>Поправете го извештајот или изворот пред извоз.</b>}
      <div>{f.evidence ? "„" + maskText(f.evidence) + "“" : "Нема изворен доказ."}</div>
      {f.reason && <p>{f.reason}</p>}
      {["UNSUPPORTED","REVIEW_REQUIRED"].includes(f.status) && <label>
        <input type="checkbox" checked={checked.includes(f.field)}
          onChange={e => toggle(e.target.checked ? [...checked,f.field] : checked.filter(k => k!==f.field))}/>
        Потврдувам по проверка на полето
      </label>}
    </article>)}
    <p>Извозот подлежи на серверска проверка. Демо профилот нема автентициран потпис.</p>
    <button className="dm-btn dm-btn-primary" disabled={!facts.length} onClick={download}>Потврди и извези DOCX</button>
  </section>
}
