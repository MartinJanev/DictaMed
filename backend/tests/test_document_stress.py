# OWNER: Member 1 (Lamp). Stress: OCR noise, document layouts, grammar variants, patient identity,
# and contradictions between a prior document and the dictation. Offline: OCR is monkeypatched.
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import document as dm

client = TestClient(app)
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


@pytest.fixture(autouse=True)
def fresh_limit():
    dm.LIMIT.reset()


def secs(text):
    return dm.sections(dm.mask(text))


def kinds(text):
    return {(s.kind, t) for s in secs(text) for t in s.terms}


def danger(text, report):
    return [w.message for w in dm.warnings(secs(text), report) if w.level == "danger"]


# --- OCR noise and layouts (seen live: PaddleOCR read „Дијагноза“ as „Дијаrнoза“) ---

def test_heading_with_latin_lookalike_letters():
    assert ("diagnoses", "J18.1") in kinds("Дијаrнoза: Pneumonia lobaris dextra (J18.1)")


def test_heading_with_an_extra_ocr_letter():
    # Seen live on a page rotated by 90°: „Дијаrнoзаa:“.
    assert ("diagnoses", "J18.1") in kinds("Дијаrнoзаa: Pneumonia lobaris dextra (J18.1)")


def test_heading_with_latin_h_for_n():
    # Seen live at 150 dpi: „Дијarhoзa:“ (the code lost its letter: „(18.1)“).
    assert [x.kind for x in secs("Дијarhoзa: Pneumonia lobaris dextra (18.1)")] == ["diagnoses"]


def test_latin_lookalikes_do_not_touch_the_body():
    s = secs("Дијаrнoза: Pneumonia lobaris dextra (J18.1)")[0]
    assert s.text == "Pneumonia lobaris dextra (J18.1)"


def test_unknown_heading_ends_the_section():
    text = ("Алергии: без познати алергии на лекови\n"
            "Тек на лекувањето: примен со температура 39,2 C.\n"
            "Добиваше цефтриаксон 2 g интравенски 7 дена.")
    assert [s.text for s in secs(text) if s.kind == "allergies"] == ["без познати алергии на лекови"]


def test_drug_after_unknown_heading_is_no_allergen():
    text = ("Алергии: без познати алергии на лекови\n"
            "Тек на лекувањето: примен со температура.\n"
            "Добиваше цефтриаксон 2 g интравенски 7 дена.")
    assert not danger(text, {"medications": [{"name": "цефтриаксон"}]})


def test_signature_line_is_not_a_recommendation():
    text = "Препорака: ЕКГ, контрола по 2 недели.\nПотпис и факсимил:\n(демо, без потпис)"
    assert [s.text for s in secs(text) if s.kind == "recommendations"] == ["ЕКГ, контрола по 2 недели."]


def test_heading_in_a_markdown_table_row():
    # dots.mocr returns tables as Markdown: „| Алергии | пеницилин |“
    assert ("allergies", "пеницилин") in kinds("| Алергии | пеницилин |")


def test_uppercase_heading():
    assert ("allergies", "пеницилин") in kinds("АЛЕРГИИ: ПЕНИЦИЛИН")


# --- Grammar variants of drug names (case endings, class members, Latin script) ---

@pytest.mark.parametrize("allergy", ["пеницилин", "Пеницилин", "пеницилинот", "пеницилини",
                                     "алергија на пеницилин"])
def test_dictated_allergy_forms(allergy):
    assert danger("Терапија: амоксицилин 1 g на 8 часа.", {"allergies": [allergy]})


@pytest.mark.parametrize("drug", ["амоксиклав", "ампицилин"])
def test_penicillin_class_members_in_the_report(drug):
    assert danger("Алергии: пеницилин", {"medications": [{"name": drug}]})


@pytest.mark.parametrize("line", ["Терапија: Amoxicillin 1 g на 8 часа.", "Терапија: AMOXICILLIN 1g"])
def test_latin_drug_name_in_the_document(line):
    assert danger(line, {"allergies": ["пеницилин"]})


def test_latin_allergen_in_the_document():
    assert danger("Алергии: Penicillin", {"medications": [{"name": "амоксицилин"}]})


# --- Negation inside the document's allergy line ---

@pytest.mark.parametrize("line", ["Алергии: негира алергија на пеницилин",
                                  "Алергии: нема алергија на пеницилин",
                                  "Алергии: без алергија на пеницилин"])
def test_negated_allergen_is_not_an_allergy(line):
    assert not danger(line, {"allergies": [], "medications": [{"name": "амоксицилин"}]})


def test_negation_in_another_clause_keeps_the_allergen():
    # Safety direction: a later „нема други“ must not erase the listed allergen.
    assert danger("Алергии: пеницилин, нема други алергии", {"medications": [{"name": "амоксицилин"}]})


# --- Dose contradiction: same drug, different dose (info: a change may be intended) ---

def test_dose_differs_between_document_and_dictation():
    w = dm.warnings(secs("Терапија: бисопролол 5 mg еднаш дневно"),
                    {"medications": [{"name": "бисопролол", "dose": 10, "unit": "mg"}]})
    assert any("бисопролол" in x.message and "5" in x.message and "10" in x.message for x in w)


def test_same_dose_even_with_ocr_noise_in_the_unit():
    # Seen live: „5 mg“ read as „5 тд“.
    w = dm.warnings(secs("Терапија: бисопролол 5 тд еднаш дневно, аторвастатин 20 тд навечер"),
                    {"medications": [{"name": "бисопролол", "dose": 5.0}, {"name": "аторвастатин", "dose": 20}]})
    assert not [x for x in w if "доза" in x.message.lower()]


# --- Patient identity: the document may belong to another patient ---

def upload(monkeypatch, text, **data):
    monkeypatch.setitem(dm.OCR, "paddleocr-v8", lambda d, m: text)
    return client.post("/document", files={"file": ("d.png", PNG, "image/png")}, data=data).json()


def test_document_of_another_patient(monkeypatch):
    d = upload(monkeypatch, "Пациент: Ана Стојанова\nАлергии: аспирин", patient="Марко Петровски")
    assert d["patient_match"] is False
    assert "Стојанова" not in str(d) and "Петровски" not in str(d)


@pytest.mark.parametrize("name", ["Ана Стојанова", "Стојанова Ана", "АНА СТОЈАНОВА", "ана стојанова"])
def test_document_of_the_same_patient(monkeypatch, name):
    d = upload(monkeypatch, "Пациент:\nАна Стојанова\nАлергии: аспирин", patient=name)
    assert d["patient_match"] is True


def test_same_patient_written_in_latin(monkeypatch):
    assert upload(monkeypatch, "Pacient: Ana Stojanova", patient="Ана Стојанова")["patient_match"] is True


def test_no_patient_given_or_named(monkeypatch):
    assert upload(monkeypatch, "Алергии: аспирин")["patient_match"] is None
    assert upload(monkeypatch, "Алергии: аспирин", patient="Ана Стојанова")["patient_match"] is None


def test_uppercase_patient_name_is_masked():
    masked = dm.mask("ПАЦИЕНТ: АНА СТОЈАНОВА\nЕМБГ: 1507985455019")
    assert "СТОЈАНОВА" not in masked and "1507985455019" not in masked


# --- Dictation grammar (rules fallback, used when Qwen is unavailable): the other side of the comparison ---

@pytest.mark.parametrize("text,allergies", [
    ("Пациентот е алергичен на пеницилин.", ["пеницилин"]),
    ("Алергичен е на аспирин и пеницилин.", ["аспирин", "пеницилин"]),
    ("Алергична е на пеницилин.", ["пеницилин"]),
    ("Нема алергии.", []),
    ("Негира алергии.", []),
    ("Не е алергичен на лекови.", []),
    ("Не е алергична на лекови.", []),
    ("Пациентот има болка во градите.", None),
])
def test_dictated_allergy_grammar(text, allergies):
    from app.reporting.extraction import rules
    assert rules(text).allergies == allergies
