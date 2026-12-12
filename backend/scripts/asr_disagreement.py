"""Offline measurement: would "Whisper and Moonshine disagree here" catch Whisper's dangerous errors?

Same audio (tts-clean) through both models, compared only on critical tokens (numbers, units, known drugs).
No gateway call, no key: reads eval/asr/ and eval/fixtures/.  Run: python -m scripts.asr_disagreement
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.routers.verify import DRUGS, N, normalise, same_word  # noqa: E402

# Personal ID (ЕМБГ), also when ASR splits it ("1403 9751238", "3-0-5-9-..."): privacy, not a clinical value.
EMBG = re.compile(r"\d(?:[\s-]?\d){7,}")


def critical(text: str) -> Counter:
    t = normalise(EMBG.sub(" ", text))
    words = re.findall(r"\w+", t)
    return Counter(re.findall(N, t)) + Counter(re.findall(r"\b(?:mg|mcg|ml|g)\b|%", t)) + \
        Counter(d for w in words for d in DRUGS if same_word(d, w))


def main():
    asr = ROOT / "eval" / "asr"
    errs = caught = clean = false_alarms = 0
    for f in sorted((ROOT / "eval" / "fixtures").glob("DM_*.json")):
        ref = critical(json.loads(f.read_text("utf-8"))["reference_transcript"])
        w = critical((asr / "tts-clean_whisper" / f"{f.stem}.txt").read_text("utf-8"))
        m = critical((asr / "tts-clean_moonshine-base" / f"{f.stem}.txt").read_text("utf-8"))
        wrong, flagged = (w - ref) + (ref - w), (w - m) + (m - w)  # tokens Whisper got wrong / where models differ
        hit = wrong & flagged
        errs += sum(wrong.values())
        caught += sum(hit.values())
        if not wrong:
            clean += 1
            false_alarms += bool(flagged)
        print(f"{f.stem}: whisper wrong {dict(wrong) or '-'} | disagree {dict(flagged) or '-'}")
    print(f"\nWhisper critical-token errors caught by disagreement: {caught}/{errs}")
    print(f"Dictations where Whisper was right but the models disagree (false alarm): {false_alarms}/{clean}")


if __name__ == "__main__":
    main()
