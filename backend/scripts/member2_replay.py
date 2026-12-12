"""Offline comparison of the 2.2 drafts with gold, using the same field scoring as 2.1."""

import json
from collections import Counter

from app.reporting.contract import ReportResult

from scripts.pipeline_eval import FIELDS, HELD_OUT, ROOT, Status, check, same, to_app


def score(source: str, records: dict) -> Counter:
    if set(records) != set(HELD_OUT):
        raise ValueError("Потребни се сите 12 нацрти.")
    counts = Counter()
    for case in HELD_OUT:
        fixture = json.loads((ROOT / "eval/fixtures" / f"{case}.json").read_text("utf-8"))
        if fixture["synthetic"] is not True:
            raise ValueError("Само синтетички примери.")
        reference = fixture["reference_transcript"]
        text = (
            reference
            if source == "reference"
            else (ROOT / "eval/asr/tts-clean_whisper" / f"{case}.txt").read_text("utf-8")
        )
        result = ReportResult.model_validate(records[case])
        if result.injected_error:
            raise ValueError("Ова мерење е без внесени грешки.")
        counts[result.source] += 1
        draft = result.report.model_dump()
        gold = to_app(fixture["gold_report"], reference)
        # Establish differences independently of /verify.
        errors = {k for k in FIELDS if not same(k, draft[k], gold.get(k))}
        correct = {k for k in FIELDS if draft[k] is not None and k not in errors}
        facts, _ = check(text, draft, False)
        flagged = {
            f.field.split("[")[0].split(".")[0] for f in facts if f.status != Status.SUPPORTED
        }
        counts.update(
            errors=len(errors),
            caught=len(errors & flagged),
            correct=len(correct),
            alarms=len(correct & flagged),
        )
        if errors:
            print(
                case, "означени", sorted(errors & flagged), "без ознака", sorted(errors - flagged)
            )
    return counts


if __name__ == "__main__":
    saved = json.loads((ROOT / "eval/member2_drafts.json").read_text("utf-8"))
    for name in ("reference", "whisper"):
        print(name, score(name, saved[name]))
