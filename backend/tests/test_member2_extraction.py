"""Member 2: synthetic extraction examples independent of the team evaluation."""

import json

import pytest
from app.reporting.extraction import SYSTEM_PROMPT, rules, validate_draft


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Контрола за шест недели.", 42),
        ("Контрола со TSH за 6 недели.", 42),
        ("Контрола за еден месец.", 30),
        ("Контрола за 2 месеци.", 60),
        ("Контрола за 3 дена.", 3),
        ("Нема контрола за 2 недели.", None),
        ("Контрола за 2 недели. Контрола за 3 недели.", None),
        ("Зема парацетамол 2 недели.", None),
        ("Контрола за 1-2 месеци.", None),
        ("Контрола за 1,5 недели.", None),
    ],
)
def test_follow_up_is_not_duration(text, expected):
    draft = rules(text)
    assert draft.follow_up_days == expected
    assert draft.duration_days is None


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Температура 37,2.", 37.2),
        ("Температурата е 38.5 степени.", 38.5),
        ("Температура 39, 4 дена.", 39),
        ("Температура 39,4 дена.", None),
        ("Температура 40 mg.", None),
        ("Температура 37. Температура 39.", None),
    ],
)
def test_reading_is_not_fever(text, expected):
    draft = rules(text)
    assert draft.temperature_c == expected
    assert draft.fever is None


def test_cyrillic_names_keep_evidence_and_units():
    text = "Дијагноза bronchitis. Терапија Bisoprolol 5 mg."
    draft = rules(text)
    assert draft.diagnosis == "бронхитис"
    assert draft.therapy == "бисопролол 5 mg"
    (med,) = draft.medications
    assert (med.name, med.dose, med.unit) == ("бисопролол", 5, "mg")
    assert validate_draft(draft.model_dump_json(), text) == draft
    raw = draft.model_dump()
    raw["medications"][0]["name"] = "Bisoprolol"
    raw["therapy"] = "Bisoprolol 5 mg"
    raw["diagnosis"] = "bronchitis"
    assert validate_draft(json.dumps(raw), text) == draft
    raw["medications"][0]["name"] = "metoprolol"
    assert validate_draft(json.dumps(raw), text).medications[0].name == "метопролол"
    assert "македонска кирилица" in SYSTEM_PROMPT
    assert "латиница" in SYSTEM_PROMPT


def test_no_fuzzy_or_implied_diagnosis():
    assert rules("Не зема metformin.").medications is None
    assert rules("Зема metforminx.").medications is None
    assert rules("Зема metformin.").diagnosis is None
    assert rules("Се споменува Pseudomonas aeruginosa.").diagnosis is None
    assert rules("Не е дијагноза bronchitis.").diagnosis is None


@pytest.mark.parametrize(
    "text",
    [
        "Пулс 74.",
        "Нема алергија на пеницилин. Не зема аспирин.",
        "Дали нема температура? Без алергии?",
        "Температура 37,2.",
    ],
)
def test_silence_is_not_denial(text):
    raw = rules("Нема симптоми. Без алергии. Не зема лекови. Нема температура. Нема препораки.")
    assert validate_draft(raw.model_dump_json(), text) == rules("")


def test_explicit_absences_survive():
    text = "Нема симптоми. Без алергии. Не зема лекови. Нема температура. Нема препораки."
    raw = rules(text)
    assert validate_draft(raw.model_dump_json(), text) == raw
    assert validate_draft(raw.model_dump_json(), "Афебрилна.").fever is False


@pytest.mark.parametrize("field", ["name", "frequency"])
def test_nested_mask_or_duplicate_rejected(field):
    raw = rules("Зема бисопролол 5 mg.").model_dump()
    raw["medications"][0][field] = "текст [PERSON_2]"
    with pytest.raises(ValueError):
        validate_draft(json.dumps(raw), "Текст.")
    original = rules("Зема бисопролол 5 mg.").model_dump_json()
    with pytest.raises(ValueError):
        validate_draft(original.replace('"name":', '"name":"x","name":'), "Текст.")
