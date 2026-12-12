# Roles: a GP settles a case (diagnosis + therapy) or refers it (упат); a specialist reports diagnosis + therapy.
# Missing parts are checks the doctor confirms ("Потврдувам"), never a hard stop.
import io

from docx import Document
from fastapi.testclient import TestClient

from app.main import app
import pytest
from app.routers import verify as verify_router

client = TestClient(app)


@pytest.fixture(autouse=True)
def dictation_rules_only(monkeypatch):
    """These tests check the rules against the dictation; the report minimum has its own (test_required.py)."""
    monkeypatch.setattr(verify_router, "required_facts", lambda report, facts: [])


COUGH = "Пациентот има кашлица пет дена. Сатурација 96%."
BASE = {"symptoms": ["кашлица"], "duration_days": 5, "spo2": 96}
GP_DONE = ("Пациентот има кашлица пет дена. Сатурација 96%. Дијагноза акутен бронхитис. "
           "Терапија парацетамол 500 милиграми.")


def role_flags(transcript, report, role):
    r = client.post("/verify", json={"transcript": transcript, "report": report, "role": role})
    assert r.status_code == 200
    return sorted(f["field"] for f in r.json()["facts"] if "лекар" in (f["reason"] or "") or "специјалист" in (f["reason"] or ""))


def export(transcript, report, role, acknowledged=(), report_source=None):
    return client.post("/export", json={"transcript": transcript, "report": report, "facts": [], "doctor": "д-р Тест",
                                        "acknowledged": list(acknowledged), "role": role, "report_source": report_source})


def title(r) -> str:
    return next(p.text for p in Document(io.BytesIO(r.content)).paragraphs if p.text.strip())


def test_no_role_is_unchanged():
    assert role_flags(COUGH, BASE, None) == []


def test_specialist_needs_diagnosis_and_therapy_then_confirms():
    assert role_flags(COUGH, BASE, "specialist") == ["diagnosis", "therapy"]
    assert export(COUGH, BASE, "specialist").status_code == 409
    r = export(COUGH, BASE, "specialist", ["diagnosis", "therapy"], report_source="rules")
    assert r.status_code == 200 and title(r) == "СПЕЦИЈАЛИСТИЧКИ ИЗВЕШТАЈ"
    assert any(p.text == "Нацрт: локални правила, без модел" for p in Document(io.BytesIO(r.content)).paragraphs)


def test_gp_with_referral_needs_nothing_more():
    t = COUGH + " Упат кај пулмолог."
    report = {**BASE, "recommendations": ["упат кај пулмолог"]}
    assert role_flags(t, report, "general") == []
    r = export(t, report, "general")
    assert r.status_code == 200 and title(r) == "ИЗВЕШТАЈ ОД МАТИЧЕН ЛЕКАР — УПАТ ДО СПЕЦИЈАЛИСТ"


def test_gp_who_settles_the_case_needs_no_referral():
    report = {**BASE, "diagnosis": "акутен бронхитис", "medications": [{"name": "парацетамол", "dose": 500, "unit": "mg"}]}
    assert role_flags(GP_DONE, report, "general") == []
    assert role_flags(COUGH, BASE, "general") == ["diagnosis", "therapy"]
