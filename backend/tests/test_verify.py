# OWNER: Member 3
import re

from fastapi.testclient import TestClient

from app.main import app
from app.routers.verify import flatten
from app.samples import load_fixtures
from app.schema import Report
import pytest
from app.routers import verify as verify_router

client = TestClient(app)


@pytest.fixture(autouse=True)
def dictation_rules_only(monkeypatch):
    """These tests check the rules against the dictation; the report minimum has its own (test_required.py)."""
    monkeypatch.setattr(verify_router, "required_facts", lambda report, facts: [])


FX = {fx["id"]: fx for fx in load_fixtures()}
VITALS = ("Пулс 80 удари во минута. Крвен притисок сто и дваесет на осумдесет. Температура 38,5 степени. "
          "Има 72 години. Контрола за седум дена.")
AMOX = "Амоксицилин 500 милиграми два пати дневно."


def post_verify(transcript, inject=False, **report):
    r = client.post("/verify", json={"transcript": transcript, "report": report, "inject_error": inject})
    assert r.status_code == 200
    return r.json()


def verify(transcript, inject=False, **report):
    return {f["field"]: f for f in post_verify(transcript, inject, **report)["facts"]}


def fixture(fx_id, inject=False, **changes):
    fx = FX[fx_id]
    return verify(fx["reference_transcript"], inject, **{**fx["gold_report"], **changes})


def status(facts, field):
    return facts[field]["status"]


def statuses(facts):
    return {f["status"] for f in facts.values()}


def test_flatten_keeps_explicit_empty_skips_none():
    assert flatten({"spo2": 96, "fever": None, "allergies": ["a", "b"], "symptoms": []}) == [
        ("spo2", 96), ("allergies[0]", "a"), ("allergies[1]", "b"), ("symptoms", []),
    ]


def test_verify_returns_fact_per_field():
    assert set(fixture("DM_001")) == {"symptoms[0]", "duration_days", "fever", "spo2", "allergies[0]"}


# --- done when: gold reports get only SUPPORTED (no false alarms) ---

def test_gold_reports_only_supported_with_evidence():
    for fx_id, fx in FX.items():
        for f in fixture(fx_id).values():
            assert f["status"] == "SUPPORTED", (fx_id, f)
            s, e = f["span"]
            assert fx["reference_transcript"][s:e] == f["evidence"]


# --- done when: every mutation gets its expected status (Error Injection table) ---

def test_mutation_changed_number():
    assert status(fixture("DM_001", spo2=98), "spo2") == "CONTRADICTED"


def test_mutation_changed_unit():
    med = {**FX["DM_003"]["gold_report"]["medications"][0], "unit": "g"}
    facts = fixture("DM_003", medications=[med], therapy="парацетамол 500 g")
    assert status(facts, "medications[0].dose") == "CONTRADICTED"
    assert status(facts, "therapy") == "CONTRADICTED"


def test_mutation_flipped_negation():
    assert status(fixture("DM_001", fever=True), "fever") == "CONTRADICTED"


def test_mutation_swapped_allergen():
    assert status(fixture("DM_001", allergies=["амоксицилин"]), "allergies[0]") == "CONTRADICTED"


def test_mutation_invented_diagnosis():
    assert status(fixture("DM_001", diagnosis="пневмонија"), "diagnosis") == "UNSUPPORTED"


def test_mutation_dropped_fact():
    assert status(fixture("DM_001", allergies=None), "allergies") == "MISSING"


# --- 1. numerical: keyword, number, unit; a bare number is not evidence ---

def test_vitals_supported():
    facts = verify(VITALS, pulse_bpm=80, bp_systolic=120, bp_diastolic=80, temperature_c=38.5, follow_up_days=7)
    assert statuses(facts) == {"SUPPORTED"}
    assert facts["bp_systolic"]["unit"] == "mmHg"


def test_vitals_contradicted():
    facts = verify(VITALS, pulse_bpm=90, bp_systolic=130, bp_diastolic=90, temperature_c=37, follow_up_days=10)
    assert statuses(facts) == {"CONTRADICTED"}


def test_number_without_parameter_is_not_evidence():
    assert status(verify("Има 72 години.", pulse_bpm=72), "pulse_bpm") == "UNSUPPORTED"


def test_keyword_without_unit_needs_review():
    # "Пулс 80" (number right after the keyword) is now evidence: test_value_right_after_keyword_needs_no_unit
    assert status(verify("Пулс ритмичен.", pulse_bpm=80), "pulse_bpm") == "REVIEW_REQUIRED"


def test_follow_up_is_not_duration():
    assert "duration_days" not in verify("Контрола за седум дена.")


def test_wrong_duration_and_dose_contradicted():
    assert status(fixture("DM_001", duration_days=7), "duration_days") == "CONTRADICTED"
    assert status(fixture("DM_002", therapy="бисопролол 50 mg"), "therapy") == "CONTRADICTED"


# --- medications: name (+ drug dictionary), dose with unit, frequency ---

def test_medication_supported():
    facts = verify(AMOX, medications=[{"name": "амоксицилин", "dose": 500, "unit": "mg", "frequency": "2 пати дневно"}])
    assert statuses(facts) == {"SUPPORTED"}


def test_medication_swapped_or_wrong_dose():
    assert status(verify(AMOX, medications=[{"name": "бисопролол"}]), "medications[0].name") == "CONTRADICTED"
    assert status(verify(AMOX, medications=[{"name": "амоксицилин", "dose": 250, "unit": "mg"}]),
                  "medications[0].dose") == "CONTRADICTED"


def test_medication_frequency_mismatch_needs_review():
    facts = verify(AMOX, medications=[{"name": "амоксицилин", "frequency": "3 пати дневно"}])
    assert status(facts, "medications[0].frequency") == "REVIEW_REQUIRED"


def test_medication_without_dose_missing():
    # DM_006 case: no dose in the report and none in the transcript either, so comparing can't catch it.
    facts = verify("Терапија амоксицилин.", therapy="амоксицилин", medications=[{"name": "амоксицилин"}])
    assert status(facts, "medications[0].name") == "SUPPORTED"
    f = facts["medications[0].dose"]
    assert (f["value"], f["status"], f["evidence"]) == (None, "MISSING", "Терапија амоксицилин")


def test_dictated_drug_not_reported_missing():
    assert status(verify(AMOX), "medications") == "MISSING"


# --- 2. RapidFuzz picks the sentence, a rule gives the status ---

def test_allergy_against_no_allergies_contradicted():
    assert status(fixture("DM_003", allergies=["пеницилин"]), "allergies[0]") == "CONTRADICTED"


def test_explicit_none_against_dictated_allergy_contradicted():
    assert status(fixture("DM_001", allergies=[]), "allergies") == "CONTRADICTED"


def test_negated_symptom_contradicted():
    assert status(verify("Нема кашлица.", symptoms=["кашлица"]), "symptoms[0]") == "CONTRADICTED"


def test_field_without_rule_needs_review():
    assert status(fixture("DM_001", medications=[]), "medications") == "REVIEW_REQUIRED"
    assert status(fixture("DM_001", recommendations=["одмор"]), "recommendations[0]") != "SUPPORTED"  # has a rule now


# --- 4. "Внеси грешка" returns source: injected ---

def test_inject_error_flips_spo2():
    body = post_verify(FX["DM_001"]["reference_transcript"], True, **FX["DM_001"]["gold_report"])
    f = {f["field"]: f for f in body["facts"]}["spo2"]
    assert body["source"] == "injected"
    assert (f["value"], f["status"]) == (98, "CONTRADICTED")
    assert "симулирана" in f["reason"]


def test_inject_error_flips_negation_when_no_spo2():
    assert status(fixture("DM_003", inject=True), "fever") == "CONTRADICTED"


def test_live_source_by_default():
    assert post_verify(FX["DM_001"]["reference_transcript"], **FX["DM_001"]["gold_report"])["source"] == "live"


# --- 3. /export re-verifies; done when: unconfirmed CONTRADICTED -> 409 ---

def export(source="live", acknowledged=(), **changes):
    fx = FX["DM_001"]
    return client.post("/export", json={
        "transcript": fx["reference_transcript"], "report": {**fx["gold_report"], **changes}, "source": source,
        "facts": [], "doctor": "д-р Тест", "acknowledged": list(acknowledged),
    })


def test_export_docx_with_stable_hash():
    r1, r2 = export(), export()
    assert r1.status_code == 200
    assert r1.content[:2] == b"PK"  # docx is a zip
    assert re.fullmatch(r"[0-9a-f]{64}", r1.headers["x-sha256"])
    assert r1.headers["x-sha256"] == r2.headers["x-sha256"]
    rid = r1.headers["x-report-id"]
    assert re.fullmatch(r"DM-\d{8}-[0-9a-f]{8}", rid) and rid.endswith(r1.headers["x-sha256"][:8])
    assert rid == r2.headers["x-report-id"]  # same approved data -> same report number


def test_export_unconfirmed_contradicted_409():
    r = export(spo2=98)  # the doctor's edit contradicts the dictated 96
    assert r.status_code == 409
    assert "spo2" in r.text


def test_contradiction_is_fixed_not_confirmed():
    r = export(spo2=98, acknowledged=["spo2"])  # a tick no longer covers a contradiction
    assert r.status_code == 409 and "Поправете" in r.json()["detail"]
    assert export(spo2=96).status_code == 200  # the doctor fixed the value


def test_whisper_mishearing_fixed_in_transcript_is_on_record():
    import io
    from docx import Document
    fx = FX["DM_001"]
    heard = fx["reference_transcript"].replace("96", "98")  # Whisper misheard; the report holds the right 96
    body = {"report": fx["gold_report"], "facts": [], "doctor": "д-р Тест", "acknowledged": []}
    assert client.post("/export", json={**body, "transcript": heard}).status_code == 409
    r = client.post("/export", json={**body, "transcript": fx["reference_transcript"], "transcript_original": heard})
    assert r.status_code == 200
    text = "\n".join(p.text for p in Document(io.BytesIO(r.content)).paragraphs)
    assert "рачно исправен" in text and "Сатурација 98" in text


def test_too_uncertain_draft_is_refused_even_when_confirmed():
    t = "Пациентот можеби има температура. Пулс 80. Можеби кашлица."
    report = {"fever": True, "pulse_bpm": 80, "symptoms": ["кашлица"]}  # 2 of 3 facts are doubts
    r = client.post("/export", json={"transcript": t, "report": report, "facts": [], "doctor": "д-р Тест",
                                     "acknowledged": ["fever", "symptoms[0]"]})
    assert r.status_code == 409 and "премногу несигурен" in r.json()["detail"]


def test_export_refuses_simulated_error():
    # The injected value lives only in the facts; a DOCX would show 96 in the report and 98 in the annex.
    r = export(source="injected", acknowledged=["spo2"])
    assert r.status_code == 409 and "Симулираната" in r.json()["detail"]


# --- real VEZILKA Whisper output (samples/cache): mixed numbers and split drug names ---

def test_whisper_mixed_number_is_supported():
    # Whisper MK wrote "90 и 6%" for 96% in the DM_001 demo sample
    assert status(verify("Сатурација 90 и 6%.", spo2=96), "spo2") == "SUPPORTED"
    assert status(verify("Сатурација 90 и 6%.", spo2=98), "spo2") == "CONTRADICTED"
    assert status(verify("Температура 30 и 8,5 степени.", temperature_c=38.5), "temperature_c") == "SUPPORTED"


def test_split_drug_name_needs_review():
    # Whisper MK wrote "би сопролол" for бисопролол in the DM_002 demo sample
    facts = verify("Терапија би сопролол 5 милиграми.", therapy="би сопролол 5 mg")
    assert status(facts, "therapy") == "REVIEW_REQUIRED"
    assert "бисопролол" in facts["therapy"]["reason"]
    assert status(facts, "medications") == "MISSING"
    assert "не е препознаен" in facts["medications"]["reason"]


def test_known_drug_is_not_suspect():
    assert status(verify("Терапија бисопролол 5 милиграми.", therapy="бисопролол 5 mg"), "therapy") == "SUPPORTED"
    assert status(verify(AMOX, therapy="амоксицилин 500 mg два пати дневно"), "therapy") == "SUPPORTED"


def test_cached_demo_samples_end_to_end():
    """/transcribe cached output -> /verify with the gold report: nothing may be falsely flagged."""
    for fx_id in ("DM_001", "DM_003"):
        t = client.post("/transcribe", data={"sample_id": fx_id}).json()["transcript"]
        facts = verify(t, **FX[fx_id]["gold_report"])
        bad = {k: f["status"] for k, f in facts.items() if f["status"] in ("CONTRADICTED", "UNSUPPORTED")}
        assert not bad, (fx_id, bad)


# Review findings: each was SUPPORTED and exported without the doctor's confirmation.
def export_report(transcript, report):
    facts = post_verify(transcript, **report)["facts"]
    return client.post("/export", json={"transcript": transcript, "report": report, "facts": facts,
                                         "doctor": "д-р Тест", "acknowledged": []})


TWO_DRUGS = "Терапија парацетамол 500 милиграми и ибупрофен 200 милиграми."
SWAPPED = {"medications": [{"name": "парацетамол", "dose": 200, "unit": "mg"},
                           {"name": "ибупрофен", "dose": 500, "unit": "mg"}]}


def test_dose_belongs_to_its_own_drug():
    facts = verify(TWO_DRUGS, **SWAPPED)
    assert status(facts, "medications[0].dose") == status(facts, "medications[1].dose") == "CONTRADICTED"
    assert "500" in facts["medications[0].dose"]["reason"]  # paracetamol was dictated with 500
    assert export_report(TWO_DRUGS, SWAPPED).status_code == 409


def test_dose_two_drugs_in_order_supported():
    ok = {"medications": [{"name": "парацетамол", "dose": 500, "unit": "mg"},
                          {"name": "ибупрофен", "dose": 200, "unit": "mg"}]}
    facts = verify(TWO_DRUGS, **ok)
    assert status(facts, "medications[0].dose") == status(facts, "medications[1].dose") == "SUPPORTED"


def test_negated_specific_allergy_is_not_no_allergies():
    t = "Нема алергија на пеницилин."
    assert status(verify(t, allergies=[]), "allergies") == "REVIEW_REQUIRED"
    assert export_report(t, {"allergies": []}).status_code == 409
    assert status(verify("Без алергии.", allergies=[]), "allergies") == "SUPPORTED"


def test_measured_temperature_is_not_a_fever_statement():
    t = "Температура 37,5 степени."
    facts = verify(t, fever=True, temperature_c=37.5)
    assert status(facts, "fever") == "REVIEW_REQUIRED"
    assert status(facts, "temperature_c") == "SUPPORTED"  # the number itself is still checked
    assert status(verify("Температура 36,6 степени.", fever=False), "fever") == "REVIEW_REQUIRED"
    assert export_report(t, {"fever": True, "temperature_c": 37.5}).status_code == 409
    assert status(verify("Има треска, температура 39 степени.", fever=True), "fever") == "SUPPORTED"


def test_negated_drug_is_not_therapy():
    t = "Не му дадов амоксицилин 500 милиграми."
    med = {"medications": [{"name": "амоксицилин", "dose": 500, "unit": "mg"}]}
    assert status(verify(t, **med), "medications[0].name") == "CONTRADICTED"
    assert status(verify(t, therapy="амоксицилин 500 mg"), "therapy") == "CONTRADICTED"
    assert export_report(t, med).status_code == 409
    assert status(verify(AMOX, **med), "medications[0].name") == "SUPPORTED"


# Clinical plausibility: illustrative rules, not clinically validated. Flag for review, never fix.
def test_impossible_values_need_review():
    assert status(verify("Сатурација 101 процент.", spo2=101), "spo2") == "REVIEW_REQUIRED"
    assert export_report("Сатурација 101 процент.", {"spo2": 101}).status_code == 409
    assert status(verify("Температура 45 степени.", temperature_c=45), "temperature_c") == "REVIEW_REQUIRED"
    facts = verify("Крвен притисок 80 на 120.", bp_systolic=80, bp_diastolic=120)
    assert status(facts, "bp_systolic") == "REVIEW_REQUIRED"


def test_penicillin_allergy_with_amoxicillin_needs_review():
    t = "Алергичен е на пеницилин. " + AMOX
    report = {"allergies": ["пеницилин"], "medications": [{"name": "амоксицилин", "dose": 500, "unit": "mg",
                                                           "frequency": "два пати дневно"}]}
    facts = verify(t, **report)
    assert status(facts, "medications[0].name") == "REVIEW_REQUIRED"
    assert "пеницилин" in facts["medications[0].name"]["reason"]
    assert export_report(t, report).status_code == 409


# Found by the one held-out run (scripts/holdout_eval.py, tag rules-freeze); fixed after it.
def test_afebrile_means_no_fever():
    assert status(verify("Афебрилна.", fever=False), "fever") == "SUPPORTED"
    assert status(verify("Афебрилна.", fever=True), "fever") == "CONTRADICTED"


def test_value_right_after_keyword_needs_no_unit():
    assert status(verify("Сатурација 94 проценти, пулс 96.", pulse_bpm=96), "pulse_bpm") == "SUPPORTED"
    assert status(verify("Пулс 96.", pulse_bpm=98), "pulse_bpm") == "CONTRADICTED"
    assert status(verify("Температура 37,2.", temperature_c=37.2), "temperature_c") == "SUPPORTED"
    assert status(verify("Температура 37,2.", fever=True), "fever") == "REVIEW_REQUIRED"  # a reading
    assert status(verify("Пулс 96.", spo2=94), "pulse_bpm") == "MISSING"
    # Whisper's "39,4 дена" is still not a temperature reading (the duration was swallowed)
    assert status(verify("Температура 39,4 дена.", temperature_c=39.4), "temperature_c") == "REVIEW_REQUIRED"


def test_weeks_and_months_are_days():
    assert status(verify("Контрола за 1 месец.", follow_up_days=30), "follow_up_days") == "SUPPORTED"
    assert status(verify("Контрола за 6 недели.", follow_up_days=42), "follow_up_days") == "SUPPORTED"
    assert status(verify("Кашлица една недела.", duration_days=7), "duration_days") == "SUPPORTED"
    assert status(verify("Контрола за 2 месеци.", follow_up_days=30), "follow_up_days") == "CONTRADICTED"


def test_dictated_symptom_left_out_is_missing():  # Marija's case: "Има кашлица." + {} exported with 200
    assert export_report("Има кашлица.", {}).status_code == 409
    facts = verify("Има кашлица. Дијагноза бронхитис.", diagnosis="бронхитис")
    assert status(facts, "symptoms") == "MISSING"
    assert "symptoms" not in verify("Нема кашлица. Дијагноза бронхитис.", diagnosis="бронхитис")


def test_empty_report_is_never_exported():
    assert export_report("Добар ден.", {}).status_code == 409


def test_question_is_never_evidence():  # a check-up conversation: the question is not the answer
    assert status(verify("Дали имате температура?", fever=True), "fever") != "SUPPORTED"
    assert status(verify("Дали имате температура? Нема температура.", fever=False), "fever") == "SUPPORTED"
    assert status(verify("Дали ве боли главата?", symptoms=["главоболка"]), "symptoms[0]") != "SUPPORTED"
    assert status(verify("Дали е сатурацијата 96 проценти?", spo2=96), "spo2") != "SUPPORTED"
    assert status(verify("Дали имате температура.", fever=True), "fever") != "SUPPORTED"  # Whisper dropped the „?“


def test_question_still_marks_a_topic_as_missing():  # „Дали имате алергии? Да, на пеницилин.“ + no allergies
    assert status(verify("Дали имате алергии? Да, на пеницилин."), "allergies") == "MISSING"


def test_recommendation_is_checked_against_the_transcript():
    t = "Препорачувам КТ на мозок и упат кај невролог."
    assert status(verify(t, recommendations=["КТ на мозок"]), "recommendations[0]") == "SUPPORTED"
    assert status(verify(t, recommendations=["хоспитализација"]), "recommendations[0]") != "SUPPORTED"


def test_since_yesterday_is_one_day():
    assert status(verify("Повраќање од вчера.", duration_days=1), "duration_days") == "SUPPORTED"
    assert status(verify("Повраќање од вчера.", duration_days=3), "duration_days") != "SUPPORTED"


def test_held_out_drugs_are_known():
    facts = verify("Терапија фуросемид 40 милиграми.", medications=[{"name": "фуросемид", "dose": 40, "unit": "mg"}])
    assert status(facts, "medications[0].name") == status(facts, "medications[0].dose") == "SUPPORTED"


def test_latin_terms_are_understood():  # L2/L3: eval/latin/, scripts.latin_eval
    t = "Се жали на кашлица 5 дена, sine febre. Терапија tbl. acetylcysteine 600 милиграми per os."
    assert status(verify(t, fever=False), "fever") == "SUPPORTED"
    assert status(verify(t, fever=True), "fever") == "CONTRADICTED"  # Latin negation never slips through
    meds = verify(t, medications=[{"name": "ацетилцистеин", "dose": 600, "unit": "mg"}])
    assert status(meds, "medications[0].name") == status(meds, "medications[0].dose") == "SUPPORTED"  # "tbl." no split
    assert status(verify("Дијагноза bronchitis acuta.", diagnosis="акутен бронхитис"), "diagnosis") == "SUPPORTED"


def test_no_drug_allergies_is_no_allergies():
    assert status(verify("Без алергии на лекови.", allergies=[]), "allergies") == "SUPPORTED"
    assert status(verify("Нема алергија на пеницилин.", allergies=[]), "allergies") == "REVIEW_REQUIRED"


def test_misheard_drug_name_needs_review():  # Whisper "цевтриаксон", copied by Qwen, matches the transcript
    t = "Терапија цевтриаксон 2 грама интравенски."
    facts = verify(t, medications=[{"name": "цевтриаксон", "dose": 2, "unit": "g"}])
    assert status(facts, "medications[0].name") == "REVIEW_REQUIRED" and "цефтриаксон" in facts["medications[0].name"]["reason"]


def test_dictated_referral_left_out_is_missing():  # DM_015: Qwen dropped „се упатува на КТ на мозок и кај невролог“
    t = "Дијагноза засега не е поставена, се упатува на КТ на мозок и кај невролог."
    assert status(verify(t), "recommendations") == "MISSING"
    assert "recommendations" not in verify("Не е потребна хоспитализација.")


# --- data protection: no patient identifiers in the report that goes to the hospital record ---

def export_with(report_changes, acknowledged=()):
    fx = FX["DM_001"]
    return client.post("/export", json={
        "transcript": fx["reference_transcript"], "report": {**fx["gold_report"], **report_changes},
        "source": "live", "facts": [], "doctor": "д-р Тест", "acknowledged": list(acknowledged),
    })


def test_export_blocks_identifiers_in_clinical_fields():
    r = export_with({"therapy": "азитромицин, ЕМБГ 0101980450012, тел. 070 123 456"}, acknowledged=["therapy"])
    assert r.status_code == 409  # "Потврдувам" does not override it: the doctor must remove the data
    assert "Лични податоци" in r.text and "therapy: ЕМБГ" in r.text and "therapy: телефон" in r.text


def test_export_blocks_leaked_masking_tag_and_patient_name():
    r = export_with({"symptoms": ["кашлица", "пациентот Марко Петров е слаб"],
                     "medications": [{"name": "[PERSON_2]", "dose": 20, "unit": "mg"}]},
                    acknowledged=["symptoms[1]", "medications[0]"])
    assert r.status_code == 409
    assert "symptoms[1]: име на пациент" in r.text and "[PERSON_2]" in r.text


def test_clinical_text_is_not_personal_data():
    from app.routers.verify import personal_data
    assert personal_data({"therapy": "Пантопразол 40 mg", "spo2": 96, "follow_up_days": 7,
                          "recommendations": ["контрола на 20.12.2026", "мирување 3 дена"]}) == []
    assert personal_data({"recommendations": ["упат до доктор Николов", "контрола кај д-р Петровски"]}) == []
    assert personal_data({"recommendations": ["кај д-р Петровски, пациентот Марко Петров"]}) == [
        "recommendations[0]: име на пациент"]
    for fx in FX.values():  # no gold report of DictaMed-MK is blocked
        assert personal_data(fx["gold_report"]) == [], fx["id"]


NEGATED = [("Не станува збор за пневмонија.", "diagnosis", "пневмонија"),
           ("Се исклучува пневмонија.", "diagnosis", "пневмонија"),
           ("Не се препорачува хоспитализација.", "recommendations", ["хоспитализација"]),
           ("Нема потреба од упат кај кардиолог.", "recommendations", ["упат кај кардиолог"])]


def test_negated_diagnosis_or_recommendation_is_never_supported():
    for t, field, value in NEGATED:
        facts = verify(t, **{field: value})
        assert status(facts, field if field == "diagnosis" else f"{field}[0]") == "CONTRADICTED", t


def test_left_out_referral_is_missing_even_with_other_recommendations():
    facts = verify("Се препорачува одмор и упат кај пулмолог.", recommendations=["одмор"])
    assert status(facts, "recommendations") == "MISSING" and "пулмолог" in facts["recommendations"]["reason"]
    assert "recommendations" not in verify("Се препорачува одмор и упат кај пулмолог.",
                                           recommendations=["одмор", "упат кај пулмолог"])


def test_one_flag_per_left_out_recommendation_sentence():  # two rules, one sentence: no duplicate field (React key)
    t = "Се препорачува одмор и упат кај пулмолог."
    fields = [f["field"] for f in client.post("/verify", json={"transcript": t, "report": {
        **dict.fromkeys(Report.model_fields), "recommendations": ["одмор"]}}).json()["facts"]]
    assert fields.count("recommendations") == 1


def test_docx_hides_patient_identifiers_in_transcript_and_evidence():
    from io import BytesIO

    from docx import Document
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    t = "Пациентот Марко Петровски, ЕМБГ 0101980450012, има болка во градите три дена."
    report = {**dict.fromkeys(Report.model_fields), "symptoms": ["болка во градите"], "duration_days": 3}
    facts = c.post("/verify", json={"transcript": t, "report": report}).json()["facts"]
    r = c.post("/export", json={"transcript": t, "report": report, "facts": facts, "source": "live", "doctor": "Демо"})
    assert r.status_code == 200
    doc = Document(BytesIO(r.content))
    text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(
        cell.text for table in doc.tables for row in table.rows for cell in row.cells)
    assert "0101980450012" not in text and "Петровски" not in text and "болка во градите" in text


def test_docx_has_the_patient_line_when_given():
    from io import BytesIO

    from docx import Document
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    t = "Пациентот има кашлица пет дена."
    report = {**dict.fromkeys(Report.model_fields), "symptoms": ["кашлица"], "duration_days": 5}
    facts = c.post("/verify", json={"transcript": t, "report": report}).json()["facts"]
    body = {"transcript": t, "report": report, "facts": facts, "source": "live", "doctor": "Демо"}
    with_name = c.post("/export", json={**body, "patient": "Марко Петровски"})
    assert with_name.status_code == 200
    assert any(p.text == "Пациент: Марко Петровски" for p in Document(BytesIO(with_name.content)).paragraphs)
    without = c.post("/export", json=body)
    assert without.status_code == 200
    assert not any(p.text.startswith("Пациент:") for p in Document(BytesIO(without.content)).paragraphs)


# Demo "Испушти факт": one dictated fact is dropped, the check must show it as MISSING, export stays blocked.
def test_omit_fact_shows_the_dropped_fact_as_missing():
    from app.samples import load_fixtures
    for fx in load_fixtures():
        r = client.post("/verify", json={"transcript": fx["reference_transcript"], "report": fx["gold_report"],
                                         "omit_fact": True}).json()
        assert r["source"] == "injected", fx["id"]
        assert any(f["status"] == "MISSING" and f["reason"].startswith("симулиран пропуст") for f in r["facts"]), fx["id"]


def test_omit_fact_off_changes_nothing():
    from app.samples import load_fixtures
    fx = load_fixtures()[0]
    body = {"transcript": fx["reference_transcript"], "report": fx["gold_report"]}
    assert client.post("/verify", json=body).json() == client.post("/verify", json={**body, "omit_fact": False}).json()
