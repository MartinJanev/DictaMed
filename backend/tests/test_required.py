# A report that matches the dictation can still be too thin to go out: the minimum every report must hold.
# Missing parts are MISSING: never ticked away, the doctor fills them in (a typed value is then „нема доказ“).
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)
# The case from the screen: everything matches the dictation, nothing else is there.
T = ("Пациентката Ана Стојанова има главоболка и температура два дена. Без алергии. "
     "Дијагноза вирусна инфекција. Терапија парацетамол 500 милиграми.")
THIN = {"symptoms": ["главоболка"], "duration_days": 2, "fever": True, "allergies": [],
        "diagnosis": "вирусна инфекција", "therapy": "парацетамол 500 mg",
        "medications": [{"name": "парацетамол", "dose": 500, "unit": "mg"}]}
FULL_T = T.replace("два дена.", "два дена. Температура 38,2 степени.").replace(
    "500 милиграми.", "500 милиграми три пати дневно. Контрола за пет дена.")
FULL = {**THIN, "temperature_c": 38.2, "follow_up_days": 5,
        "medications": [{"name": "парацетамол", "dose": 500, "unit": "mg", "frequency": "три пати дневно"}]}


def required(transcript, report):
    facts = client.post("/verify", json={"transcript": transcript, "report": report}).json()["facts"]
    return sorted(f["field"] for f in facts if f["status"] == "MISSING" and "задолжително" in (f["reason"] or ""))


def export(transcript, report, acknowledged=()):
    return client.post("/export", json={"transcript": transcript, "report": report, "facts": [],
                                        "doctor": "д-р Тест", "acknowledged": list(acknowledged)})


def test_thin_report_lists_what_is_missing_and_cannot_be_ticked():
    assert required(T, THIN) == ["medications[0].frequency", "recommendations", "temperature_c"]
    r = export(T, THIN, ["medications[0].frequency", "recommendations", "temperature_c"])
    assert r.status_code == 409 and "temperature_c" in r.json()["detail"]


def test_complete_dictation_passes():
    assert required(FULL_T, FULL) == []
    assert export(FULL_T, FULL).status_code == 200


def test_no_diagnosis_and_no_measurement_are_required():
    t = FULL_T.replace(" Дијагноза вирусна инфекција.", "").replace(" Температура 38,2 степени.", "")
    report = {k: v for k, v in FULL.items() if k not in ("diagnosis", "temperature_c", "fever")}
    assert required(t, report) == ["diagnosis", "measurements"]


def test_values_the_doctor_adds_are_ticked_one_by_one():
    added = {**THIN, "temperature_c": 38.0, "follow_up_days": 7,
             "medications": [{"name": "парацетамол", "dose": 500, "unit": "mg", "frequency": "по потреба"}]}
    assert required(T, added) == []
    facts = client.post("/verify", json={"transcript": T, "report": added}).json()["facts"]
    doubts = [f["field"] for f in facts if f["status"] != "SUPPORTED"]
    assert export(T, added).status_code == 409
    assert export(T, added, doubts).status_code == 200
