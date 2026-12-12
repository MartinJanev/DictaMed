# OWNER: Member 1 (Lamp). Multimodal input: a prior medical document (discharge letter, referral, lab report).
"""POST /document          image/PDF -> OCR (VEZILKA paddleocr-v8, fallback dots.mocr) -> sections, masked.
   POST /document/check    document sections + the dictated report -> warnings for the doctor.

Rules of the slice:
- The document is a second, labelled source ("од документ"), never a dictation. Nothing from it is
  written into the report: the doctor reads it and decides. It does not change /verify statuses.
- Extraction is deterministic: a line belongs to a section by its heading ("Дијагноза:", "Алергии:"...).
  Every item is a verbatim OCR line, so text in the document cannot instruct anything (no LLM reads it).
- Patient identifiers (EMBG, phone, e-mail, address, "Пациент: Име Презиме") are masked before the
  text leaves the server. The image goes only to the OCR models on VEZILKA infrastructure.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ValidationError

from app.ratelimit import RateLimit
from app.reporting.privacy import MaskedText
from app.routers.verify import DRUGS, same_word
from app.schema import Fact, Status

router = APIRouter()

GATEWAY = "https://litellm.vezilka.ai/v1"
MAX_BYTES = 10 * 1024 * 1024
TYPES = {"image/png", "image/jpeg", "image/webp", "application/pdf"}
LIMIT = RateLimit(int(os.environ.get("DOCUMENTS_PER_MINUTE", 5)), 60)
ENGINES = ("paddleocr-v8", "dots.mocr")

# Section headings as doctors write them; a heading starts a line and ends with ":" (or a table "|").
SECTIONS = {
    "diagnoses": r"(?:дијагноз|диагноз)[а-ш]{0,2}|dg\.?|заклучок",
    "history": r"анамнеза|историја(?: на болести)?|медицинска историја|претходни болести|хронични болести",
    "allergies": r"алергии|алергија|алергиски",
    "medications": r"терапија|лекови|тековна терапија|препорачана терапија",
    "recommendations": r"препорак[аи]|совет",
}
HEADING = re.compile(r"^\s*(?P<head>" + "|".join(f"(?P<{k}>{v})" for k, v in SECTIONS.items()) + r")\s*[:|]\s*",
                     re.IGNORECASE)
# Any other short label („Тек на лекувањето:“, „Потпис и факсимил:“) ends the current section.
OTHER = re.compile(r"^[^\W\d_][^\d:|]{0,40}[:|]")
# OCR reads Cyrillic letters as Latin lookalikes („Дијаrнoза“); for heading matching only, same length.
LOOKALIKE = str.maketrans("aeopcxyrhkABEKMHOPCTXY", "аеорсхугнкАВЕКМНОРСТХУ")
NEGATION = re.compile(r"\b(?:без|нема|негира)\b")
PAST = re.compile(r"прекин|претходн|порано|стара\s+терапија")  # not what the patient takes now
# ponytail: letter-by-letter Latin -> Cyrillic, enough for drug and person names; not a full transliterator.
LATIN = [("sch", "ш"), ("ph", "ф"), ("th", "т"), ("ch", "х"), ("sh", "ш"), ("zh", "ж"), ("x", "кс"), ("qu", "кв")]
LETTERS = str.maketrans("abdefghijklmnopqrstuvwyz", "абдефгхијклмнопкрстуввиз")
ICD = re.compile(r"\(([A-ZА-Ш]\d{1,2}(?:\.\d+)?)\)")
# Allergy to a drug class covers its members (amoxicillin is a penicillin).
CLASSES = {"пеницилин": ["пеницилин", "амоксицилин", "ампицилин", "амоксиклав"]}
KNOWN = DRUGS + [m for ms in CLASSES.values() for m in ms if m not in DRUGS]


class Section(BaseModel):
    kind: str  # diagnoses | history | allergies | medications | recommendations
    text: str  # verbatim, masked OCR line: the evidence
    terms: list[str] = []  # known drugs named in it; ICD codes for diagnoses


class DocumentResult(BaseModel):
    text: str  # whole OCR text, identifiers masked
    engine: str
    sections: list[Section]
    patient_match: bool | None = None  # the dictated/typed patient named in the document; None: cannot tell
    sig: str = ""  # the server read this document: /verify and /export trust only signed sections


# Per process, memory only: nothing is stored, a restart just asks for a new upload.
_KEY = secrets.token_bytes(32)


def sign(secs: list[Section], patient_match: bool | None) -> str:
    payload = json.dumps([[s.model_dump() for s in secs], patient_match], ensure_ascii=False, sort_keys=True)
    return hmac.new(_KEY, payload.encode(), hashlib.sha256).hexdigest()


class DocumentContext(BaseModel):
    sections: list[Section]
    patient_match: bool | None = None
    sig: str


class CheckRequest(BaseModel):
    sections: list[Section]
    report: dict


class Warning(BaseModel):
    level: str  # "danger" | "info"
    message: str
    evidence: str  # the document line


def _ocr_paddle(data: bytes, mime: str) -> str:
    url = f"data:{mime};base64,{base64.b64encode(data).decode()}"
    doc = {"type": "document_url", "document_url": url} if mime == "application/pdf" \
        else {"type": "image_url", "image_url": url}
    r = httpx.post(f"{GATEWAY}/ocr", json={"model": "paddleocr-v8", "document": doc}, timeout=90,
                   headers={"Authorization": f"Bearer {os.environ.get('VEZILKA_API_KEY', 'missing')}"})
    r.raise_for_status()
    return "\n".join(p.get("markdown", "") for p in r.json().get("pages", [])).strip()


def _ocr_dots(data: bytes, mime: str) -> str:
    if mime == "application/pdf":
        raise ValueError("dots.mocr reads images only")
    from app import vezilka
    url = f"data:{mime};base64,{base64.b64encode(data).decode()}"
    r = vezilka.client.with_options(timeout=90, max_retries=0).chat.completions.create(
        model="dots.mocr", temperature=0, max_tokens=3000,
        messages=[{"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}},
                                               {"type": "text", "text": "Extract all text from this image."}]}])
    return (r.choices[0].message.content or "").strip()


OCR = {"paddleocr-v8": _ocr_paddle, "dots.mocr": _ocr_dots}


def mask(text: str) -> str:
    """Identifiers -> tags ([ID_1], [PERSON_1]...). Fails closed: unmaskable text is not returned."""
    try:
        return MaskedText(text).apply_regex().text
    except Exception:  # noqa: BLE001 - e.g. the document already contains a reserved tag
        raise HTTPException(422, "Документот не може безбедно да се маскира.") from None


def cyrillic(text: str) -> str:
    text = text.lower()
    for a, b in LATIN:
        text = text.replace(a, b)
    return re.sub(r"c(?=[eiy])", "ц", text).replace("c", "к").translate(LETTERS)


def words_of(text: str) -> list[str]:
    return re.findall(r"[а-шѓќѕјљњџ]+", cyrillic(text))


def drugs_in(text: str) -> list[str]:
    words = words_of(text)
    return [d for d in KNOWN if any(same_word(d, w) for w in words)]


def allergens_in(text: str) -> list[str]:
    """Drugs in an allergy line, except in a negated clause („негира алергија на пеницилин“)."""
    found = {d for c in re.split(r"[,;]", text) if not NEGATION.search(c.lower()) for d in drugs_in(c)}
    return [d for d in KNOWN if d in found]


def patient_match(text: str, patient: str) -> bool | None:
    """Every word of the patient's name in the raw document text; False only if the document names a patient."""
    names = [w for w in words_of(patient) if len(w) > 2]
    if not names:
        return None
    words = set(words_of(text))
    if all(n in words for n in names):  # exact: Стојанова is not Стојановски
        return True
    return False if "пациент" in words or "име" in words else None


def sections(text: str) -> list[Section]:
    """Lines under a known heading, verbatim. A heading's own line counts; the next lines continue it
    until another heading or another label („Тек на лекувањето:“)."""
    out, kind = [], None
    for raw in text.splitlines():
        line = raw.replace("**", "").strip().strip("#*|- ").strip()
        if not line:  # dots.mocr puts an empty line between every line: it does not end a section
            continue
        if m := HEADING.match(line.translate(LOOKALIKE)):
            kind = next(k for k in SECTIONS if m.group(k))
            body = line[m.end():].strip()
        elif OTHER.match(line):
            kind = None
            continue
        elif kind:
            body = line
        else:
            continue
        if body:
            terms = (ICD.findall(body) if kind == "diagnoses"
                     else allergens_in(body) if kind == "allergies" else drugs_in(body))
            out.append(Section(kind=kind, text=body, terms=terms))
    return out


@router.post("/document")
async def document(request: Request, file: UploadFile = File(...),
                   engine: str = Form("paddleocr-v8"), patient: str = Form("")) -> DocumentResult:
    mime = (file.content_type or "").split(";")[0]
    if mime not in TYPES:
        raise HTTPException(415, "Поддржани се слики (PNG, JPG, WEBP) и PDF.")
    LIMIT.check(request)
    data = await file.read(MAX_BYTES + 1)
    if not data:
        raise HTTPException(400, "Празен документ.")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Документот е поголем од 10 MB.")
    order = [engine, *[e for e in ENGINES if e != engine]] if engine in ENGINES else list(ENGINES)
    for name in order:  # the chosen engine first, the other one as a fallback
        try:
            text = await run_in_threadpool(OCR[name], data, mime)
        except Exception:  # noqa: BLE001 - gateway busy/down or unsupported type: try the next engine
            continue
        if text:
            masked = mask(text)
            secs, match = sections(masked), patient_match(text, patient[:120])
            return DocumentResult(text=masked, engine=name, sections=secs, patient_match=match, sig=sign(secs, match))
    raise HTTPException(502, "OCR не успеа. Обидете се повторно или со појасна слика.")


def _report_drugs(report: dict) -> list[tuple[str, str]]:
    """(drug, where) for every known drug the report prescribes."""
    found = [(d, f"medications[{i}]") for i, m in enumerate(report.get("medications") or [])
             for d in drugs_in(str((m or {}).get("name", "")))]
    return found + [(d, "therapy") for d in drugs_in(str(report.get("therapy") or ""))]


def warnings(secs: list[Section], report: dict) -> list[Warning]:
    out = []
    prescribed = _report_drugs(report)
    for s in (s for s in secs if s.kind == "allergies"):
        for allergen in s.terms:
            members = CLASSES.get(allergen, [allergen])
            for drug in dict.fromkeys(d for d, _ in prescribed if d in members):
                where = ", ".join(w for d, w in prescribed if d == drug)
                via = "" if drug == allergen else f" ({drug} е {allergen})"
                out.append(Warning(level="danger", evidence=s.text, message=(
                    f"Документот наведува алергија на {allergen}, а извештајот препишува {drug}{via}: {where}.")))
        if s.terms and report.get("allergies") == []:
            out.append(Warning(level="danger", evidence=s.text, message=(
                "Диктирано е „нема алергии“, а документот наведува: " + ", ".join(s.terms) + ".")))
    # The other direction: an allergy in the dictation, a drug of that class in the document's therapy.
    dictated_allergens = drugs_in(" ".join(str(a) for a in report.get("allergies") or []))
    for s in (s for s in secs if s.kind == "medications"):
        for allergen in dictated_allergens:
            members = CLASSES.get(allergen, [allergen])
            for drug in (d for d in s.terms if d in members):
                via = "" if drug == allergen else f" ({drug} е {allergen})"
                past = bool(PAST.search(s.text.lower()))  # a stopped course: the doctor checks, no red alarm
                out.append(Warning(level="info" if past else "danger", evidence=s.text, message=(
                    f"Диктирана е алергија на {allergen}, а документот наведува "
                    + ("претходна или прекината терапија" if past else "терапија") + f" {drug}{via}.")))
    none = next((s for s in secs if s.kind == "allergies" and not s.terms
                 and re.search(r"\b(?:без|нема|негира)\b", s.text.lower())), None)
    if dictated_allergens and none:
        out.append(Warning(level="danger", evidence=none.text, message=(
            "Документот наведува дека нема алергии, а во диктатот е алергија на "
            + ", ".join(dictated_allergens) + ".")))
    # Same drug, different dose: info, since the doctor may have changed it on purpose.
    doses = {d: m.get("dose") for m in report.get("medications") or [] if isinstance(m, dict)
             for d in drugs_in(str(m.get("name", "")))}
    for s in (s for s in secs if s.kind == "medications"):
        for clause in re.split(r"[,;]", s.text):
            num = re.search(r"\d+(?:[.,]\d+)?", clause)
            for drug in (d for d in drugs_in(clause) if num and doses.get(d) is not None):
                doc_dose = float(num[0].replace(",", "."))
                if doc_dose != float(doses[drug]):
                    out.append(Warning(level="info", evidence=s.text, message=(
                        f"Доза на {drug}: во документот {doc_dose:g}, во диктатот {float(doses[drug]):g}.")))
    dictated = " ".join(str(v) for v in report.values() if v).lower()
    for s in (s for s in secs if s.kind in ("diagnoses", "history")):
        out.append(Warning(level="info", evidence=s.text, message=(
            ("Дијагноза" if s.kind == "diagnoses" else "Анамнеза") + " од документот"
            + ("" if any(w in dictated for w in re.findall(r"[а-шѓќѕјљњџ]{5,}", s.text.lower()))
               else ", не е спомената во диктатот") + ".")))
    return out


@router.post("/document/check")
def check(body: CheckRequest) -> list[Warning]:
    return warnings(body.sections, body.report)


# ---------- the previous document as a second witness in the check (never writes into the report) ----------

FROM_DOC = "не е диктирано; во претходниот документ"


def trusted(doc: dict | None) -> DocumentContext | None:
    """Sections this server read and signed; anything else (forged, edited, from a restart) is ignored."""
    if not doc:
        return None
    try:
        d = DocumentContext.model_validate(doc)
    except ValidationError:
        return None
    return d if hmac.compare_digest(d.sig, sign(d.sections, d.patient_match)) else None


def document_facts(report: dict, doc: dict | None, facts: list[Fact]) -> list[Fact]:
    """An undictated fact the document names -> REVIEW_REQUIRED with the document line (old evidence, never green).
    Red conflicts (allergy vs drug, another patient) -> new REVIEW_REQUIRED facts that block until ticked."""
    d = trusted(doc)
    if not d:
        return []
    for f in facts:
        if f.status != Status.UNSUPPORTED or not isinstance(f.value, str):
            continue
        terms = [w for w in words_of(f.value) if len(w) > 3]
        line = next((s.text for s in d.sections if terms and all(
            any(same_word(t, w) for w in words_of(s.text)) for t in terms)), None)
        if line:
            f.status, f.reason, f.evidence, f.span = Status.REVIEW_REQUIRED, f"{FROM_DOC}: „{line}“", line, None
    out = [Fact(field="allergies", value=None, status=Status.REVIEW_REQUIRED, evidence=w.evidence,
                reason=f"претходен документ: {w.message}")
           for w in warnings(d.sections, report) if w.level == "danger"]
    if d.patient_match is False:
        out.append(Fact(field="document", value=None, status=Status.REVIEW_REQUIRED,
                        reason="претходниот документ не го именува овој пациент: проверете дали е за него"))
    return out
