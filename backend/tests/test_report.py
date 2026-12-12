"""Member 2. The gateway is mocked even if a real key exists on the host."""

import json

import httpx
import pytest
from app.main import app
from app.reporting.contract import CONFIG, Draft, Medication, ReportResult
from app.reporting.extraction import normalize, rules, validate_draft
from app.reporting.privacy import MaskedText
from app.routers import report as endpoint
from app.samples import load_fixtures
from app.schema import Medication as TeamMedication
from app.schema import Report
from fastapi.testclient import TestClient
from openai import OpenAI
from pydantic import ValidationError
from scripts.error_injection import examples
from app.routers import verify as verify_router

client = TestClient(app)


@pytest.fixture(autouse=True)
def dictation_rules_only(monkeypatch):
    """These tests check the rules against the dictation; the report minimum has its own (test_required.py)."""
    monkeypatch.setattr(verify_router, "required_facts", lambda report, facts: [])


demo = [case for case in load_fixtures() if case["id"] in {"DM_001", "DM_002", "DM_003"}]
EMPTY = dict.fromkeys(Report.model_fields)


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    endpoint._live_limit.reset()
    monkeypatch.delenv("VEZILKA_API_KEY", raising=False)
    monkeypatch.setattr(endpoint.vezilka, "client", None)


def test_split_drug_keeps_original_evidence():
    text = "Терапија би сопролол 5 милиграми."
    data = request(text).json()
    assert data["source"] == "rules"
    assert data["report"]["medications"] == [
        {"name": "бисопролол", "dose": 5, "unit": "mg", "frequency": None}
    ]
    assert data["report"]["therapy"] == "би сопролол 5 mg"
    facts = client.post("/verify", json={"transcript": text, "report": data["report"]}).json()[
        "facts"
    ]
    assert any(f["field"] == "therapy" and f["status"] == "REVIEW_REQUIRED" for f in facts)
    assert rules("Не зема би сопролол.").medications is None
    assert rules("Зема би сопроло 5 mg.").medications is None
    assert rules("Алергија на би сопролол.").medications is None


def test_live_limit_per_ip(gateway):
    calls = gateway(*([{"entities": []}, EMPTY] * 6))
    for _ in range(5):
        assert request("Диктат.").status_code == 200
    blocked = request("Диктат.")
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) > 0
    assert len(calls) == 10
    assert (
        client.post(
            "/report", json={"transcript": "Диктат."}, headers={"X-Forwarded-For": "192.0.2.4"}
        ).status_code
        == 200
    )


@pytest.fixture
def gateway(monkeypatch):
    seen = []
    replies = []

    def handle(req):
        assert req.url.path == "/v1/chat/completions"
        seen.append(json.loads(req.content))
        result = replies.pop(0)
        if isinstance(result, Exception):
            raise result
        if isinstance(result, int):
            return httpx.Response(result, json={"error": {"message": "private gateway details"}})
        content = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        return httpx.Response(
            200,
            json={"choices": [{"index": 0, "message": {"role": "assistant", "content": content}}]},
        )

    def setup(*answers):
        replies.extend(answers)
        return seen

    with httpx.Client(transport=httpx.MockTransport(handle)) as transport:
        sdk = OpenAI(
            api_key="test-only", base_url="https://example.invalid/v1", http_client=transport
        )
        monkeypatch.setattr(endpoint.vezilka, "client", sdk)
        monkeypatch.setenv("VEZILKA_API_KEY", "test-only")
        yield setup


def request(text):
    return client.post("/report?include_meta=true", json={"transcript": text})


def test_team_contract():
    assert Draft.model_fields.keys() == Report.model_fields.keys()
    assert Medication.model_fields.keys() == TeamMedication.model_fields.keys()
    assert len(demo) == 3


@pytest.mark.parametrize("case", demo, ids=lambda case: case["id"])
def test_flat_response_compatible_with_verify(case, gateway):
    text, gold = case["reference_transcript"], case["gold_report"]
    calls = gateway({"entities": []}, gold)
    res = client.post("/report", json={"transcript": text})
    assert res.status_code == 200 and res.json() == gold
    assert res.headers["cache-control"] == "no-store"
    assert res.headers["x-report-source"] == "live" and res.headers["x-injected-error"] == "false"
    assert "x-report-fallback" not in res.headers
    assert [c["model"] for c in calls] == [CONFIG["ner_model"], CONFIG["report_model"]]
    assert calls[1]["temperature"] == 0 and not calls[1]["chat_template_kwargs"]["enable_thinking"]
    system = calls[1]["messages"][0]["content"]
    assert all(
        term in system
        for term in ("medications", "name", "dose", "unit", "frequency", "null", "[]", "false")
    )
    verified = client.post("/verify", json={"transcript": text, "report": res.json()})
    assert verified.status_code == 200 and verified.json()["facts"]


@pytest.mark.parametrize("case", examples(), ids=lambda case: case["id"])
def test_manual_development_references(case, gateway):
    text, gold = case["transcript"], case["gold_report"]
    assert rules(text).model_dump() == gold
    gateway({"entities": []}, gold)
    assert request(text).json() == {"source": "live", "injected_error": False, "report": gold}


@pytest.mark.parametrize("sid", ["DM_001", "DM_002", "DM_003"])
def test_sample_audio_to_verification_without_key(sid):
    sample = client.post("/transcribe", data={"sample_id": sid}).json()
    result = client.post("/report?include_meta=true", json=sample)
    assert result.status_code == 200 and result.json()["source"] in ("rules", "cached")
    response = client.post(
        "/verify", json={"transcript": sample["transcript"], "report": result.json()["report"]}
    )
    assert response.status_code == 200 and response.json()["facts"]


def test_mask_before_each_provider_and_normalize_before_qwen(gateway, caplog):
    text = "Пациентката Ана Тестова, ЕМБГ 0000000000000, од тестград. Сатурација деведесет и шест проценти."
    clean = MaskedText(text).apply_regex().checked_text()
    start = clean.index("PERSON_1")
    calls = gateway(
        {
            "entities": [
                {"text": "PERSON_1", "label": "person", "start": start, "end": start + 8},
                {"text": "тестград", "label": "location"},
            ]
        },
        {**EMPTY, "spo2": 96},
    )
    response = request(text)
    assert response.json()["source"] == "live"
    ner, report = (c["messages"][-1]["content"] for c in calls)
    assert ner == clean and "[PERSON_1]" in ner and "[ID_1]" in ner
    assert "тестград" not in report and "[LOC_1]" in report and "96 %" in report
    for value in ["Ана", "Тестова", "0000000000000"]:
        assert value not in ner + report + response.text + caplog.text


def test_mask_repeats_and_contacts():
    m = MaskedText(
        "Име Ана Тестова, Ана Тестова. Телефон +389 70 123 456. a@example.invalid. Има кашлица."
    )
    text = m.apply_regex().checked_text()
    assert text.count("[PERSON_1]") == 2 and "[PHONE_1]" in text and "[EMAIL_1]" in text
    assert "Ана" not in text and "123" not in text and "example" not in text


@pytest.mark.parametrize(
    "failure",
    [
        503,
        "not JSON",
        {},
        {"entities": None},
        {"entities": [], "error": "bad request"},
        {"entities": [], "success": False},
        {"entities": [{"text": "[PERSON_9]", "label": "person"}]},
        {"entities": [{}]},
        {"entities": [{"text": "отсутно", "label": "person"}]},
        {"entities": [{"text": "има", "label": "person", "start": 1, "end": 4}]},
    ],
)
def test_ner_failure_never_calls_generator(gateway, failure):
    calls = gateway(failure)
    text = demo[0]["reference_transcript"]
    result = request(text)
    assert result.status_code == 503 and len(calls) == 1
    assert calls[0]["model"] == CONFIG["ner_model"]
    assert all(value not in result.text for value in [text, "test-only", "private gateway details"])


@pytest.mark.parametrize("text", ["ЕМБГ 12345", "[PERSON_1] има треска.", "Телефон 12345678999"])
def test_local_masking_blocks_before_network(gateway, text):
    calls = gateway()
    assert request(text).status_code == 503 and calls == []


def test_local_failure_and_busy(gateway, monkeypatch):
    calls = gateway()
    with endpoint._team_queue:
        assert request("Има температура.").status_code == 429
    monkeypatch.setattr(MaskedText, "apply_regex", lambda self: 1 / 0)
    assert request("Има температура.").status_code == 503 and calls == []


@pytest.mark.parametrize("value", ["", "    ", "x" * (CONFIG["max_chars"] + 1)])
def test_reject_input(value, gateway):
    calls = gateway()
    assert request(value).status_code == 422 and calls == []


@pytest.mark.parametrize("source", ["live", "rules", "cached"])
@pytest.mark.parametrize("injected", [True, False])
def test_source_is_independent_of_injection(source, injected):
    result = ReportResult(
        report=Draft.model_validate(EMPTY), source=source, injected_error=injected
    )
    assert result.source == source and result.injected_error is injected
    with pytest.raises(ValidationError):
        ReportResult(report=result.report, source="injected", injected_error=True)


def test_exact_cached_input_only():
    fx = demo[0]
    assert request(fx["reference_transcript"]).json() == {
        "report": fx["gold_report"],
        "source": "cached",
        "injected_error": False,
        "fallback": "no_key",
    }
    new = request(fx["reference_transcript"].replace("96", "93")).json()
    assert new["source"] == "rules" and new["report"]["spo2"] == 93


def test_retry_once_then_cache(gateway):
    calls = gateway({"entities": []}, "invalid", "invalid")
    response = request(demo[0]["reference_transcript"])
    assert response.json()["source"] == "cached" and len(calls) == 3
    assert calls[1]["messages"][-1] == calls[2]["messages"][-1]


@pytest.mark.parametrize(
    "reply, reason",
    [
        (None, "no_key"),
        (httpx.ReadTimeout("private timeout details"), "timeout"),
        (503, "gateway_error"),
        ("invalid", "invalid_draft"),
    ],
)
def test_fallback_reason_is_a_content_free_code(gateway, monkeypatch, reply, reason):
    if reply is None:
        monkeypatch.delenv("VEZILKA_API_KEY")
    else:
        gateway({"entities": []}, reply, reply)
    text = "Пулс седумдесет и два удари во минута."
    flat = client.post("/report", json={"transcript": text})
    assert flat.headers["x-report-source"] == "rules"
    assert flat.headers["x-report-fallback"] == reason
    assert "fallback" not in flat.json() and flat.json()["pulse_bpm"] == 72


def test_failure_after_masking_returns_labelled_rules(gateway):
    calls = gateway({"entities": []}, 503)
    body = request("Пулс седумдесет и два удари во минута.").json()
    assert body["source"] == "rules" and body["report"]["pulse_bpm"] == 72 and len(calls) == 2


@pytest.mark.parametrize(
    "bad",
    [
        ["бисопролол"],
        [{"name": "бисопролол"}],
        [{"name": "бисопролол", "dose": "5", "unit": "mg", "frequency": None}],
        [{"name": "бисопролол", "dose": 5, "unit": None, "frequency": None}],
        [{"name": "бисопролол", "dose": 5, "unit": "mg", "frequency": None, "extra": "private"}],
    ],
)
def test_medication_retry_fenced_json(gateway, bad):
    fx = demo[1]
    gold = fx["gold_report"]
    fence = chr(96) * 3
    calls = gateway(
        {"entities": []},
        {**gold, "medications": bad},
        fence + "json\n" + json.dumps(gold) + "\n" + fence,
    )
    value = request(fx["reference_transcript"]).json()
    assert len(calls) == 3 and value["source"] == "live" and value["report"] == gold
    assert "private" not in str(calls[-1])


def test_unknown_vs_explicit_negatives_and_separate_doses():
    assert rules("Нема податок за температура. Нема алергија на пеницилин.").model_dump() == EMPTY
    r = rules("Нема симптоми. Без алергии. Не зема лекови. Нема температура. Нема препораки.")
    assert (
        r.symptoms == r.allergies == r.medications == r.recommendations == [] and r.fever is False
    )
    r = rules("Лекови: парацетамол 500 mg два пати дневно, ибупрофен.")
    assert [med.model_dump() for med in r.medications] == [
        {"name": "парацетамол", "dose": 500, "unit": "mg", "frequency": "2 пати дневно"},
        {"name": "ибупрофен", "dose": None, "unit": None, "frequency": None},
    ]
    assert rules("Температура 37,5 степени.").fever is None


def test_coordinated_denials_and_measurement():
    r = rules("Нема кашлица и замор. Нема главоболка и температура.")
    assert r.symptoms is None and r.fever is False
    assert rules("Нема кашлица, но има замор.").symptoms == ["замор"]
    assert rules("Има температура 37,5 степени.").fever is None
    assert rules("Има температура два дена.").fever is True


def test_reject_placeholder_including_unbracketed_tag():
    with pytest.raises(ValueError):
        validate_draft(json.dumps({**EMPTY, "symptoms": ["PERSON_1"]}), "Пациент [PERSON_1].")
    with pytest.raises(ValueError):
        validate_draft(json.dumps({**EMPTY, "recommendations": ["одмор [LOC_1]"]}), "Бара одмор.")


def test_normalize_and_separate_numeric_evidence():
    assert normalize("деведесет и шест проценти") == "96 %"
    assert normalize("Температура 30 и 8,5 степени.") == "Температура 38.5 степени."
    r = rules("Пулс 77 удари. Сатурација 90 и 6%. Крвен притисок 120 на 80. Контрола за 3 дена.")
    assert [
        r.pulse_bpm,
        r.spo2,
        r.bp_systolic,
        r.bp_diastolic,
        r.follow_up_days,
        r.duration_days,
    ] == [77, 96, 120, 80, 3, None]
    assert rules("Сатурација 96 mg. Пулс 76%.").spo2 is None


@pytest.mark.parametrize(
    "change",
    [
        {"pulse_bpm": True},
        {"extra": None},
        {"spo2": 101},
        {"fever": "false"},
        {"medications": ["аспирин"]},
    ],
)
def test_invalid_model_output(change):
    with pytest.raises(ValueError):
        validate_draft(json.dumps({**EMPTY, **change}), "Негира кашлица.")


def test_no_missing_or_duplicate_keys():
    with pytest.raises(ValueError):
        validate_draft("{}", "Има симптом.")
    with pytest.raises(ValueError):
        validate_draft('{"fever":true,' + json.dumps(EMPTY)[1:], "Текст.")


def test_masked_drug_is_not_a_live_result_or_replayed_to_qwen(gateway):
    medication = {"name": "[PERSON_2]", "dose": 40, "unit": "mg", "frequency": None}
    unsafe = {**EMPTY, "medications": [medication]}
    calls = gateway({"entities": []}, unsafe, unsafe)
    result = request("Пулс 71.").json()
    assert len(calls) == 3 and result["source"] == "rules"
    assert result["report"]["pulse_bpm"] == 71
    assert "PERSON_2" not in str(calls[-1]) + str(result)


def test_edit_rechecks_original_transcript_and_cached_export():
    from io import BytesIO

    from docx import Document

    sample = client.post("/transcribe", data={"sample_id": "DM_001"}).json()
    draft = client.post("/report", json=sample).json()
    for spo2, status in [(96, "SUPPORTED"), (98, "CONTRADICTED"), (96, "SUPPORTED")]:
        body = {"transcript": sample["transcript"], "report": {**draft, "spo2": spo2}}
        facts = client.post("/verify", json=body).json()["facts"]
        assert next(f["status"] for f in facts if f["field"] == "spo2") == status
        doc = client.post(
            "/export", json={**body, "doctor": "Демо", "facts": facts, "source": sample["source"]}
        )
        if spo2 == 98:
            assert doc.status_code == 409
        else:
            assert doc.status_code == 200
            assert any(
                "Извор: кеширан пример" in p.text for p in Document(BytesIO(doc.content)).paragraphs
            )


def test_draft_with_unrecognised_details_survives_without_retry(gateway, monkeypatch):
    text = "Контрола за 1 месец. Терапија нитрофурантоин 100 mg два пати дневно."
    med = {"name": "нитрофурантоин", "dose": 100, "unit": "mg", "frequency": "два пати дневно"}
    raw = {
        **EMPTY,
        "follow_up_days": 30,
        "medications": [med],
        "therapy": "нитрофурантоин 100 mg",
        "recommendations": [],
    }
    calls = gateway({"entities": []}, raw)
    monkeypatch.setattr(
        "app.reporting.extraction.rules", lambda _: pytest.fail("unexpected rules()")
    )
    response = request(text)
    assert len(calls) == 2
    assert response.headers["x-report-source"] == "live"
    assert response.json() == {
        "report": {**raw, "recommendations": None},
        "source": "live",
        "injected_error": False,
    }


@pytest.mark.parametrize(
    "text,change,field",
    [
        ("Сатурација 96%.", {"spo2": 98}, "spo2"),
        ("Негира кашлица.", {"symptoms": ["кашлица"]}, "symptoms[0]"),
        ("Пулс 75.", {"diagnosis": "измислена", "pulse_bpm": 75}, "diagnosis"),
        ("Пулс 75.", {"therapy": "измислена", "pulse_bpm": 75}, "therapy"),
        (
            "Терапија бисопролол 5 mg.",
            {"medications": [{"name": "бисопролол", "dose": 5, "unit": "ml", "frequency": None}]},
            "medications[0].dose",
        ),
    ],
)
def test_disagreement_reaches_verify_and_blocks_export(gateway, text, change, field):
    draft = {**EMPTY, **change}
    calls = gateway({"entities": []}, draft)
    response = request(text).json()
    assert response["source"] == "live" and response["report"] == draft and len(calls) == 2
    body = {"transcript": text, "report": response["report"]}
    facts = client.post("/verify", json=body).json()["facts"]
    assert any(f["field"] == field and f["status"] != "SUPPORTED" for f in facts)
    assert client.post("/export", json={**body, "facts": [], "doctor": "Демо"}).status_code == 409
