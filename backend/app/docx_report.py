"""The approved report as a clinical-looking DOCX: report first, the check against the dictation as an annex.

Layout only. What is written comes from the approved data (report, re-verified facts, doctor, patient);
the SHA-256 and report number are computed by /export before this is called.
"""
import io
import re
from datetime import datetime, timedelta, timezone

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

NAVY = RGBColor(0x0B, 0x2E, 0x4F)
GREY = RGBColor(0x4C, 0x62, 0x72)
RED = RGBColor(0xC4, 0x26, 0x1C)
FONT = "Arial"

FIELD = {
    "symptoms": "Симптоми", "duration_days": "Траење", "fever": "Треска", "temperature_c": "Температура",
    "spo2": "Сатурација", "pulse_bpm": "Пулс", "bp_systolic": "Систолен притисок",
    "bp_diastolic": "Дијастолен притисок", "allergies": "Алергии", "medications": "Лекови",
    "recommendations": "Препораки", "follow_up_days": "Контрола", "diagnosis": "Дијагноза", "therapy": "Терапија",
    "measurements": "Мерења",
}
PART = {"name": "име", "dose": "доза", "unit": "единица", "frequency": "честота"}
STATUS = {
    "SUPPORTED": "Потврдено во диктатот",
    "CONTRADICTED": "Противречи на диктатот",
    "UNSUPPORTED": "Нема доказ во диктатот",
    "MISSING": "Испуштено од извештајот",
    "REVIEW_REQUIRED": "Потребна проверка",
}
TITLE = {"specialist": "СПЕЦИЈАЛИСТИЧКИ ИЗВЕШТАЈ", "general": "ИЗВЕШТАЈ ОД МАТИЧЕН ЛЕКАР"}
ORIGIN = {"live": "Qwen4 во живо", "cached": "кеширан резултат", "rules": "локални правила, без модел"}
TAGS = {"PERSON": "[име]", "ID": "[ЕМБГ]", "PHONE": "[телефон]", "DATE": "[датум]", "EMAIL": "[е-пошта]",
        "ADDRESS": "[адреса]"}


def readable_tags(text: str) -> str:
    """[PERSON_1] -> [име], [ID_1] -> [ЕМБГ] ...: the reader sees what was hidden, not an internal tag."""
    return re.sub(r"\[([A-Z]+)_\d+\]", lambda m: TAGS.get(m[1], "[скриено]"), text)


def local_time(now: datetime) -> str:
    try:
        from zoneinfo import ZoneInfo
        return now.astimezone(ZoneInfo("Europe/Skopje")).strftime("%d.%m.%Y %H:%M")
    except Exception:  # noqa: BLE001 - no tz database in the image: fixed winter offset, labelled
        return (now.astimezone(timezone.utc) + timedelta(hours=1)).strftime("%d.%m.%Y %H:%M") + " (UTC+1)"


def label(field: str) -> str:
    m = re.match(r"^(\w+)(?:\[(\d+)\])?(?:\.(\w+))?$", field)
    if not m:
        return field
    base = f"Лек {int(m[2]) + 1}" if m[1] == "medications" and m[2] is not None else FIELD.get(m[1], m[1])
    if m[3]:
        return f"{base}, {PART.get(m[3], m[3])}"
    return f"{base} {int(m[2]) + 1}" if m[2] is not None and m[1] != "medications" else base


def show(value) -> str:
    if value is True:
        return "да"
    if value is False:
        return "не"
    if value == []:
        return "изречно нема"
    if value is None:
        return "—"
    if isinstance(value, float):
        return num(value)
    return str(value)


def num(x) -> str:
    return (f"{x:g}" if isinstance(x, float) else str(x)).replace(".", ",")


# ---------- low-level helpers ----------

def _shade(cell, hex_fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    tc_pr.append(shd)


def _no_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tbl_pr.append(borders)


def _rule(paragraph, color: str = "0B2E4F", size: int = 8) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", str(size)), ("w:space", "4"), ("w:color", color)):
        bottom.set(qn(k), v)
    bdr.append(bottom)
    p_pr.append(bdr)


def _run(paragraph, text: str, *, bold=False, size=None, color=None, italic=False):
    r = paragraph.add_run(text)
    r.bold, r.italic = bold, italic
    if size:
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = color
    return r


def _para(doc, text: str = "", *, bold=False, size=None, color=None, after=4, before=0, align=None, italic=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.space_before = Pt(before)
    if align:
        p.alignment = align
    if text:
        _run(p, text, bold=bold, size=size, color=color, italic=italic)
    return p


def _section_title(doc, text: str) -> None:
    p = _para(doc, text.upper(), bold=True, size=10, color=NAVY, before=10, after=4)
    _rule(p, "AEB7BD", 4)


def _line(doc, key: str, value: str) -> None:
    p = _para(doc, after=3)
    p.paragraph_format.left_indent = Cm(0)
    _run(p, f"{key}: ", bold=True)
    _run(p, value)


def _cell_text(cell, text: str, *, bold=False, size=9.5, color=None) -> None:
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    _run(p, text, bold=bold, size=size, color=color)


# ---------- the document ----------

def build(*, report: dict, facts, transcript_hidden: str, doctor: str, patient: str | None,
          source: str, acknowledged: list[str], report_id: str, digest: str, now: datetime,
          hide=lambda text: text, report_source: str | None = None, role: str | None = None,
          referred: bool = False, original_hidden: str | None = None, used_document: bool = False) -> bytes:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = FONT
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    sec = doc.sections[0]
    sec.page_height, sec.page_width = Cm(29.7), Cm(21.0)
    sec.left_margin = sec.right_margin = Cm(2.0)
    sec.top_margin, sec.bottom_margin = Cm(1.8), Cm(1.8)

    # Running header and footer
    hp = sec.header.paragraphs[0]
    _run(hp, "ДиктаМед Guard · медицинска документација", size=8, color=GREY)
    _run(hp, f"\t\tБр. {report_id}", size=8, color=GREY)
    fp = sec.footer.paragraphs[0]
    _run(fp, f"{report_id} · SHA-256 на одобрените податоци: {digest}", size=7, color=GREY)
    fp2 = sec.footer.add_paragraph()
    _run(fp2, "Проверката е наспроти диктатот, не е медицинска проценка. Демо извештај од синтетички податоци.",
         size=7, color=GREY)

    # Title block
    title = TITLE.get(role, "МЕДИЦИНСКИ ИЗВЕШТАЈ") + (" — УПАТ ДО СПЕЦИЈАЛИСТ" if role == "general" and referred else "")
    _para(doc, title, bold=True, size=17, color=NAVY, after=0)
    t = _para(doc, f"Број {report_id} · одобрен {local_time(now)}", size=9, color=GREY, after=6)
    _rule(t)
    if source == "cached":
        _para(doc, "Извор: кеширан пример.", size=9, color=GREY, after=6)
    if report_source in ORIGIN:  # rules = no model wrote this draft; the reader must know
        _para(doc, f"Нацрт: {ORIGIN[report_source]}", size=9, color=GREY, after=6)
    if used_document:  # the previous document was a second witness in the check (never a source of values)
        _para(doc, "Користен претходен документ за проверка.", size=9, color=GREY, after=6)

    # Patient and doctor
    if patient and patient.strip():
        _line(doc, "Пациент", patient.strip())  # paragraph text: „Пациент: Име Презиме“
    doctor_lines = [x.strip() for x in doctor.splitlines() if x.strip()] or ["—"]
    p = _para(doc, after=8)
    _run(p, "Лекар: ", bold=True)
    _run(p, doctor_lines[0])
    for extra in doctor_lines[1:]:
        p.add_run().add_break()
        _run(p, extra, size=9.5, color=GREY)

    r = report
    # Findings
    _section_title(doc, "Наоди")
    if r.get("symptoms") is not None:
        _line(doc, "Симптоми", ", ".join(r["symptoms"]) if r["symptoms"] else "изречно нема")
    if r.get("duration_days") is not None:
        _line(doc, "Траење", f"{num(r['duration_days'])} дена")
    if r.get("fever") is not None:
        _line(doc, "Треска", "да" if r["fever"] else "не")
    vitals = []
    if r.get("temperature_c") is not None:
        vitals.append(f"температура {num(r['temperature_c'])} °C")
    if r.get("spo2") is not None:
        vitals.append(f"SpO2 {num(r['spo2'])} %")
    if r.get("pulse_bpm") is not None:
        vitals.append(f"пулс {num(r['pulse_bpm'])}/мин")
    if r.get("bp_systolic") is not None or r.get("bp_diastolic") is not None:
        sys_, dia = r.get("bp_systolic"), r.get("bp_diastolic")
        vitals.append(f"крвен притисок {num(sys_)}/{num(dia)} mmHg" if sys_ is not None and dia is not None
                      else f"систолен притисок {num(sys_)} mmHg" if sys_ is not None
                      else f"дијастолен притисок {num(dia)} mmHg")
    if vitals:
        _line(doc, "Витални параметри", "; ".join(vitals))
    if r.get("allergies") is not None:
        _line(doc, "Алергии", ", ".join(r["allergies"]) if r["allergies"] else "изречно нема познати алергии")

    # Diagnosis and therapy
    _section_title(doc, "Дијагноза и терапија")
    _line(doc, "Дијагноза", r.get("diagnosis") or "не е наведена од лекарот")
    meds = r.get("medications")
    if meds:
        _para(doc, "Лекови:", bold=True, after=2)
        for m in meds:
            parts = [m.get("name") or "—"]
            if m.get("dose") is not None:
                parts.append(f"{num(m['dose'])} {m.get('unit') or ''}".strip())
            if m.get("frequency"):
                parts.append(m["frequency"])
            p = doc.add_paragraph(" ".join(parts), style="List Bullet")
            p.paragraph_format.space_after = Pt(1)
    elif meds == []:
        _line(doc, "Лекови", "изречно нема")
    if r.get("therapy"):
        _line(doc, "Терапија", r["therapy"])

    # Recommendations
    if r.get("recommendations") or r.get("follow_up_days") is not None:
        _section_title(doc, "Препораки")
        for rec in r.get("recommendations") or []:
            p = doc.add_paragraph(rec, style="List Bullet")
            p.paragraph_format.space_after = Pt(1)
        if r.get("follow_up_days") is not None:
            _line(doc, "Контролен преглед", f"по {num(r['follow_up_days'])} дена")

    # Sign-off
    _section_title(doc, "Одобрување")
    flagged = [f for f in facts if f.status.value != "SUPPORTED"]
    _para(doc, f"Одобрил: {doctor_lines[0]}", after=2)
    _para(doc, f"Електронски одобрено: {local_time(now)}", after=2)
    _para(doc, (f"Лекарот прегледал и потврдил {len(flagged)} означени полиња (детали во прилогот)."
                if flagged else "Сите полиња се потврдени во диктатот."), size=9.5, color=GREY, after=14)
    _para(doc, "Потпис и печат: ______________________________", after=0)

    # Annex 1: check against the dictation
    doc.add_page_break()
    _para(doc, "ПРИЛОГ 1. ПРОВЕРКА НАСПРОТИ ДИКТАТОТ", bold=True, size=12, color=NAVY, after=2)
    _para(doc, "Секој факт од извештајот спореден со реченицата од диктатот. Статусот го одредува правило, "
               "не модел. Означените полиња ги потврдил лекарот.", size=9, color=GREY, after=6)
    table = doc.add_table(rows=1, cols=4)
    table.style = "Table Grid"
    widths = (Cm(3.4), Cm(3.0), Cm(4.0), Cm(6.6))
    for cell, title, w in zip(table.rows[0].cells, ["Поле", "Вредност", "Статус", "Доказ од диктатот"], widths):
        _cell_text(cell, title, bold=True, size=9, color=RGBColor(0xFF, 0xFF, 0xFF))
        _shade(cell, "0B2E4F")
        cell.width = w
    for f in facts:
        row = table.add_row().cells
        status = STATUS.get(f.status.value, f.status.value)
        if f.status.value != "SUPPORTED":
            status += "; потврдено од лекар" if f.field in acknowledged else ""
        value = show(f.value) + (f" {f.unit}" if f.unit and f.value is not None else "")
        evidence = readable_tags(hide(f.evidence)) if f.evidence else (f.reason or "")
        for cell, text, w in zip(row, [label(f.field), value, status, evidence], widths):
            _cell_text(cell, text, size=9, color=RED if f.status.value in ("CONTRADICTED", "MISSING") else None)
            cell.width = w
        if f.status.value != "SUPPORTED":
            _shade(row[2], "FFF4D6")

    # Annex 2: transcript
    _para(doc, "ПРИЛОГ 2. ТРАНСКРИПТ НА ДИКТАТОТ", bold=True, size=12, color=NAVY, before=14, after=2)
    _para(doc, "Личните податоци (име, ЕМБГ, телефон, адреса) се скриени. Идентитетот на пациентот е во "
               "болничкиот систем.", size=9, color=GREY, after=6)
    _para(doc, readable_tags(transcript_hidden), size=10, after=0)
    if original_hidden:  # the doctor corrected what Whisper misheard; both versions stay on record
        _para(doc, "Транскриптот е рачно исправен од лекарот. Оригинален транскрипт (ASR):",
              bold=True, size=9, color=RED, before=8, after=2)
        _para(doc, readable_tags(original_hidden), size=10, after=0)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
