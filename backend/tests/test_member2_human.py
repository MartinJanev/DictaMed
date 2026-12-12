"""Member 2. DM_H01: the first human dictation (fictional patient) through live Whisper.

Rules are checked on the exact ASR transcript. The strict xfails document verifier gaps in
verify.py (Member 3) without editing it: when one is fixed, it turns red; remove its marker.
"""

import json
from pathlib import Path

import pytest
from app.main import app
from app.reporting.extraction import rules
from app.reporting.privacy import MaskedText
from app.routers import report as endpoint
from app.schema import Report
from fastapi.testclient import TestClient

client = TestClient(app)
EMPTY = dict.fromkeys(Report.model_fields)
ASR = (
    "Бациентка Елена Николовска, 34 години доаѓа на контролен преглед поради сува кашлица, "
    "болки во крлото и покачана телесна температура. 38 степени салзиусови во последните три "
    "дена. Работна дијагноза: Акутерингитис, најверојатно од вирусна етиологија. Аусхул плац, "
    "вторниот наод на белите дробови е Уреден. Сатурацијата изнесува 99%. Се препорачува "
    "симптоматска терапија доволен внес на течности, одмор и следење на телесната температура. "
    "Да се направи контролен преглед, доколку симптомите не се подобрат во наредните 3 до 5 сила."
)
NAME = ("Елена", "Николовска")
HUMAN = Path(__file__).resolve().parents[2] / "eval" / "human" / "DM_H01.json"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    endpoint._live_limit.reset()
    monkeypatch.delenv("VEZILKA_API_KEY", raising=False)
    monkeypatch.setattr(endpoint.vezilka, "client", None)


def test_fixture_file_matches_the_test():
    case = json.loads(HUMAN.read_text(encoding="utf-8"))
    assert case["asr_transcript"] == ASR
    assert case["synthetic"] and case["human_recorded"] and case["reviewed"] is False
    assert case["gold_report"].keys() == EMPTY.keys()


def test_rules_draft_from_the_asr_transcript():
    response = client.post("/report?include_meta=true", json={"transcript": ASR}).json()
    assert response["source"] == "rules" and response["fallback"] == "no_key"
    draft = response["report"]
    assert "кашлица" in draft["symptoms"]
    assert draft["duration_days"] == 3
    assert draft["fever"] is True
    assert draft["temperature_c"] == 38
    assert draft["spo2"] == 99
    assert draft["diagnosis"] == "Акутерингитис"  # verbatim ASR, never corrected
    assert draft["recommendations"]
    assert draft["medications"] is None
    assert draft["follow_up_days"] is None  # „3 до 5 сила“ is a range with an unclear unit


def test_explicit_statements_only():
    assert rules("Нема покачена телесна температура.").fever is False
    assert rules("Температура 37 степени.").fever is None
    assert rules("Покачена температура. 50 степени.").temperature_c is None
    assert rules("Кашлица. 38 степени во собата.").temperature_c is None
    assert rules("Не се препорачува одмор.").recommendations is None
    assert rules("Се препорачува одмор и течности.").recommendations == ["одмор", "течности"]


def test_name_is_masked_before_generation(monkeypatch):
    sent = []

    def chat(role, messages):
        sent.append(messages[-1]["content"])
        return json.dumps({"entities": []} if role == "ner" else EMPTY)

    monkeypatch.setenv("VEZILKA_API_KEY", "test-only")
    monkeypatch.setattr(endpoint, "_chat", chat)
    response = client.post("/report", json={"transcript": ASR})
    assert response.headers["x-report-source"] == "live" and len(sent) == 2
    assert not any(part in text for text in sent for part in NAME)
    assert not any(part in MaskedText(ASR).apply_regex().checked_text() for part in NAME)


def facts(transcript, **report):
    body = {"transcript": transcript, "report": {**EMPTY, **report}}
    return client.post("/verify", json=body).json()["facts"]


def gap(reason):
    return pytest.mark.xfail(strict=True, reason=f"verify.py (Member 3): {reason}")


@gap("an omitted second symptom is not flagged and export is allowed")
def test_omitted_symptom_is_flagged_and_blocks_export():
    text, report = "Пациентот има кашлица и главоболка.", {**EMPTY, "symptoms": ["кашлица"]}
    found = facts(text, **report)
    assert any(f["field"].startswith("symptoms") and f["status"] == "MISSING" for f in found)
    body = {"transcript": text, "report": report, "facts": found, "doctor": "Демо"}
    assert client.post("/export", json=body).status_code == 409


@gap("an omitted „болки во грлото“ (not in the symptom list) is not flagged")
def test_omitted_throat_pain_is_flagged():
    found = facts("Пациентот има сува кашлица и болки во грлото.", symptoms=["кашлица"])
    assert any(f["field"].startswith("symptoms") and f["status"] != "SUPPORTED" for f in found)


@gap("38 in the next sentence is not read, so 39 gets „без бројка и единица“")
def test_temperature_in_the_next_sentence_contradicts():
    text = "Покачана телесна температура. 38 степени Целзиусови во последните три дена."
    found = facts(text, temperature_c=39)
    assert {f["status"] for f in found if f["field"] == "temperature_c"} == {"CONTRADICTED"}


@gap("„симптоматска терапија“ is not a drug, but medications is MISSING")
def test_symptomatic_therapy_is_not_a_missing_drug():
    found = facts("Се препорачува симптоматска терапија и одмор.", medications=None)
    assert not any(f["field"] == "medications" and f["status"] == "MISSING" for f in found)


@gap("an ASR-garbled diagnosis is CONTRADICTED, better REVIEW_REQUIRED (possible ASR error)")
def test_asr_garbled_diagnosis_needs_review():
    found = facts("Работна дијагноза: Акутерингитис.", diagnosis="акутен фарингитис")
    assert {f["status"] for f in found if f["field"] == "diagnosis"} == {"REVIEW_REQUIRED"}
