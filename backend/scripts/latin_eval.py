"""Latin terms in a dictation (L2): the DM_001–003 dictations with Latin words, in Latin script ("lat") and as
Whisper may write them, in Cyrillic ("cyr"). Gold is the Macedonian report the doctor expects.
  flagged:      a correct field that is not SUPPORTED (false alarm, safe)
  false passes: an injected error (holdout_eval.mutations) that is still SUPPORTED (unsafe)
Run: python -m scripts.latin_eval
"""
import json

from scripts.holdout_eval import ROOT, check, flagged, mutations


def main():
    cases = json.loads((ROOT / "eval" / "latin" / "latin.json").read_text("utf-8"))
    for form in ("lat", "cyr"):
        n = alarms = muts = passes = 0
        print(f"\n== {form}")
        for c in cases:
            t, gold = c[form], c["gold"]
            bad = flagged(t, gold)
            missed = [f for f, rep in mutations(gold) if f not in flagged(t, rep)]
            n, alarms = n + len(check(t, gold, False)[0]), alarms + len(bad)
            muts, passes = muts + sum(1 for _ in mutations(gold)), passes + len(missed)
            print(f"{c['id']}: flagged {sorted(bad)} | false passes {missed or '-'}")
        print(f"TOTAL {form}: correct fields flagged {alarms}/{n}, false passes {passes}/{muts}")


if __name__ == "__main__":
    main()
