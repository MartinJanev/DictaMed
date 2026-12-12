# Whisper mishears medical words; a near miss must never pass green or vanish silently. Flags only, never a fix.
from app.reporting.extraction import rules
from app.routers.verify import check, normalise


def status(transcript, report, field):
    return {f.field: f for f in check(transcript, report, False)[0]}[field]


def test_misheard_latin_is_still_read():
    assert "атријална фибрилација" in normalise("Дијагнозата е Феврилјацио атриорум.")
    assert "акутен бронхитис" in normalise("Дијагнозата е бронхитис акута.")


def test_misheard_allergen_is_flagged_not_green():
    f = status("Алергија на пиницелин.", {"allergies": ["пиницелин"]}, "allergies[0]")
    assert f.status.value == "REVIEW_REQUIRED" and "пеницилин" in f.reason


def test_misheard_symptom_is_flagged_and_not_lost():
    f = status("Болка во градите и палтации два дена.", {"symptoms": ["болка во градите", "палтации"]}, "symptoms[1]")
    assert f.status.value == "REVIEW_REQUIRED" and "палпитации" in f.reason
    # left out of the report: the misheard symptom is still noticed as dictated
    facts = {f.field: f for f in check("Болка во градите и палтации два дена.", {"symptoms": ["болка во градите"]}, False)[0]}
    assert facts["symptoms"].status.value == "MISSING"


def test_correct_words_stay_green():
    assert status("Алергија на пеницилин.", {"allergies": ["пеницилин"]}, "allergies[0]").status.value == "SUPPORTED"
    assert status("Има палпитации.", {"symptoms": ["палпитации"]}, "symptoms[0]").status.value == "SUPPORTED"
    assert status("Има кашлица.", {"symptoms": ["кашлица"]}, "symptoms[0]").status.value == "SUPPORTED"


def test_rules_read_the_diagnosis_after_dijagnozata_e():
    assert rules("Дијагнозата е акутен бронхитис.").diagnosis == "акутен бронхитис"
