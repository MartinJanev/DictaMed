"""Member 2, P0. Medical-aware masking and safe rules fallback, on synthetic sentences that are NOT the
demo fixtures. Categories follow the V2 plan: A medical entities, B privacy, metamorphic, fallback, infra."""

import pytest
from app.main import app
from app.reporting import terminology
from app.reporting.privacy import MaskedText
from app.routers import report as endpoint
from fastapi.testclient import TestClient

client = TestClient(app)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    endpoint._live_limit.reset()
    monkeypatch.delenv("VEZILKA_API_KEY", raising=False)
    monkeypatch.setattr(endpoint.vezilka, "client", None)


def masked(text, entities=()):
    m = MaskedText(text).apply_regex()
    if entities:
        m.apply_entities([{"label": label, "text": value} for label, value in entities])
    return m.checked_text()


# A. Medical entities stay visible to the generator ---------------------------------------------------

@pytest.mark.parametrize("text, term", [
    ("Терапија Пантопразол 40 милиграми наутро.", "Пантопразол"),          # known drug, sentence start
    ("Ординирано Есомепразол еднаш дневно.", "Есомепразол"),               # unseen drug, INN stem
    ("Продолжува Ксарелто 20 мг навечер.", "Ксарелто"),                    # brand name, dose context only
    ("Изолиран Хеликобактер пилори во биопсијата.", "Хеликобактер"),       # microorganism
    ("Започната Цефуроксим терапија.", "Цефуроксим"),                       # cephalosporin prefix
    ("Се исклучува Синдром на Кушинг засега.", "Кушинг"),                  # eponym in disease context
])
def test_medical_term_is_not_masked_as_a_person(text, term):
    assert term in masked(text)


def test_two_drugs_after_a_sentence_start_both_stay():
    out = masked("Терапија Кларитромицин и Амоксицилин седум дена.")
    assert "Кларитромицин" in out and "Амоксицилин" in out and "[PERSON" not in out


def test_gliner_person_on_a_drug_in_dose_context_is_not_masked():
    assert "Метформин" in masked("Зема Метформин 850 мг двапати дневно.", [("person", "Метформин")])


def test_gliner_role_word_is_not_an_identifier():
    assert masked("Пациентката има кашлица.", [("person", "Пациентката")]).startswith("Пациентката")


# B. Privacy never gets weaker --------------------------------------------------------------------------

@pytest.mark.parametrize("text, raw", [
    ("Марија Петровска дојде на преглед.", "Петровска"),
    ("Пациентката Ана Стојанова, ЕМБГ 0101990450006.", "Стојанова"),
    ("Ана Стојанова Пантопразол.", "Стојанова"),                 # surname next to a drug: whole run masked
    ("Стефан Николов Аторвастатин 20 мг.", "Николов"),          # even with dose context
    ("Живее на ул. Партизанска бр. 12, Скопје.", "Партизанска"),
    ("Телефон 070 123 456.", "070 123 456"),
])
def test_identifiers_are_still_masked(text, raw):
    assert raw not in masked(text)


def test_drug_inside_a_surname_run_is_not_unmasked():
    out = masked("Ана Стојанова Пантопразол.")
    assert "Пантопразол" not in out  # ambiguous: stays masked, the doctor reviews it


def test_gliner_surname_shaped_entity_stays_masked_even_with_dose():
    assert "Петковски" not in masked("Терапија 20 мг. Петковски.", [("person", "Петковски")])


def test_terminology_rules_are_one_sided():
    assert terminology.is_medical("Пантопразол") and not terminology.is_medical("Петровска", after=" 20 мг")
    assert terminology.is_role_only("Лекар д-р") and not terminology.is_role_only("д-р Илиевски")


# Metamorphic: capitalisation does not change what the generator may see ------------------------------

@pytest.mark.parametrize("drug", ["пантопразол", "Пантопразол", "ПАНТОПРАЗОЛ"])
def test_capitalisation_of_a_drug_does_not_hide_it(drug):
    assert drug in masked(f"Терапија {drug} 40 мг.")


def test_four_weeks_and_28_days_give_the_same_follow_up():
    a = client.post("/report", json={"transcript": "Контрола за четири недели."}).json()
    b = client.post("/report", json={"transcript": "Контрола за 28 дена."}).json()
    assert a["follow_up_days"] == b["follow_up_days"] == 28


# Fallback: rules mode is labelled and does not lose sentences silently --------------------------------

TEXT = (
    "Пациент Дејан Спасовски, 47 години. Печење зад градната коска после јадење, 2 месеци. "
    "Терапија пантопразол 40 милиграми еднаш дневно. Семејна анамнеза за карцином на желудник кај таткото."
)


def test_rules_mode_lists_unrepresented_sentences_masked():
    r = client.post("/report?include_meta=true", json={"transcript": TEXT})
    body = r.json()
    assert r.headers["X-Report-Source"] == "rules"
    assert any("Семејна анамнеза" in s for s in body["unresolved"])
    assert r.headers["X-Report-Unresolved"] == str(len(body["unresolved"]))
    assert not any("Спасовски" in s for s in body["unresolved"])  # never a raw identifier
    assert not any("пантопразол" in s for s in body["unresolved"])  # represented sentences are not listed


def test_default_response_shape_is_unchanged():
    body = client.post("/report", json={"transcript": TEXT}).json()
    assert "unresolved" not in body and "medications" in body  # the 14 fields, as before


def test_live_result_has_no_unresolved(monkeypatch):
    monkeypatch.setenv("VEZILKA_API_KEY", "test")
    monkeypatch.setattr(endpoint, "_chat", lambda role, m: '{"entities": []}' if role == "ner" else "")
    monkeypatch.setattr(endpoint, "_generate", lambda text: endpoint.rules(text))
    body = client.post("/report?include_meta=true", json={"transcript": TEXT}).json()
    assert body["source"] == "live" and "unresolved" not in body


# Infra: a masking failure still stops the request before any model call -------------------------------

def test_masking_failure_never_reaches_the_generator(monkeypatch):
    monkeypatch.setenv("VEZILKA_API_KEY", "test")
    calls = []
    monkeypatch.setattr(endpoint, "_chat", lambda role, m: calls.append(role) or '{"entities": "bad"}')
    r = client.post("/report", json={"transcript": "Терапија Пантопразол 40 мг."})
    assert r.status_code == 503 and calls == ["ner"]
