# OWNER: Member 3
import re

from fastapi.testclient import TestClient

from app.main import app
from app.routers.verify import flatten
from app.samples import load_fixtures

client = TestClient(app)
FX = {fx["id"]: fx for fx in load_fixtures()}
VITALS = "Пулс 80 удари во минута. Крвен притисок сто и дваесет на осумдесет. Температура 38,5 степени. Има 72 години."


def verify(transcript, inject=False, **report):
    r = client.post("/verify", json={"transcript": transcript, "report": report, "inject_error": inject})
    assert r.status_code == 200
    return {f["field"]: f for f in r.json()["facts"]}


def fixture(fx_id, inject=False, **changes):
    fx = FX[fx_id]
    return verify(fx["reference_transcript"], inject, **{**fx["gold_report"], **changes})


def status(facts, field):
    return facts[field]["status"]


def test_flatten_keeps_explicit_empty_skips_none():
    assert flatten({"spo2": 96, "fever": None, "allergies": ["a", "b"], "symptoms": []}) == [
        ("spo2", 96), ("allergies[0]", "a"), ("allergies[1]", "b"), ("symptoms", []),
    ]


def test_verify_returns_fact_per_field():
    assert set(fixture("DM_001")) == {"symptoms[0]", "duration_days", "fever", "spo2", "allergies[0]"}


# --- done when: gold reports get only SUPPORTED ---

def test_gold_reports_only_supported_with_evidence():
    for fx_id, fx in FX.items():
        for f in fixture(fx_id).values():
            assert f["status"] == "SUPPORTED", (fx_id, f)
            s, e = f["span"]
            assert fx["reference_transcript"][s:e] == f["evidence"]


# --- 1. numerical: keyword, number, unit; a bare number is no evidence ---

def test_vitals_supported():
    facts = verify(VITALS, pulse=80, blood_pressure="120/80", temperature=38.5, fever=True)
    assert {f["status"] for f in facts.values()} == {"SUPPORTED"}


def test_vitals_contradicted():
    facts = verify(VITALS, pulse=90, blood_pressure="130/80", temperature=37, fever=False)
    assert {f["status"] for f in facts.values()} == {"CONTRADICTED"}


def test_number_without_parameter_is_not_evidence():
    assert status(verify("Има 72 години.", pulse=72), "pulse") == "UNSUPPORTED"


def test_keyword_without_unit_needs_review():
    assert status(verify("Пулс 80.", pulse=80), "pulse") == "REVIEW_REQUIRED"


def test_wrong_duration_and_dose_contradicted():
    assert status(fixture("DM_001", duration_days=7), "duration_days") == "CONTRADICTED"
    assert status(fixture("DM_002", therapy="бисопролол 50 mg"), "therapy") == "CONTRADICTED"


# --- 2. RapidFuzz picks the sentence, a rule gives the status ---

def test_swapped_allergen_contradicted():
    assert status(fixture("DM_001", allergies=["аспирин"]), "allergies[0]") == "CONTRADICTED"


def test_allergy_against_no_allergies_contradicted():
    assert status(fixture("DM_003", allergies=["пеницилин"]), "allergies[0]") == "CONTRADICTED"


def test_invented_diagnosis_unsupported():
    assert status(fixture("DM_001", diagnosis="пневмонија"), "diagnosis") == "UNSUPPORTED"


def test_negated_symptom_contradicted():
    assert status(verify("Нема кашлица.", symptoms=["кашлица"]), "symptoms[0]") == "CONTRADICTED"


def test_field_without_rule_needs_review():
    assert status(fixture("DM_001", symptoms=[]), "symptoms") == "REVIEW_REQUIRED"


# --- None = not mentioned, [] = explicitly none ---

def test_explicit_none_against_dictated_allergy_contradicted():
    assert status(fixture("DM_001", allergies=[]), "allergies") == "CONTRADICTED"


def test_dictated_but_not_reported_missing():
    assert status(fixture("DM_001", allergies=None), "allergies") == "MISSING"
    assert status(verify("Температура 38 степени."), "temperature") == "MISSING"


# --- 4. "Внеси грешка" is marked source=injected ---

def test_inject_error_flips_spo2():
    f = fixture("DM_001", inject=True)["spo2"]
    assert (f["value"], f["status"], f["source"]) == (98, "CONTRADICTED", "injected")


def test_inject_error_flips_negation_when_no_spo2():
    f = fixture("DM_003", inject=True)["fever"]
    assert (f["status"], f["source"]) == ("CONTRADICTED", "injected")


# --- 3. /export re-verifies; done when: unconfirmed CONTRADICTED -> 409 ---

def export(inject=False, acknowledged=()):
    fx = FX["DM_001"]
    return client.post("/export", json={
        "transcript": fx["reference_transcript"], "report": fx["gold_report"], "injected_error": inject,
        "facts": [], "doctor": "д-р Тест", "acknowledged": list(acknowledged),
    })


def test_export_docx_with_stable_hash():
    r1, r2 = export(), export()
    assert r1.status_code == 200
    assert r1.content[:2] == b"PK"  # docx is a zip
    assert re.fullmatch(r"[0-9a-f]{64}", r1.headers["x-sha256"])
    assert r1.headers["x-sha256"] == r2.headers["x-sha256"]


def test_export_unconfirmed_contradicted_409():
    r = export(inject=True)
    assert r.status_code == 409
    assert "spo2" in r.text


def test_export_after_confirmation_ok():
    assert export(inject=True, acknowledged=["spo2"]).status_code == 200
