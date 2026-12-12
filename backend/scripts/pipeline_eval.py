"""The real pipeline on DM_004–015: Qwen's draft vs gold, and how many of Qwen's REAL errors /verify flags.

Live (needs VEZILKA_API_KEY, ~2 calls per transcript): the same path as /report (mask -> GLiNER -> normalize -> Qwen),
without the per-IP limit. Every draft is saved to eval/reports/<source>/<id>.json; --offline only re-reads them.
  error:        a draft field that differs from gold (wrong, missed, or invented)
  caught:       an error whose field /verify does not mark SUPPORTED (or marks MISSING)
  false alarm:  a draft field equal to gold that /verify still flags
Run: python -m scripts.pipeline_eval [--offline]
"""
import json
import re
import sys

from rapidfuzz import fuzz

from scripts.holdout_eval import HELD_OUT, ROOT, to_app
from app.routers.verify import check, same_word
from app.schema import Status

OUT = ROOT / "eval" / "reports"
FIELDS = ("symptoms", "duration_days", "fever", "temperature_c", "spo2", "pulse_bpm", "bp_systolic", "bp_diastolic",
          "allergies", "medications", "recommendations", "follow_up_days", "diagnosis")
# ponytail: `therapy` is free text in both gold and draft, not compared; its drugs are compared via `medications`.


def live_draft(text: str) -> dict:
    """report.draft_for's live branch, step by step (Member 2's code, unchanged), including its fallback:
    if Qwen's answer fails validation twice, the app serves the cache or the local rules -> what the doctor sees."""
    from openai import OpenAIError
    from app.reporting.extraction import normalize
    from app.reporting.privacy import MaskedText
    from app.routers.report import _chat, _fallback, _generate
    masked = MaskedText(text).apply_regex()
    payload = json.loads(_chat("ner", [{"role": "user", "content": masked.checked_text()}]))
    masked.apply_entities(payload["entities"])
    masked.text = normalize(masked.checked_text())
    clean = masked.checked_text()
    try:
        out = {"source": "live", "report": _generate(clean).model_dump()}
    except (OpenAIError, ValueError, TypeError, RecursionError, TimeoutError) as e:
        r = _fallback(text, clean)
        out = {"source": r.source, "why": f"{type(e).__name__}: {e}", "report": r.report.model_dump()}
    return {**out, "qwen": qwen_only(clean)}


def qwen_only(clean: str) -> dict | None:
    """Qwen's draft checked only against the schema, not against rules(): what /verify would get if
    validate_draft stopped requiring Qwen to agree with the local rules."""
    from app.reporting.extraction import SYSTEM_PROMPT
    from app.reporting.contract import Draft
    from app.routers.report import _chat
    raw = _chat("report", [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": clean}])
    raw = re.sub(r"^\s*\x60{3}(?:json)?|\x60{3}\s*$", "", raw.strip(), flags=re.I)
    try:
        return Draft.model_validate(json.loads(raw)).model_dump()
    except ValueError:
        return None


def same_text(a, b) -> bool:
    return fuzz.token_set_ratio(str(a).lower(), str(b).lower()) >= 80


def same(field, d, g) -> bool:
    if d is None or g is None:
        return d is None and g is None
    if field == "medications":
        def key(ms):
            return sorted((m["name"].lower(), m["dose"]) for m in ms)
        return len(d) == len(g) and all(same_word(a[0], b[0]) or same_word(b[0], a[0])
                                        for a, b in zip(key(d), key(g))) and \
            [x[1] for x in key(d)] == [x[1] for x in key(g)]
    if isinstance(g, list):
        return len(d) == len(g) and all(any(same_text(x, y) for y in d) for x in g)
    if isinstance(g, str):
        return same_text(d, g)
    return float(d) == float(g) if not isinstance(g, bool) else d == g


def kind(d, g) -> str:
    return "измислено" if g is None else "пропуштено" if d is None else "погрешно"


def main(offline: bool):
    for source, which in (("reference", "report"), ("whisper", "report"), ("reference", "qwen"), ("whisper", "qwen")):
        errs, caught, ok_fields, alarms, rows, sources = 0, 0, 0, 0, [], {}
        for fx_id in HELD_OUT:
            fx = json.loads((ROOT / "eval" / "fixtures" / f"{fx_id}.json").read_text("utf-8"))
            t = fx["reference_transcript"] if source == "reference" else \
                (ROOT / "eval" / "asr" / "tts-clean_whisper" / f"{fx_id}.txt").read_text("utf-8")
            path = OUT / source / f"{fx_id}.json"
            if not offline and (not path.exists() or "qwen" not in path.read_text("utf-8")):
                path.parent.mkdir(parents=True, exist_ok=True)
                try:
                    path.write_text(json.dumps(live_draft(t), ensure_ascii=False, indent=1), "utf-8")
                except Exception as e:  # noqa: BLE001 - one failed call is a row in the report, not a crash
                    print(f"{fx_id}: live call failed: {type(e).__name__}")
                    continue
            if not path.exists():
                continue
            saved = json.loads(path.read_text("utf-8"))
            if which == "qwen" and saved.get("qwen") is None:
                sources["schema-invalid"] = sources.get("schema-invalid", 0) + 1
                continue
            draft = saved[which]
            origin = saved["source"] if which == "report" else "qwen"
            sources[origin] = sources.get(origin, 0) + 1
            gold = to_app(fx["gold_report"], fx["reference_transcript"])
            facts, _ = check(t, draft, False)
            flagged = {f.field.split("[")[0].split(".")[0] for f in facts if f.status != Status.SUPPORTED}
            for field in FIELDS:
                d, g = draft.get(field), gold.get(field)
                if same(field, d, g):
                    if d is not None:
                        ok_fields += 1
                        alarms += field in flagged
                    continue
                errs += 1
                hit = field in flagged
                caught += hit
                rows.append(f"  {fx_id} {field}: {kind(d, g)} | draft={json.dumps(d, ensure_ascii=False)[:70]}"
                            f" gold={json.dumps(g, ensure_ascii=False)[:70]} | {'ФАТЕНО' if hit else 'ПРОПУШТЕНО'}")
        print(f"\n== {source} / {'what the app serves' if which == 'report' else 'Qwen, schema only'} "
              f"(drafts: {sources})")
        print("\n".join(rows))
        print(f"TOTAL {source}/{which}: draft errors {errs}, flagged by /verify {caught}/{errs}; "
              f"correct fields flagged (false alarms) {alarms}/{ok_fields}")


if __name__ == "__main__":
    main("--offline" in sys.argv)
