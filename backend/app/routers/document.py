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
import os
import re

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from app.ratelimit import RateLimit
from app.reporting.privacy import MaskedText
from app.routers.verify import DRUGS, same_word

router = APIRouter()

GATEWAY = "https://litellm.vezilka.ai/v1"
MAX_BYTES = 10 * 1024 * 1024
TYPES = {"image/png", "image/jpeg", "image/webp", "application/pdf"}
LIMIT = RateLimit(int(os.environ.get("DOCUMENTS_PER_MINUTE", 5)), 60)
ENGINES = ("paddleocr-v8", "dots.mocr")

# Section headings as doctors write them; a heading starts a line and ends with ":".
SECTIONS = {
    "diagnoses": r"(?:дијагноз|диагноз)[аие]?|dg\.?|заклучок",
    "history": r"анамнеза|историја(?: на болести)?|медицинска историја|претходни болести|хронични болести",
    "allergies": r"алергии|алергија|алергиски",
    "medications": r"терапија|лекови|тековна терапија|препорачана терапија",
    "recommendations": r"препорак[аи]|совет",
}
HEADING = re.compile(r"^\s*(?P<head>" + "|".join(f"(?P<{k}>{v})" for k, v in SECTIONS.items()) + r")\s*:\s*",
                     re.IGNORECASE)
ICD = re.compile(r"\(([A-ZА-Ш]\d{1,2}(?:\.\d+)?)\)")
# Allergy to a drug class covers its members (amoxicillin is a penicillin).
CLASSES = {"пеницилин": ["пеницилин", "амоксицилин", "ампицилин", "амоксиклав"]}


class Section(BaseModel):
    kind: str  # diagnoses | history | allergies | medications | recommendations
    text: str  # verbatim, masked OCR line: the evidence
    terms: list[str] = []  # known drugs named in it; ICD codes for diagnoses


class DocumentResult(BaseModel):
    text: str  # whole OCR text, identifiers masked
    engine: str
    sections: list[Section]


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


def drugs_in(text: str) -> list[str]:
    words = re.findall(r"[а-шѓќѕјљњџ]+", text.lower())
    return [d for d in DRUGS if any(same_word(d, w) for w in words)]


def sections(text: str) -> list[Section]:
    """Lines under a known heading, verbatim. A heading's own line counts; the next lines continue it
    until another heading or an empty line."""
    out, kind = [], None
    for raw in text.splitlines():
        line = raw.strip().strip("#*|- ").strip()
        if not line:
            kind = None
            continue
        if m := HEADING.match(line):
            kind = next(k for k in SECTIONS if m.group(k))
            body = line[m.end():].strip()
        elif kind:
            body = line
        else:
            continue
        if body:
            terms = ICD.findall(body) if kind == "diagnoses" else drugs_in(body)
            out.append(Section(kind=kind, text=body, terms=terms))
    return out


@router.post("/document")
async def document(request: Request, file: UploadFile = File(...),
                   engine: str = Form("paddleocr-v8")) -> DocumentResult:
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
            return DocumentResult(text=masked, engine=name, sections=sections(masked))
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
                out.append(Warning(level="danger", evidence=s.text, message=(
                    f"Диктирана е алергија на {allergen}, а документот наведува терапија {drug}{via}.")))
    none = next((s for s in secs if s.kind == "allergies" and not s.terms
                 and re.search(r"\b(?:без|нема|негира)\b", s.text.lower())), None)
    if dictated_allergens and none:
        out.append(Warning(level="danger", evidence=none.text, message=(
            "Документот наведува дека нема алергии, а во диктатот е алергија на "
            + ", ".join(dictated_allergens) + ".")))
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
