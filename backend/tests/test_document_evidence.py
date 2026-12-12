# The previous document as a second witness: it never writes into the report, it only changes what the check says.
from fastapi.testclient import TestClient

from app.main import app
from app.routers.document import sections, sign

client = TestClient(app)
DOC = "Дијагнози: артериска хипертензија\nТерапија: амоксицилин 500 mg\nАлергии: нема"
T = ("Пациентот има главоболка два дена. Крвен притисок 160 на 95. Алергија на пеницилин. "
     "Терапија амлодипин 5 милиграми еднаш дневно. Контрола за седум дена.")
R = {"symptoms": ["главоболка"], "duration_days": 2, "bp_systolic": 160, "bp_diastolic": 95,
     "allergies": ["пеницилин"], "diagnosis": "артериска хипертензија", "therapy": "амлодипин 5 mg",
     "medications": [{"name": "амлодипин", "dose": 5, "unit": "mg", "frequency": "еднаш дневно"}],
     "follow_up_days": 7}


def doc(text=DOC, match=None, sig=None):
    secs = sections(text)
    return {"sections": [s.model_dump() for s in secs], "patient_match": match, "sig": sig or sign(secs, match)}


def facts(document):
    r = client.post("/verify", json={"transcript": T, "report": R, "document": document})
    return {f["field"]: f for f in r.json()["facts"]}


def export(document, acknowledged=()):
    return client.post("/export", json={"transcript": T, "report": R, "facts": [], "doctor": "д-р Тест",
                                        "acknowledged": list(acknowledged), "document": document})


def test_without_a_document_the_undictated_diagnosis_has_no_evidence():
    assert facts(None)["diagnosis"]["status"] == "UNSUPPORTED"


def test_the_document_names_it_so_it_is_checked_never_green():
    f = facts(doc())["diagnosis"]
    assert f["status"] == "REVIEW_REQUIRED" and "претходниот документ" in f["reason"] and "хипертензија" in f["evidence"]


def test_document_conflicts_block_the_export_until_ticked():
    got = facts(doc())
    assert got["allergies"]["status"] == "REVIEW_REQUIRED" and "претходен документ" in got["allergies"]["reason"]
    assert export(doc()).status_code == 409
    assert export(doc(), ["diagnosis", "allergies"]).status_code == 200


def test_a_document_about_another_patient_is_flagged():
    assert facts(doc(match=False))["document"]["status"] == "REVIEW_REQUIRED"


def test_a_forged_document_is_ignored():
    forged = doc(sig="0" * 64)
    assert facts(forged)["diagnosis"]["status"] == "UNSUPPORTED" and "document" not in facts(forged)


def test_the_upload_itself_returns_signed_sections_the_check_trusts(monkeypatch):
    # End to end without the gateway: OCR mocked, the real /document response goes straight back to /verify.
    from app.routers import document as dm
    monkeypatch.setitem(dm.OCR, "paddleocr-v8", lambda d, m: DOC)
    d = client.post("/document", files={"file": ("d.png", b"\x89PNG\r\n\x1a\n", "image/png")}).json()
    assert len(d["sig"]) == 64
    got = facts({"sections": d["sections"], "patient_match": d["patient_match"], "sig": d["sig"]})
    assert got["diagnosis"]["status"] == "REVIEW_REQUIRED" and got["allergies"]["status"] == "REVIEW_REQUIRED"


def test_docx_says_the_document_was_used():
    import io
    from docx import Document
    r = export(doc(), ["diagnosis", "allergies"])
    assert any(p.text == "Користен претходен документ за проверка." for p in Document(io.BytesIO(r.content)).paragraphs)
