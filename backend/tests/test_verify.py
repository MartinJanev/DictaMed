# OWNER: Member 3
import re

from fastapi.testclient import TestClient

from app.main import app
from app.routers.verify import flatten
from app.samples import load_fixtures

client = TestClient(app)
FX = {fx["id"]: fx for fx in load_fixtures()}


def verify(fx_id, inject=False, **changes):
    fx = FX[fx_id]
    report = {**fx["gold_report"], **changes}
    r = client.post("/verify", json={"transcript": fx["reference_transcript"], "report": report, "inject_error": inject})
    assert r.status_code == 200
    return {f["field"]: f for f in r.json()["facts"]}


def test_flatten():
    assert flatten({"spo2": 96, "fever": None, "allergies": ["a", "b"], "symptoms": []}) == [
        ("spo2", 96), ("allergies[0]", "a"), ("allergies[1]", "b"),
    ]


def test_verify_returns_fact_per_field():
    fx = load_fixtures()[0]
    r = client.post("/verify", json={"transcript": fx["reference_transcript"], "report": fx["gold_report"]})
    assert r.status_code == 200
    assert {f["field"] for f in r.json()["facts"]} == {"symptoms[0]", "duration_days", "fever", "spo2", "allergies[0]"}


def test_gold_reports_fully_supported_with_evidence():
    for fx_id in FX:
        for f in verify(fx_id).values():
            assert f["status"] == "SUPPORTED", (fx_id, f)
            s, e = f["span"]
            assert FX[fx_id]["reference_transcript"][s:e] == f["evidence"]


def test_inject_error_flips_spo2():
    f = verify("DM_001", inject=True)["spo2"]
    assert (f["value"], f["status"]) == (98, "CONTRADICTED")
    assert "симулирана" in f["reason"]


def test_inject_error_drops_negation_when_no_spo2():
    assert verify("DM_003", inject=True)["fever"]["status"] == "CONTRADICTED"


def test_swapped_allergen_contradicted():
    assert verify("DM_001", allergies=["аспирин"])["allergies[0]"]["status"] == "CONTRADICTED"


def test_allergy_against_no_allergies_contradicted():
    assert verify("DM_003", allergies=["пеницилин"])["allergies[0]"]["status"] == "CONTRADICTED"


def test_invented_diagnosis_unsupported():
    assert verify("DM_001", diagnosis="пневмонија")["diagnosis"]["status"] == "UNSUPPORTED"


def test_wrong_dose_contradicted():
    assert verify("DM_002", therapy="бисопролол 50 mg")["therapy"]["status"] == "CONTRADICTED"


def test_wrong_duration_contradicted():
    assert verify("DM_001", duration_days=7)["duration_days"]["status"] == "CONTRADICTED"


def test_dropped_allergy_missing():
    assert verify("DM_001", allergies=[])["allergies"]["status"] == "MISSING"


def test_export_docx_with_stable_hash():
    fx = FX["DM_001"]
    body = {"transcript": fx["reference_transcript"], "report": fx["gold_report"], "facts": [], "doctor": "д-р Тест"}
    r1, r2 = client.post("/export", json=body), client.post("/export", json=body)
    assert r1.status_code == 200
    assert r1.content[:2] == b"PK"  # docx is a zip
    assert re.fullmatch(r"[0-9a-f]{64}", r1.headers["x-sha256"])
    assert r1.headers["x-sha256"] == r2.headers["x-sha256"]
