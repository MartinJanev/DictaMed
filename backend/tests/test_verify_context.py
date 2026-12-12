# OWNER: Member 3. The review's false-pass cases: the right sentence, the wrong context -> never green.
import pytest

from app.routers.verify import check

MET = {"name": "метформин", "dose": 500, "unit": "mg"}

# (transcript, report, the fact that must not be SUPPORTED)
FALSE_PASS = [
    ("Пациентот можеби има температура.", {"fever": True}, "fever"),
    ("Вчера сатурација 96%, денес сатурација 89%.", {"spo2": 96}, "spo2"),
    ("Сатурација не е 96%.", {"spo2": 96}, "spo2"),
    ("Мајката на пациентот има кашлица.", {"symptoms": ["кашлица"]}, "symptoms[0]"),
    ("Пневмонија е можна.", {"diagnosis": "пневмонија"}, "diagnosis"),
    ("Пациентот разговараше за пеницилин.", {"allergies": ["пеницилин"]}, "allergies[0]"),
    ("Претходно земал метформин 500 mg.", {"medications": [MET]}, "medications[0].name"),
    ("Бисопролол 5 mg еднаш дневно, метформин 500 mg двапати дневно.",
     {"medications": [{"name": "бисопролол", "dose": 5, "unit": "mg", "frequency": "двапати дневно"}]},
     "medications[0].frequency"),
    ("Препораката за контрола е откажана.", {"recommendations": ["контрола"]}, "recommendations[0]"),
]

CONTROLS = [
    ("Пациентот има температура.", {"fever": True}),
    ("Сатурација 96%.", {"spo2": 96}),
    ("Пациентот има кашлица.", {"symptoms": ["кашлица"]}),
    ("Дијагноза пневмонија.", {"diagnosis": "пневмонија"}),
    ("Алергија на пеницилин.", {"allergies": ["пеницилин"]}),
    ("Метформин 500 mg двапати дневно.", {"medications": [{**MET, "frequency": "двапати дневно"}]}),
    ("Бисопролол 5 mg еднаш дневно, метформин 500 mg двапати дневно.",
     {"medications": [{"name": "бисопролол", "dose": 5, "unit": "mg", "frequency": "еднаш дневно"}]}),
    ("Кашлица од вчера.", {"symptoms": ["кашлица"]}),
]


@pytest.mark.parametrize("transcript,report,field", FALSE_PASS)
def test_wrong_context_is_never_supported(transcript, report, field):
    facts = {f.field: f for f in check(transcript, report, False)[0]}
    assert field in facts and facts[field].status.value != "SUPPORTED", facts.get(field)


@pytest.mark.parametrize("transcript,report", CONTROLS)
def test_plain_statements_stay_supported(transcript, report):
    facts = [f for f in check(transcript, report, False)[0] if f.field.split("[")[0] in report]  # not MISSING of others
    assert facts and all(f.status.value == "SUPPORTED" for f in facts), [(f.field, f.status, f.reason) for f in facts]
