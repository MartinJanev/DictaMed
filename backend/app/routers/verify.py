# OWNER: Member 3 (Martanac). Report -> per-fact evidence + status; DOCX export.
# Deterministic only: RapidFuzz finds the candidate sentence, a rule decides the status.
# The engine flags, never fixes. The doctor decides.
import hashlib
import io
import re
from datetime import date

from docx import Document
from fastapi import APIRouter, HTTPException, Response
from rapidfuzz import fuzz

from app.schema import ExportRequest, Fact, Status, VerifyRequest, VerifyResponse

router = APIRouter()

NUM = {
    "еден": 1, "една": 1, "едно": 1, "два": 2, "две": 2, "три": 3, "четири": 4, "пет": 5, "шест": 6,
    "седум": 7, "осум": 8, "девет": 9, "десет": 10, "единаесет": 11, "дванаесет": 12, "тринаесет": 13,
    "четиринаесет": 14, "петнаесет": 15, "шеснаесет": 16, "седумнаесет": 17, "осумнаесет": 18,
    "деветнаесет": 19, "дваесет": 20, "триесет": 30, "четириесет": 40, "педесет": 50, "шеесет": 60,
    "седумдесет": 70, "осумдесет": 80, "деведесет": 90, "сто": 100,
}
_W = "|".join(sorted(NUM, key=len, reverse=True))
NUM_RUN = re.compile(rf"\b(?:{_W})(?:\s+(?:и\s+)?(?:{_W}))*\b")  # "деведесет и шест"
UNITS = [(r"\bмилиграм\w*", "mg"), (r"\bпроцент\w*", "%")]
NEGATIONS = {"нема", "не", "без", "негира", "негативен", "негативна"}

N = r"\d+(?:[.,]\d+)?"
DOSE = re.compile(rf"\b({N})\s*(mg|mcg|g|ml)\b")


def param(keyword: str, number: str, unit: str) -> str:
    """Keyword, then the number (no other number in between, at most 4 words), then the unit."""
    return rf"\b(?:{keyword})\w*(?:\s+[^\s\d]\S*){{0,4}}\s+({number})\s*(?:{unit})"


# field -> (keyword alone, full regex). A number without its parameter is not evidence.
NUMERIC = {
    "spo2": (r"сатурац|spo2", param(r"сатурац|spo2", N, "%")),
    "pulse": (r"пулс", param(r"пулс", N, r"удар")),
    "temperature": (r"температур", param(r"температур", N, r"степен|°")),
    "blood_pressure": (r"притис|тензиј", param(r"притис|тензиј", r"\d+\s*(?:/|на)\s*\d+", "")),  # "120 на 80" is its own unit
    "duration_days": (None, rf"\b({N})\s+(?:ден|дена|дни|денови)\b"),
}
# The sentence a non-numeric field is dictated in.
ANCHOR = {"fever": r"температур|треск|фебрил", "allergies": r"алерг", "therapy": r"терапиј", "diagnosis": r"дијагноз"}


def flatten(report: dict) -> list[tuple[str, object]]:
    """{"spo2": 96, "allergies": ["x"], "symptoms": []} -> [("spo2", 96), ("allergies[0]", "x"), ("symptoms", [])].

    None (not mentioned) is skipped; [] (explicitly none) is a claim and is kept.
    """
    out = []
    for k, v in report.items():
        if v == []:
            out.append((k, v))
        elif isinstance(v, list):
            out += [(f"{k}[{i}]", item) for i, item in enumerate(v)]
        elif v is not None:
            out.append((k, v))
    return out


def normalise(text: str) -> str:
    """Lowercase, number words -> digits, units -> mg / %."""
    t = NUM_RUN.sub(lambda m: str(sum(NUM[w] for w in re.findall(r"\w+", m[0]) if w in NUM)), text.lower())
    for pat, unit in UNITS:
        t = re.sub(pat, unit, t)
    return t


def sentences(transcript: str) -> list[tuple[int, int, str, str]]:
    """(start, end, original, normalised); spans point into the original. "38.5" does not split."""
    out = []
    for m in re.finditer(r"(?:[^.!?]|(?<=\d)\.(?=\d))+", transcript):
        text = m[0].strip()
        if text:
            start = m.start() + m[0].index(text)
            out.append((start, start + len(text), text, normalise(text)))
    return out


def find(sents, pattern):
    return next((s for s in sents if re.search(pattern, s[3])), None)


def negated(norm: str, pattern: str) -> bool:
    """A negation word within the 3 tokens before the first term matching pattern."""
    tokens = re.findall(r"\w+", norm)
    i = next((i for i, t in enumerate(tokens) if re.search(pattern, t)), None)
    return i is not None and bool(NEGATIONS & set(tokens[max(0, i - 3):i]))


def same_word(term: str, token: str) -> bool:
    """Exact, or same stem for longer words (пеницилин ~ пеницилинот, градите ~ гради)."""
    return term == token or (len(term) > 3 and token.startswith(term[:max(4, len(term) - 2)]))


def canon(x) -> object:
    s = re.sub(r"\s*(?:/|на)\s*", "/", str(x).strip()).replace(",", ".")
    return s if "/" in s else float(s)


def fact(field, value, status, s=None, reason=None) -> Fact:
    return Fact(field=field, value=value, status=status, reason=reason,
                evidence=s[2] if s else None, span=(s[0], s[1]) if s else None)


def check_numeric(field, value, sents) -> Fact:
    keyword, pattern = NUMERIC[field]
    for s in sents:
        if m := re.search(pattern, s[3]):
            if canon(m[1]) == canon(value):
                return fact(field, value, Status.SUPPORTED, s)
            return fact(field, value, Status.CONTRADICTED, s, f"транскрипт: {m[1]}")
    if keyword and (s := find(sents, keyword)):
        return fact(field, value, Status.REVIEW_REQUIRED, s, "параметарот е спомнат, но без бројка и единица")
    return fact(field, value, Status.UNSUPPORTED, reason="нема доказ во транскриптот")


def check_fever(field, value, sents) -> Fact:
    s = find(sents, ANCHOR["fever"])
    if not s:
        return fact(field, value, Status.UNSUPPORTED, reason="нема доказ во транскриптот")
    said = not negated(s[3], ANCHOR["fever"])
    if value == said:
        return fact(field, value, Status.SUPPORTED, s)
    return fact(field, value, Status.CONTRADICTED, s, "транскрипт: " + ("има" if said else "нема") + " температура")


def check_entity(field, value, sents) -> Fact:
    base = field.split("[")[0]
    anchor = find(sents, ANCHOR[base]) if base in ANCHOR else None

    if value == []:  # explicitly none: only "без алергии" has a rule
        if base != "allergies":
            return fact(field, value, Status.REVIEW_REQUIRED, reason="нема правило за ова поле")
        if not anchor:
            return fact(field, value, Status.UNSUPPORTED, reason="нема доказ во транскриптот")
        if negated(anchor[3], ANCHOR[base]):
            return fact(field, value, Status.SUPPORTED, anchor)
        return fact(field, value, Status.CONTRADICTED, anchor, "транскриптот спомнува алергија")

    if base == "allergies" and anchor and negated(anchor[3], ANCHOR[base]):
        return fact(field, value, Status.CONTRADICTED, anchor, "транскрипт: без алергии")

    v = normalise(str(value))
    s = max(sents, key=lambda s: fuzz.partial_ratio(v, s[3]), default=None)  # candidate only
    if not s:
        return fact(field, value, Status.UNSUPPORTED, reason="празен транскрипт")
    if wrong := set(DOSE.findall(v)) - set(DOSE.findall(s[3])):
        return fact(field, value, Status.CONTRADICTED, s, "дозата не се совпаѓа: " + ", ".join(" ".join(d) for d in sorted(wrong)))

    terms = [t for t in re.findall(r"\w+", v) if len(t) > 2 and not t.isdigit()]
    tokens = re.findall(r"\w+", s[3])
    hits = sum(any(same_word(t, tok) for tok in tokens) for t in terms)
    if terms and hits == len(terms):
        if base == "symptoms" and negated(s[3], re.escape(terms[0][:max(4, len(terms[0]) - 2)])):
            return fact(field, value, Status.CONTRADICTED, s, "негирано во транскриптот")
        return fact(field, value, Status.SUPPORTED, s)
    if anchor:  # the field is dictated, but with a different entity (пеницилин -> аспирин)
        return fact(field, value, Status.CONTRADICTED, anchor, "транскриптот вели друго")
    if hits:
        return fact(field, value, Status.REVIEW_REQUIRED, s, "делумно совпаѓање")
    return fact(field, value, Status.UNSUPPORTED, reason="нема доказ во транскриптот")


RULES = {
    **dict.fromkeys(NUMERIC, check_numeric),
    "fever": check_fever,
    **dict.fromkeys(["symptoms", "allergies", "diagnosis", "therapy"], check_entity),
}


def missing(report: dict, sents) -> list[Fact]:
    """None = not mentioned, but the transcript mentions it."""
    out = []
    patterns = {f: p for f, (_, p) in NUMERIC.items()} | ANCHOR
    for field, pattern in patterns.items():
        if report.get(field) is None and (s := find(sents, pattern)):
            out.append(fact(field, None, Status.MISSING, s, "во транскриптот, а не во извештајот"))
    return out


def check(transcript: str, report: dict, inject_error: bool) -> list[Fact]:
    injected = None
    if inject_error:  # simulated, for the demo: 96 -> 98, or flip a negation
        if report.get("spo2") is not None:
            report = {**report, "spo2": report["spo2"] + 2}
            injected = "spo2"
        elif report.get("fever") is not None:
            report = {**report, "fever": not report["fever"]}
            injected = "fever"

    sents = sentences(transcript)
    facts = []
    for field, value in flatten(report):
        rule = RULES.get(field.split("[")[0])
        f = rule(field, value, sents) if rule else fact(field, value, Status.REVIEW_REQUIRED, reason="нема правило за ова поле")
        if field == injected:
            f.source = "injected"
        facts.append(f)
    return facts + missing(report, sents)


@router.post("/verify")
def verify(body: VerifyRequest) -> VerifyResponse:
    return VerifyResponse(facts=check(body.transcript, body.report.model_dump(), body.inject_error))


@router.post("/export")
def export(body: ExportRequest):
    # Never trust the client's facts: re-verify, and every flagged fact needs the doctor's "Потврдувам".
    facts = check(body.transcript, body.report.model_dump(), body.injected_error)
    unconfirmed = [f.field for f in facts if f.status != Status.SUPPORTED and f.field not in body.acknowledged]
    if unconfirmed:
        raise HTTPException(409, f"Непотврдени полиња: {', '.join(unconfirmed)}")

    approved = body.model_copy(update={"facts": facts})
    # Hash the approved data, not the .docx bytes: python-docx stamps timestamps, so those change every export.
    digest = hashlib.sha256(approved.model_dump_json().encode()).hexdigest()

    doc = Document()
    doc.add_heading("ДиктаМед Guard — медицински извештај", 0)
    doc.add_paragraph(f"Одобрил: {body.doctor}\nДатум: {date.today().isoformat()}")
    if body.injected_error:
        doc.add_paragraph("ВНИМАНИЕ: содржи симулирана грешка (демо).")

    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, title in zip(table.rows[0].cells, ["Поле", "Вредност", "Статус", "Доказ"]):
        cell.text = title
    for f in facts:
        row = table.add_row().cells
        row[0].text, row[1].text = f.field, str(f.value)
        row[2].text = f.status.value + (" (потврдено од доктор)" if f.status != Status.SUPPORTED else "")
        row[3].text = f.evidence or f.reason or ""

    doc.add_heading("Транскрипт", 1)
    doc.add_paragraph(body.transcript)
    doc.sections[0].footer.paragraphs[0].text = f"SHA-256: {digest}"

    buf = io.BytesIO()
    doc.save(buf)
    return Response(
        buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": "attachment; filename=izvestaj.docx", "X-SHA256": digest},
    )
