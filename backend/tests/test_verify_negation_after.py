"""Negation after the term, a suspected diagnosis, and a left-out recommendation (verify.py)."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schema import Report
from app.routers import verify as verify_router

client = TestClient(app)


@pytest.fixture(autouse=True)
def dictation_rules_only(monkeypatch):
    """These tests check the rules against the dictation; the report minimum has its own (test_required.py)."""
    monkeypatch.setattr(verify_router, "required_facts", lambda report, facts: [])


EMPTY = dict.fromkeys(Report.model_fields)


def run(transcript, **fields):
    report = {**EMPTY, **fields}
    facts = client.post("/verify", json={"transcript": transcript, "report": report}).json()["facts"]
    status = client.post(
        "/export",
        json={"transcript": transcript, "report": report, "facts": facts, "source": "live", "doctor": "Демо"},
    ).status_code
    return {f["field"]: f["status"] for f in facts}, status


@pytest.mark.parametrize(
    "text",
    ["Пневмонија не е потврдена.", "Пневмонија е исклучена.", "Пневмонијата е исклучена со рендген."],
)
def test_negation_after_diagnosis_is_contradicted(text):
    facts, export = run(text, diagnosis="пневмонија")
    assert facts["diagnosis"] == "CONTRADICTED" and export == 409


@pytest.mark.parametrize("text", ["Се сомневаме на пневмонија.", "Да се исклучи пневмонија."])
def test_suspected_diagnosis_needs_review(text):
    facts, export = run(text, diagnosis="пневмонија")
    assert facts["diagnosis"] == "REVIEW_REQUIRED" and export == 409


def test_stated_diagnosis_stays_supported():
    for text in ["Дијагноза пневмонија.", "Дијагноза пневмонија, потврдена на рендген. Бронхитис е исклучен."]:
        facts, export = run(text, diagnosis="пневмонија")
        assert facts["diagnosis"] == "SUPPORTED" and export == 200


def test_left_out_recommendation_is_missing():
    facts, export = run("Се препорачува одмор и доволно течности.", recommendations=["одмор"])
    assert facts["recommendations[0]"] == "SUPPORTED"
    assert facts["recommendations"] == "MISSING" and export == 409


def test_all_recommendations_and_negated_one_are_fine():
    facts, export = run("Се препорачува одмор и доволно течности.", recommendations=["одмор", "доволно течности"])
    assert "recommendations" not in facts and export == 200
    facts, export = run("Се препорачува одмор. Не се препорачува физичка активност.", recommendations=["одмор"])
    assert "recommendations" not in facts and export == 200
