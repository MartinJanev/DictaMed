import { useState } from "react";
import { mentions, type Mention } from "../terminology";
import "./Terminology.css";

function Suggestion({ mention }: { mention: Mention }) {
  const { original, before, after, term } = mention;
  const [status, setStatus] = useState<"pending" | "editing" | "accepted" | "rejected">("pending");
  const [name, setName] = useState(term.scientific);
  const edited = name.trim() !== term.scientific;
  const accepted = status === "accepted";
  const rejected = status === "rejected";
  return <article className="dm-term">
    <div className="dm-term-caption" aria-live="polite">
      {accepted ? "Прифатен запис" : rejected ? "Одбиен предлог" : "Потребна потврда"}
    </div>
    <p>{before}<mark>{original}</mark>{after}</p>
    {!rejected && <>
      <div><i lang="la">{term.scientific}</i>{" · "}
        <a href={"https://www.ncbi.nlm.nih.gov/datasets/taxonomy/" + term.taxId + "/names/"}
          target="_blank" rel="noreferrer">NCBI Taxonomy {term.taxId}</a>
      </div>
      {status === "editing" && <label>Уреди го записот
        <input maxLength={100} value={name} onChange={e => setName(e.target.value)} />
      </label>}
      {accepted && <p className="dm-term-preview">
        <strong>{edited ? "Рачно уредено" : "Преглед"}</strong><br />
        {before}<i>{name.trim()}</i>{after}
      </p>}
    </>}
    <div className="dm-add">
      {!accepted && !rejected && <button type="button" disabled={!name.trim()}
        onClick={() => setStatus("accepted")}>Прифати</button>}
      {!rejected && status !== "editing" &&
        <button type="button" onClick={() => setStatus("editing")}>Уреди</button>}
      {rejected
        ? <button type="button" onClick={() => { setName(term.scientific); setStatus("pending"); }}>Врати предлог</button>
        : <button type="button" onClick={() => setStatus("rejected")}>Одбиј</button>}
    </div>
  </article>;
}

export default function Terminology({ transcript }: { transcript: string }) {
  const items = mentions(transcript);
  if (!items.length) return null;
  return <fieldset>
    <legend>Медицинска терминологија</legend>
    <p>Проверете го правописот во контекст. Изборот важи само за овој преглед и не ги менува транскриптот, дијагнозата или DOCX.</p>
    {items.map(item => <Suggestion key={item.start} mention={item} />)}
  </fieldset>;
}
