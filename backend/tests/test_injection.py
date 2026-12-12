import json
from copy import deepcopy

import httpx
import pytest
from scripts.error_injection import (
    differences,
    evaluate,
    examples,
    export_trials,
    flatten,
    local_baseline,
    remote_verifier,
    team_verifier,
    variants,
)


def test_scenarios_and_changes():
    cases = examples()
    assert len(cases) == len({item["scenario_id"] for item in cases}) == 3
    for item in cases:
        snapshot = deepcopy(item)
        trials = list(variants(item))
        assert len(trials) == 7
        assert [differences(item["gold_report"], r) for _, r in trials] == [
            set(),
            {"spo2", "pulse_bpm"},
            {"medications[0].unit"},
            {"fever"},
            {"medications[0].name"},
            {"diagnosis"},
            {"duration_days"},
        ]
        assert trials == list(variants(item))
        assert item == snapshot


def test_baseline():
    r = evaluate(examples(), local_baseline)
    assert r["metrics"]["fully_caught"] == r["mutations"] == 18
    assert r["metrics"]["tp"] == 21
    assert r["metrics"]["clean_flagged"] == 0
    assert evaluate(examples())["metrics"] is None


def test_not_scored_against_own_predictions():
    def never(t, c):
        return [{"field": "spo2", "status": "SUPPORTED"}]

    m = evaluate(examples(), never)["metrics"]
    assert m["fn"] == 21 and m["recall"] == 0 and m["precision"] is None

    def always(t, c):
        return [{"field": "spo2", "status": "CONTRADICTED"}]

    m = evaluate(examples(), always)["metrics"]
    assert m["clean_flagged"] == 3 and m["fp"] == 18 and m["tp"] == 3
    assert m["fn"] == 18 and m["fully_caught"] == 0
    assert flatten({"x": [], "y": None, "z": False}) == {"x": [], "z": False}


def test_reference_is_not_visible(monkeypatch):
    seen = []

    def post(url, **kwargs):
        body = kwargs["json"]
        assert (
            set(body) == {"transcript", "report", "inject_error"} and body["inject_error"] is False
        )
        assert "gold_report" not in json.dumps(body)
        seen.append(body)
        return httpx.Response(
            200,
            json={"facts": [{"field": "fever", "status": "REVIEW_REQUIRED"}]},
            request=httpx.Request("POST", url),
        )

    monkeypatch.setattr(httpx, "post", post)
    m = evaluate(examples(), remote_verifier("https://example.invalid/verify"))["metrics"]
    assert len(seen) == 21 and m["review"] == 21 and m["tp"] == 0 and m["fp"] == 0


def test_reject_conflicting_statuses():
    with pytest.raises(ValueError):
        evaluate(examples(), lambda t, c: [{"field": "spo2", "status": "SUPPORTED"}] * 2)


def test_offline_requests_match_separate_scoring_key(tmp_path):
    from hashlib import sha256

    cases = examples()
    export_trials(cases, tmp_path)
    requests = (tmp_path / "injection_requests.jsonl").read_bytes()
    keys = json.loads((tmp_path / "injection_key.json").read_text(encoding="utf-8"))
    assert len(keys) == len(requests.splitlines()) == 21
    assert sum(len(k["expected_fields"]) for k in keys) == 21
    refs = {case["scenario_id"]: case["gold_report"] for case in cases}
    for line, key in zip(requests.splitlines(), keys, strict=True):
        body = json.loads(line)
        assert sha256(line).hexdigest() == key["sha256"]
        assert set(body) == {"report", "transcript", "inject_error"}
        assert body["inject_error"] is False
        assert differences(refs[key["scenario_id"]], body["report"]) == set(key["expected_fields"])
    export_trials(list(reversed(cases)), tmp_path)
    assert (tmp_path / "injection_requests.jsonl").read_bytes() == requests


def test_no_implicit_unit_or_invalid_swap():
    for key, value in [
        ("pulse_bpm", 120),
        ("spo2", None),
        ("medications", None),
        ("medications", [{"name": "парацетамол", "dose": None, "unit": None, "frequency": None}]),
    ]:
        case = deepcopy(examples()[0])
        case["gold_report"][key] = value
        with pytest.raises(ValueError):
            list(variants(case))


def test_skip_undosed_first_drug_for_unit_mutation():
    case = deepcopy(examples()[0])
    case["gold_report"]["medications"].insert(
        0, {"name": "ибупрофен", "dose": None, "unit": None, "frequency": None}
    )
    modified = dict(variants(case))["unit"]
    assert differences(case["gold_report"], modified) == {"medications[1].unit"}


def test_actual_verifier_contract():
    result = evaluate(examples(), team_verifier)
    assert result["clean"] == 3 and result["mutations"] == 18
    for row in result["cases"]:
        assert row["injected_error"] == (row["kind"] != "clean")
        if row["kind"] == "unit":
            assert row["expected_fields"] == ["medications[0].unit"]
            assert row["scored_fields"] == ["medications[0].dose"]
    assert result["metrics"]["tp"] + result["metrics"]["fn"] == 21
