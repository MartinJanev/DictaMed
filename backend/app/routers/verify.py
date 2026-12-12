# OWNER: Member 3 (Martanac). Report -> per-fact evidence + status; DOCX export.
# Deterministic only: flags, never fixes. The doctor decides.
import hashlib
import io
import re
from datetime import date

from docx import Document
from fastapi import APIRouter, Response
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

# Anchor = the sentence a field must come from. Numbers come out of the normalised text.
ANCHOR = {
    "spo2": r"сатурац|spo2",
    "duration_days": r"\b\d+ (?:ден|дена|дни|денови)\b",
    "fever": r"температур|треск|фебрил",
    "allergies": r"алерг",
    "therapy": r"терапиј",
    "diagnosis": r"дијагноз",
}
NUMBER_IN = {"spo2": r"\b(\d+)\b", "duration_days": r"\b(\d+) (?:ден|дена|дни|денови)\b"}
SUPPORT, REVIEW = 85, 60  # RapidFuzz partial_ratio thresholds


def flatten(report: dict) -> list[tuple[str, object]]:
    """{"spo2": 96, "allergies": ["x"]} -> [("spo2", 96), ("allergies[0]", "x")]; skips None/empty."""
    out = []
    for k, v in report.items():
        if isinstance(v, list):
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
    """(start, end, original, normalised); spans point into the original transcript."""
    out = []
    for m in re.finditer(r"[^.!?]+", transcript):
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


def fact(field, value, status, s=None, reason=None) -> Fact:
    return Fact(field=field, value=value, status=status, reason=reason,
                evidence=s[2] if s else None, span=(s[0], s[1]) if s else None)


def check_number(field, value, sents) -> Fact:
    s = find(sents, ANCHOR[field])
    if not s:
        return fact(field, value, Status.UNSUPPORTED, reason="нема доказ во транскриптот")
    nums = [int(n) for n in re.findall(NUMBER_IN[field], s[3])]
    if value in nums:
        return fact(field, value, Status.SUPPORTED, s)
    if nums:
        return fact(field, value, Status.CONTRADICTED, s, f"транскрипт: {nums[0]}")
    return fact(field, value, Status.REVIEW_REQUIRED, s, "нема бројка во реченицата")


def check_fever(value, sents) -> Fact:
    s = find(sents, ANCHOR["fever"])
    if not s:
        return fact("fever", value, Status.UNSUPPORTED, reason="нема доказ во транскриптот")
    said = not negated(s[3], ANCHOR["fever"])
    if value == said:
        return fact("fever", value, Status.SUPPORTED, s)
    return fact("fever", value, Status.CONTRADICTED, s, "транскрипт: " + ("има" if said else "нема") + " температура")


def check_text(field, value, sents) -> Fact:
    base = field.split("[")[0]
    v = normalise(str(value))
    best = max(sents, key=lambda s: fuzz.partial_ratio(v, s[3]), default=None)
    score = fuzz.partial_ratio(v, best[3]) if best else 0
    anchor = find(sents, ANCHOR[base]) if base in ANCHOR else None

    if base == "allergies" and anchor and negated(anchor[3], ANCHOR[base]):
        return fact(field, value, Status.CONTRADICTED, anchor, "транскрипт: без алергии")
    if score >= SUPPORT:
        missing = set(re.findall(r"\b\d+\b", v)) - set(re.findall(r"\b\d+\b", best[3]))
        if missing:
            return fact(field, value, Status.CONTRADICTED, best, f"бројката {', '.join(sorted(missing))} ја нема во транскриптот")
        return fact(field, value, Status.SUPPORTED, best)
    if anchor:  # the field is dictated, but with a different entity (пеницилин -> аспирин)
        return fact(field, value, Status.CONTRADICTED, anchor, "транскриптот вели друго")
    if score >= REVIEW:
        return fact(field, value, Status.REVIEW_REQUIRED, best, f"слабо совпаѓање ({score:.0f}%)")
    return fact(field, value, Status.UNSUPPORTED, reason="нема доказ во транскриптот")


def missing(report: dict, sents) -> list[Fact]:
    """Field is dictated in the transcript but empty in the report."""
    out = []
    for field, pattern in ANCHOR.items():
        s = find(sents, pattern)
        if report[field] in (None, []) and s and not (field == "allergies" and negated(s[3], pattern)):
            out.append(fact(field, None, Status.MISSING, s, "во транскриптот, а не во извештајот"))
    return out


@router.post("/verify")
def verify(body: VerifyRequest) -> VerifyResponse:
    report = body.report.model_dump()
    injected = None
    if body.inject_error:  # simulated, for the demo: 96 -> 98, or drop/add a negation
        if report["spo2"] is not None:
            report["spo2"] += 2
            injected = "spo2"
        elif report["fever"] is not None:
            report["fever"] = not report["fever"]
            injected = "fever"

    sents = sentences(body.transcript)
    facts = []
    for field, value in flatten(report):
        if field in NUMBER_IN:
            f = check_number(field, value, sents)
        elif field == "fever":
            f = check_fever(value, sents)
        else:
            f = check_text(field, value, sents)
        if field == injected:
            f.reason = f"симулирана грешка; {f.reason}"
        facts.append(f)
    return VerifyResponse(facts=facts + missing(report, sents))


@router.post("/export")
def export(body: ExportRequest):
    # Hash the approved data, not the .docx bytes: python-docx stamps timestamps, so those change every export.
    digest = hashlib.sha256(body.model_dump_json().encode()).hexdigest()

    doc = Document()
    doc.add_heading("ДиктаМед Guard — медицински извештај", 0)
    doc.add_paragraph(f"Одобрил: {body.doctor}\nДатум: {date.today().isoformat()}")
    if body.injected_error:
        doc.add_paragraph("ВНИМАНИЕ: содржи симулирана грешка (демо).")

    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    for cell, title in zip(table.rows[0].cells, ["Поле", "Вредност", "Статус", "Доказ"]):
        cell.text = title
    for f in body.facts:
        row = table.add_row().cells
        row[0].text, row[1].text, row[2].text = f.field, str(f.value), f.status.value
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
