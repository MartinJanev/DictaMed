"""Controlled development experiment. Never send gold or mutation metadata to a verifier."""

from __future__ import annotations

import json
import sys
from argparse import ArgumentParser
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from app.reporting.contract import CONFIG, Draft
from app.reporting.extraction import rules
from app.schema import Status, VerifyRequest


def examples():
    cases = []
    for file in sorted((BACKEND / "tests" / "report_cases").glob("M2_*.json")):
        cases.append(json.loads(file.read_text(encoding="utf-8")))
    return cases


def team_verifier(transcript, candidate):
    from app.routers.verify import verify

    request = VerifyRequest.model_validate(request_body(transcript, candidate))
    return [fact.model_dump(mode="json") for fact in verify(request).facts]


def scoring_fields(fields):
    # The team's Fact contract scores quantity and unit together on the dose path.
    return {
        f.removesuffix(".unit") + ".dose"
        if f.startswith("medications[") and f.endswith(".unit")
        else f
        for f in fields
    }


ERROR_STATES = {"UNSUPPORTED", "MISSING", "CONTRADICTED"}


def flatten(value, path=""):
    if value is None:
        return {}
    if isinstance(value, dict):
        return {
            k: v
            for key, item in value.items()
            for k, v in flatten(item, f"{path}.{key}" if path else key).items()
        }
    if isinstance(value, list) and value:
        return {
            k: v for i, item in enumerate(value) for k, v in flatten(item, f"{path}[{i}]").items()
        }
    # An empty list represents an explicit negative statement.
    return {path: value}


def differences(gold, candidate):
    left, right = flatten(gold), flatten(candidate)
    return {key for key in left.keys() | right.keys() if left.get(key) != right.get(key)}


def variants(case):
    gold = case["gold_report"]
    Draft.model_validate(gold)
    dosed_index = next(
        (i for i, med in enumerate(gold["medications"] or []) if med["unit"] is not None),
        None,
    )
    if not (
        case["synthetic"] is True
        and case["split"] == "development"
        and gold["diagnosis"] is None
        and gold["fever"] is not None
        and gold["duration_days"] is not None
        and gold["spo2"] is not None
        and gold["pulse_bpm"] is not None
        and gold["pulse_bpm"] <= 100
        and gold["spo2"] != gold["pulse_bpm"]
        and dosed_index is not None
    ):
        raise ValueError("Потребен е соодветен синтетички развоен пример.")
    yield "clean", deepcopy(gold)
    swap = deepcopy(gold)
    swap["spo2"], swap["pulse_bpm"] = gold["pulse_bpm"], gold["spo2"]
    yield "swap_parameters", swap
    unit = deepcopy(gold)
    med = unit["medications"][dosed_index]
    med["unit"] = "ml" if med["unit"] == "mg" else "mg"
    yield "unit", unit
    yield "negation", {**deepcopy(gold), "fever": not gold["fever"]}
    drug = deepcopy(gold)
    original = drug["medications"][0]["name"]
    drug["medications"][0]["name"] = next(
        v for v in CONFIG["drugs"] if v != original and v not in case["transcript"].casefold()
    )
    yield "drug", drug
    yield "invented_diagnosis", {**deepcopy(gold), "diagnosis": "измислена тестна состојба"}
    yield "omission", {**deepcopy(gold), "duration_days": None}


def local_baseline(transcript, candidate):
    """Independent transcript-only rules for a diagnostic run, not the team Engine."""
    reference = rules(transcript)
    observed = flatten(reference.model_dump())
    proposed = flatten(candidate)
    facts = []
    for field in sorted(observed.keys() | proposed.keys()):
        if field not in observed:
            state = "UNSUPPORTED"
        elif field not in proposed:
            state = "MISSING"
        elif field.split("[")[0] in {"recommendations", "diagnosis", "therapy"}:
            state = "REVIEW_REQUIRED"
        elif proposed[field] != observed[field]:
            state = "CONTRADICTED"
        else:
            state = "SUPPORTED"
        facts.append({"field": field, "status": state})
    return facts


def request_body(transcript, candidate):
    # Already mutated candidates must not trigger another injection.
    return {"transcript": transcript, "report": candidate, "inject_error": False}


def export_trials(cases, directory: Path):
    """Save reproducible, mixed requests separately from the scoring key."""
    trials = []
    for case in cases:
        for kind, report in variants(case):
            candidate = Draft.model_validate(report).model_dump()
            body = request_body(case["transcript"], candidate)
            encoded = json.dumps(body, ensure_ascii=False, sort_keys=True, allow_nan=False)
            digest = sha256(encoded.encode("utf-8")).hexdigest()
            key = {
                "sha256": digest,
                "scenario_id": case["scenario_id"],
                "kind": kind,
                "expected_fields": sorted(differences(case["gold_report"], candidate)),
            }
            trials.append((digest, encoded, key))
    if not trials or len({t[0] for t in trials}) != len(trials):
        raise ValueError("Празна или дуплирана серија на проби.")
    trials.sort(key=lambda trial: trial[0])
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "injection_requests.jsonl").write_bytes(
        "".join(row + "\n" for _, row, _ in trials).encode("utf-8")
    )
    (directory / "injection_key.json").write_text(
        json.dumps([key for _, _, key in trials], ensure_ascii=False, indent=2), encoding="utf-8"
    )


def remote_verifier(url):
    def check(transcript, candidate):
        # The candidate already includes the change. Never inject it twice.
        response = httpx.post(
            url,
            json=request_body(transcript, candidate),
            timeout=CONFIG["verify_timeout"],
            follow_redirects=False,
        )
        response.raise_for_status()
        facts = response.json()["facts"]
        if not isinstance(facts, list) or not facts:
            raise ValueError("Проверувачот не врати факти.")
        return facts

    return check


def evaluate(cases, check=None):
    if not cases:
        raise ValueError("Нема развојни случаи за проверка.")
    counts = dict.fromkeys(
        ("tp", "fp", "fn", "clean", "clean_flagged", "mutations", "fully_caught", "review"), 0
    )
    rows = []
    for case in cases:
        for kind, report in variants(case):
            candidate = Draft.model_validate(report).model_dump()
            expected = differences(case["gold_report"], candidate)
            if bool(expected) != (kind != "clean"):
                raise ValueError("Невалидна мутација.")
            row = {
                "scenario_id": case["scenario_id"],
                "kind": kind,
                "expected_fields": sorted(expected),
            }
            row["injected_error"] = bool(expected)
            counts["mutations" if expected else "clean"] += 1
            if check is not None:
                facts = check(case["transcript"], deepcopy(candidate))
                predicted = set()
                seen = set()
                for fact in facts:
                    field = fact["field"]
                    state = Status(fact["status"]).value
                    if field in seen:
                        raise ValueError("Повеќе статуси за едно поле.")
                    seen.add(field)
                    if state in ERROR_STATES:
                        predicted.add(field)
                    if state == "REVIEW_REQUIRED":
                        counts["review"] += 1
                expected, predicted = scoring_fields(expected), scoring_fields(predicted)
                row["scored_fields"] = sorted(expected)
                counts["tp"] += len(expected & predicted)
                counts["fp"] += len(predicted - expected)
                counts["fn"] += len(expected - predicted)
                counts["fully_caught"] += int(bool(expected) and expected <= predicted)
                counts["clean_flagged"] += int(not expected and bool(predicted))
                row["detected_fields"] = sorted(predicted)
                row["missed"] = sorted(expected - predicted)
                row["extra"] = sorted(predicted - expected)
            rows.append(row)
    metrics = None
    if check is not None:
        tp, fp, fn = (counts[k] for k in ("tp", "fp", "fn"))

        def ratio(n, d):
            return n / d if d else None

        metrics = {
            **counts,
            "precision": ratio(tp, tp + fp),
            "recall": ratio(tp, tp + fn),
            "f1": ratio(2 * tp, 2 * tp + fp + fn),
            "false_alarm_rate": ratio(counts["clean_flagged"], counts["clean"]),
        }
    return {
        "clean": counts["clean"],
        "mutations": counts["mutations"],
        "metrics": metrics,
        "cases": rows,
    }


def main():
    parser = ArgumentParser(description="Контролирани грешки врз рачни транскрипти.")
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--verify-url", help="Точна адреса на тимскиот сервис за проверка.")
    choice.add_argument("--baseline", action="store_true", help="Локални правила на член 2.")
    choice.add_argument(
        "--team", action="store_true", help="Тимската функција за проверка, локално."
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.team:
        mode, check = "team", team_verifier
    elif args.verify_url:
        mode, check = "team", remote_verifier(args.verify_url)
    elif args.baseline:
        mode, check = "baseline", local_baseline
    else:
        mode, check = "generation", None
    result = {
        "mode": mode,
        "split": "development",
        "gold_review": "PENDING",
        **evaluate(examples(), check),
    }
    path = args.output_dir / f"injection_{mode}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode == "generation":
        export_trials(examples(), path.parent)
        print("Барања · injection_requests.jsonl · одделен клуч за оценување · injection_key.json")
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Чисти примери", result["clean"], "· мутации", result["mutations"])
    if mode == "baseline":
        print("Локална проверка на член 2. Тимскиот сервис не е мерен.")
    if result["metrics"]:
        m = result["metrics"]
        print(
            f"Целосно откриени {m['fully_caught']} од {m['mutations']} · чисти со лажен аларм {m['clean_flagged']} од {m['clean']}"
        )
    print(path.name)


if __name__ == "__main__":
    main()
