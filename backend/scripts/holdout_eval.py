"""One run of the frozen verifier (git tag rules-freeze) on DM_004–015, which the rules were not built on.

No key, no LLM: gold report -> /verify logic, against the reference transcript and the real Whisper output.
  false alarms: a correct gold field that is not SUPPORTED (the doctor must look at it for nothing)
  caught:       a single injected error (number +2, dose x2, fever flipped, allergen swapped) that is not SUPPORTED
Run: python -m scripts.holdout_eval    Report the numbers as they come out; do not tune rules on these samples.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.routers.verify import N, check, num  # noqa: E402
from app.schema import Status  # noqa: E402

HELD_OUT = [f"DM_{i:03d}" for i in range(4, 16)]


def to_app(g: dict, transcript: str) -> dict:
    """Eval gold schema -> app Report. Dropped (no app field): name, age, negated findings, labs, current meds.
    ponytail: frequency dropped too, the gold stores "1x1" codes, not the dictated words.
    The eval gold writes [] for "not mentioned"; the app means "explicitly none" by [], so [] -> None
    unless the allergy is actually dictated ("без алергии")."""
    bp = re.fullmatch(r"(\d+)/(\d+)", g.get("blood_pressure") or "")
    meds = []
    for t in g.get("therapy") or []:
        m = re.match(rf"({N})\s*(\S+)?", t.get("dose") or "")
        meds.append({"name": t["name"], "dose": num(m[1]) if m else None, "unit": m[2] if m else None})
    keep = ("symptoms", "duration_days", "fever", "temperature_c", "spo2", "allergies",
            "recommendations", "follow_up_days", "diagnosis")
    out = {k: g.get(k) for k in keep}
    for k in ("recommendations", "allergies", "symptoms"):
        if out[k] == [] and not (k == "allergies" and "алерг" in transcript.lower()):
            out[k] = None
    therapy = ", ".join(f"{t['name']} {t.get('dose') or ''}".strip() for t in g.get("therapy") or [])
    return {**out, "therapy": therapy or None, "pulse_bpm": g.get("heart_rate"),
            "bp_systolic": int(bp[1]) if bp else None, "bp_diastolic": int(bp[2]) if bp else None,
            "medications": meds or None}


def mutations(r: dict):
    """-> (field name in the facts, mutated report)."""
    for f in ("spo2", "pulse_bpm", "temperature_c", "bp_systolic", "duration_days", "follow_up_days"):
        if r.get(f) is not None:
            yield f, {**r, f: r[f] + 2}
    if r.get("fever") is not None:
        yield "fever", {**r, "fever": not r["fever"]}
    if r.get("allergies"):
        swap = "аспирин" if "аспирин" not in r["allergies"][0] else "пеницилин"
        yield "allergies[0]", {**r, "allergies": [swap, *r["allergies"][1:]]}
    for i, m in enumerate(r.get("medications") or []):
        if m["dose"] is not None:
            meds = [*r["medications"]]
            meds[i] = {**m, "dose": m["dose"] * 2}
            yield f"medications[{i}].dose", {**r, "medications": meds}
            break


def flagged(transcript, report) -> dict:
    facts, _ = check(transcript, report, False)
    return {f.field: f for f in facts if f.status != Status.SUPPORTED}


def main():
    for source in ("reference", "whisper"):
        fields = false = muts = caught = 0
        print(f"\n== {source} transcript")
        for fx_id in HELD_OUT:
            fx = json.loads((ROOT / "eval" / "fixtures" / f"{fx_id}.json").read_text("utf-8"))
            t = fx["reference_transcript"] if source == "reference" else \
                (ROOT / "eval" / "asr" / "tts-clean_whisper" / f"{fx_id}.txt").read_text("utf-8")
            gold = to_app(fx["gold_report"], t)
            n = len(check(t, gold, False)[0])
            bad = flagged(t, gold)
            missed = [f for f, rep in mutations(gold) if f not in flagged(t, rep)]
            total = sum(1 for _ in mutations(gold))
            fields, false, muts, caught = fields + n, false + len(bad), muts + total, caught + total - len(missed)
            print(f"{fx_id}: false alarms {len(bad)}/{n} {sorted(bad) or ''} | missed {missed or '-'} of {total}")
        print(f"TOTAL {source}: false alarms {false}/{fields} facts, injected errors caught {caught}/{muts}")


if __name__ == "__main__":
    main()
