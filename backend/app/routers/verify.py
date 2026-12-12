# OWNER: Member 3 (Martanac). Report -> per-fact evidence + status; DOCX export.
# Deterministic only: RapidFuzz finds the candidate sentence, a rule decides the status.
# The engine flags, never fixes. The doctor decides.
import hashlib
import re
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Response
from rapidfuzz import fuzz, process

from app import docx_report
from app.mk_numbers import merge_mixed
from app.reporting.privacy import _NAME, _PATTERNS, _TAG, MaskedText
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
UNITS = [(r"\bмилиграм\w*", "mg"), (r"\bмикрограм\w*", "mcg"), (r"\bграм\w*", "g"),
         (r"\bмилилитр\w*", "ml"), (r"\bпроцент\w*", "%")]
NEGATIONS = {"нема", "не", "без", "негира", "негативен", "негативна", "исклучува", "исклучен", "исклучена"}

N = r"\d+(?:[.,]\d+)?"
DOSE = re.compile(rf"\b({N})\s*(mg|mcg|g|ml|iu)\b")
# ponytail: small dictionary, extend per specialty as DictaMed-MK grows.
DRUGS = ["пеницилин", "амоксицилин", "азитромицин", "цефтриаксон", "аспирин", "бисопролол", "метопролол",
         "амлодипин", "лизиноприл", "аторвастатин", "варфарин", "клопидогрел", "парацетамол", "ибупрофен",
         "диклофенак", "трамадол", "метформин", "инсулин", "омепразол", "пантопразол", "салбутамол",
         "ацетилцистеин", "левотироксин", "метоклопрамид", "нитрофурантоин", "суматриптан", "фуросемид"]

# Latin a doctor may dictate, in Latin script or as Whisper writes it in Cyrillic -> the Macedonian word the rules use.
# ponytail: a dictionary (every drug in DRUGS + the terms in eval/latin/), not general Latin support; extend per specialty.
LATIN_DRUGS = dict(zip(
    ["penicillin", "amoxicillin", "azithromycin", "ceftriaxon", "aspirin", "bisoprolol", "metoprolol", "amlodipin",
     "lisinopril", "atorvastatin", "warfarin", "clopidogrel", "paracetamol", "ibuprofen", "diclofenac", "tramadol",
     "metformin", "insulin", "omeprazol", "pantoprazol", "salbutamol", "acetylcystein", "levothyroxin",
     "metoclopramid", "nitrofurantoin", "sumatriptan", "furosemid"], DRUGS))
LATIN = [(rf"\b{lat}\w*", cyr) for lat, cyr in LATIN_DRUGS.items()] + [
    (r"\b(?:sine\s+febre|сине\s+фебре)\b", "без температура"),
    (r"\b(?:status\s+febrilis|статус\s+фебрилис)\b", "фебрилен"),
    (r"\b(?:sine|сине)\b", "без"),
    (r"\b(?:bronchitis\s+acuta|бронхитис\s+акута)\b", "акутен бронхитис"),
    (r"\b(?:tonsillitis\s+acuta|тонзилитис\s+акута)\b", "акутен тонзилитис"),
    (r"\b(?:fibrillatio\s+atriorum|фибрилацио\s+атриорум)\b", "атријална фибрилација"),
    (r"\b(?:pneumonia|пнеумонија)\b", "пневмонија"),
    (r"\b(?:palpitationes|палпитационес)\b", "палпитации"),
    (r"\b(?:dolor\s+thoracis|долор\s+торацис)\b", "болка во градите"),
    (r"\b(?:per\s+os|пер\s+ос)\b", "орално"),
    (r"\b(?:tbl|тбл)\b\.?", "таблета"),
]


def param(keyword: str, number: str, unit: str) -> str:
    """Keyword, then the number (no other number in between, at most 4 words), then the unit."""
    return rf"\b(?:{keyword})\w*(?:\s+[^\s\d]\S*){{0,4}}\s+({number})\s*(?:{unit})"


# field -> (keyword alone, full regex, regex group, unit). A number without its parameter is not evidence.
BP = param(r"притис|тензиј", r"(\d+)\s*(?:/|на)\s*(\d+)", "")  # "120 на 80" carries its own unit
NUMERIC = {
    "spo2": (r"сатурац|spo2", param(r"сатурац|spo2", N, "%"), 1, "%"),
    "pulse_bpm": (r"пулс", param(r"пулс", N, r"удар"), 1, "bpm"),
    "temperature_c": (r"температур", param(r"температур", N, r"степен|°"), 1, "°C"),
    "bp_systolic": (r"притис|тензиј", BP, 2, "mmHg"),
    "bp_diastolic": (r"притис|тензиј", BP, 3, "mmHg"),
    # "кашлица пет дена" is duration; "контрола за седум дена" is follow-up.
    "duration_days": (None, rf"^(?!.*контрол).*?\b({N})\s+(?:ден|дена|дни|денови)\b", 1, "дена"),
    "follow_up_days": (r"контрол", param(r"контрол", N, r"ден|дни"), 1, "дена"),
}
# "пулс 96", "Температура 37,2": no unit, but the number directly follows the keyword.
# Not "температура 39,4 дена" (a swallowed duration) and not part of a longer number.
_BARE_END = r"(?![.,]?\d)(?!\s*(?:ден|дни|недел|месец|час|год))"
BARE = {"pulse_bpm": rf"\bпулс\w*\s+({N}){_BARE_END}",
        "temperature_c": rf"\bтемператур\w*\s+({N}){_BARE_END}"}
# „Покачена температура. 38 степени …“: the parameter, then its number + unit opening the next sentence.
NEXT = {"temperature_c": rf"^({N})\s*(?:степен|°)", "spo2": rf"^({N})\s*%", "pulse_bpm": rf"^({N})\s*удар"}
# The sentence a non-numeric field is dictated in. A drug in an allergy sentence is not a medication.
ANCHOR = {
    "fever": r"температур|треск|фебрил",
    "allergies": r"алерг",
    "medications": rf"^(?!.*алерг).*(?:(?<!симптоматска )терапиј|{'|'.join(DRUGS)})",  # „симптоматска терапија“ names no drug
    "therapy": r"терапиј",
    "diagnosis": r"дијагноз",
}
# Symptom stems, only to notice a dictated symptom the report left out (MISSING); not used to judge a value.
# ponytail: word list from the 15 gold dictations; a symptom outside it is not noticed, extend with a clinician.
SYMPTOM = (r"кашл|болк|бол\b|вртоглав|гадењ|главобол|замор|отежнат|диспне|оток|отоц|палпитац|печењ|повраќ"
           r"|свиркањ|столиц|пролив|фотофоб|мокрењ|исплук|жед\b|слабеењ|нестабил")
REFERRAL = r"упат|препорач|хоспитализ"  # a referral or recommendation the report left out (MISSING only)
REFERRAL_TO = r"упат|хоспитализ"  # sends the patient on: to a specialist or to hospital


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


# Whisper writes medical words slightly wrong („Феврилјацио атриорум“, „палтации“). For READING the dictation a near
# miss counts as the word; a report value spelled that way is flagged in in_context, never silently accepted.
# ponytail: fixed lists and a similarity cutoff, not a medical spell checker; extend the lists with a clinician.
NEAR_LATIN = {"фибрилацио атриорум": "атријална фибрилација", "бронхитис акута": "акутен бронхитис",
              "тонзилитис акута": "акутен тонзилитис", "долор торацис": "болка во градите"}
SYMPTOM_WORDS = ["палпитации", "кашлица", "главоболка", "вртоглавица", "гадење", "повраќање", "пролив", "замор",
                 "диспнеа", "исплукување"]
NEAR = 85  # % similarity: catches one or two wrong letters, not a different word


def near_misses(t: str) -> str:
    toks = list(re.finditer(r"[а-шѓќѕјљњџ]+", t))
    fixes = []  # (start, end, word), applied from the end so offsets stay valid
    for phrase, word in NEAR_LATIN.items():
        n = len(phrase.split())
        for k in range(len(toks) - n + 1):
            a, b = toks[k].start(), toks[k + n - 1].end()
            if t[a:b] != phrase and fuzz.ratio(t[a:b], phrase) >= NEAR:
                fixes.append((a, b, word))
    for m in toks:
        w = m[0]
        if len(w) > 5 and w not in SYMPTOM_WORDS and not re.search(SYMPTOM, w) and \
                (hit := process.extractOne(w, SYMPTOM_WORDS, scorer=fuzz.ratio, score_cutoff=NEAR)):
            fixes.append((m.start(), m.end(), hit[0]))
    kept, end = [], -1
    for a, b, word in sorted(fixes):  # the first fix wins where two overlap
        if a >= end:
            kept.append((a, b, word))
            end = b
    for a, b, word in reversed(kept):
        t = t[:a] + word + t[b:]
    return t


def misheard(base: str, value: str) -> tuple[str, str] | None:
    """An allergen or symptom in the report that is a near miss of a known word -> (as written, what it resembles)."""
    for w in re.findall(r"[а-шѓќѕјљњџ]+", value.lower()):
        if len(w) <= 4:
            continue
        if base == "allergies" and w not in DRUGS and not any(same_word(d, w) for d in DRUGS):
            # allergens: short list, a wrong allergy is dangerous -> a lower cutoff („пиницелин“ is 78%)
            if hit := process.extractOne(w, DRUGS, scorer=fuzz.ratio, score_cutoff=75):
                return w, hit[0]
        if base == "symptoms" and w not in SYMPTOM_WORDS and not re.search(SYMPTOM, w):
            if hit := process.extractOne(w, SYMPTOM_WORDS, scorer=fuzz.ratio, score_cutoff=NEAR):
                return w, hit[0]
    return None


def normalise(text: str) -> str:
    """Lowercase, number words -> digits, units -> mg / %.

    Whisper MK also mixes the two: "90 и 6%" (= 96) and "30 и 8,5" (= 38,5); merge_mixed joins them.
    """
    t = NUM_RUN.sub(lambda m: str(sum(NUM[w] for w in re.findall(r"\w+", m[0]) if w in NUM)), text.lower())
    t = merge_mixed(t)
    for pat, word in LATIN:
        t = re.sub(pat, word, t)
    t = near_misses(t)
    # "6 недели" / "1 месец" -> days, so duration and follow-up compare in one unit. ponytail: month = 30 days.
    t = re.sub(r"\b(\d+)\s+недел\w*", lambda m: f"{int(m[1]) * 7} дена", t)
    t = re.sub(r"\b(\d+)\s+месец\w*", lambda m: f"{int(m[1]) * 30} дена", t)
    t = re.sub(r"\bод\s+вчера\b", "од 1 ден", t)  # "повраќа од вчера" = duration 1 day
    t = re.sub(r"\bне\s+станува\s+збор\s+за\b", "не", t)  # „не станува збор за пневмонија“ = negated
    for pat, unit in UNITS:
        t = re.sub(pat, unit, t)
    return t


def sentences(transcript: str) -> list[tuple[int, int, str, str]]:
    """(start, end, original, normalised); spans point into the original. "38.5" does not split."""
    out = []
    for m in re.finditer(r"(?:[^.!?]|(?<=\d)\.(?=\d)|(?<=[tT]bl)\.|(?<=[тТ]бл)\.)+", transcript):  # "tbl." no split
        text = m[0].strip()
        if text:
            start = m.start() + m[0].index(text)
            out.append((start, start + len(text), text, normalise(text)))
    return out


def question(transcript: str, s) -> bool:
    """„Дали имате температура?“: a question is never evidence (only its answer is). Whisper may drop the „?“,
    so a sentence starting with „дали“ counts too. ponytail: no question -> answer pairing (conversation mode)."""
    return transcript[s[1]:].lstrip().startswith("?") or bool(re.match(r"дали\b", s[3]))


def find(sents, pattern):
    return next((s for s in sents if re.search(pattern, s[3])), None)


def negated(norm: str, pattern: str) -> bool:
    """A negation word within the 3 tokens before the first term matching pattern."""
    tokens = re.findall(r"\w+", norm)
    i = next((i for i, t in enumerate(tokens) if re.search(pattern, t)), None)
    return i is not None and bool(NEGATIONS & set(tokens[max(0, i - 3):i]))


# Negation AFTER the term: „Пневмонија не е потврдена.“, „Пневмонија е исклучена.“ (up to 2 words in between).
NEG_AFTER = re.compile(r"^(?:\w+\s+){0,2}?(?:не\s+(?:е|се)\s+потврд|е\s+исклуч|се\s+исклучува|исклучен|отфрлен|не\s+постои)")
# A diagnosis the doctor only suspects or still has to rule out is not a stated diagnosis.
UNCERTAIN = re.compile(r"сомнев|сомнени|суспект|сусп\b|да\s+се\s+исклуч|се\s+исклучи\b|можн[аео]?\s+\w*\s*дијагноз")


def negated_after(norm: str, pattern: str) -> bool:
    """A negation right after the first term matching pattern (same sentence)."""
    m = re.search(rf"\w*(?:{pattern})\w*", norm)
    return bool(m and NEG_AFTER.search(norm[m.end():].lstrip()))


def same_word(term: str, token: str) -> bool:
    """Exact, or same stem for longer words (пеницилин ~ пеницилинот, градите ~ гради)."""
    return term == token or (len(term) > 3 and token.startswith(term[:max(4, len(term) - 2)]))


def suspect_drug(value: str) -> tuple[str, str] | None:
    """A drug name ASR probably broke: "би сопролол" -> бисопролол, or a near miss of a known drug.

    -> (what was written, the known drug it resembles). Flags only; the doctor decides.
    """
    words = re.findall(r"[а-шѓќѕјљњџ]+", value.lower())
    known = lambda w: any(same_word(d, w) for d in DRUGS)  # noqa: E731
    cands = [(f"{a} {b}", a + b) for a, b in zip(words, words[1:]) if not known(a) and not known(b)]
    cands += [(w, w) for w in words if len(w) > 4 and not known(w)]  # split names first, then near misses
    for said, joined in cands:
        if joined in DRUGS:
            return said, joined
        if m := process.extractOne(joined, DRUGS, scorer=fuzz.ratio, score_cutoff=85):
            return said, m[0]
    return None


def num(x) -> float:
    return float(str(x).replace(",", "."))


def fact(field, value, status, s=None, reason=None, unit=None) -> Fact:
    return Fact(field=field, value=value, unit=unit, status=status, reason=reason,
                evidence=s[2] if s else None, span=(s[0], s[1]) if s else None)


def check_numeric(field, value, sents) -> Fact:
    keyword, pattern, group, unit = NUMERIC[field]
    for pattern, group in ((pattern, group), (BARE.get(field), 1)):  # with the unit first, then bare
        for s in sents if pattern else ():
            if m := re.search(pattern, s[3]):
                if num(m[group]) == num(value):
                    return fact(field, value, Status.SUPPORTED, s, unit=unit)
                return fact(field, value, Status.CONTRADICTED, s, f"транскрипт: {m[group]} {unit}", unit)
    if keyword and (s := find(sents, keyword)):
        after = sents[sents.index(s) + 1:sents.index(s) + 2]
        if field in NEXT and after and (m := re.search(NEXT[field], after[0][3])):
            if num(m[1]) != num(value):
                return fact(field, value, Status.CONTRADICTED, after[0], f"транскрипт: {m[1]} {unit}", unit)
            # Never SUPPORTED across sentences: the number may belong to something else. The doctor confirms.
            return fact(field, value, Status.REVIEW_REQUIRED, after[0], "бројката е во следната реченица", unit)
        return fact(field, value, Status.REVIEW_REQUIRED, s, "параметарот е спомнат, но без бројка и единица", unit)
    return fact(field, value, Status.UNSUPPORTED, reason="нема доказ во транскриптот", unit=unit)


def reading_only(norm: str) -> bool:
    """"Температура 37,5 степени": a measured value, not "has a fever". The doctor decides; temperature_c checks the number."""
    reading = re.search(NUMERIC["temperature_c"][1], norm) or re.search(BARE["temperature_c"], norm)
    return bool(reading) and not re.search(r"треск|фебрил", norm)


def check_fever(field, value, sents) -> Fact:
    s = find(sents, ANCHOR["fever"])
    if not s:
        return fact(field, value, Status.UNSUPPORTED, reason="нема доказ во транскриптот")
    said = not negated(s[3], ANCHOR["fever"]) and not re.search(r"афебрил", s[3])  # "афебрилна" = no fever
    if said and reading_only(s[3]):
        return fact(field, value, Status.REVIEW_REQUIRED, s, "измерена вредност, не исказ за температура")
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
            if re.search(r"алерг\w*\s+на\s+(?!лекови\b)\w+", anchor[3]):  # "нема алергија на пеницилин" is not "no allergies"
                return fact(field, value, Status.REVIEW_REQUIRED, anchor, "негирана е конкретна алергија, не сите алергии")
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
        stem = re.escape(terms[0][:max(4, len(terms[0]) - 2)])
        if base in ("symptoms", "therapy", "medications", "diagnosis", "recommendations") and (
                negated(s[3], stem) or negated_after(s[3], stem)):
            return fact(field, value, Status.CONTRADICTED, s, "негирано во транскриптот")
        if base == "diagnosis" and UNCERTAIN.search(s[3]) and not UNCERTAIN.search(v):  # value keeps the doubt: fine
            return fact(field, value, Status.REVIEW_REQUIRED, s, "сомнение или дијагноза за исклучување, не потврдена дијагноза")
        if base == "therapy" and (sus := suspect_drug(str(value))):
            return fact(field, value, Status.REVIEW_REQUIRED, s,
                        f"„{sus[0]}“ не е познат лек, можна грешка при препознавање: „{sus[1]}“?")
        return fact(field, value, Status.SUPPORTED, s)
    if anchor:  # the field is dictated, but with a different entity (пеницилин -> аспирин)
        said = re.split(r"дијагноз\w*", anchor[3])[-1]
        if base == "diagnosis" and fuzz.ratio(v.replace(" ", ""), re.sub(r"\W", "", said)) >= 80:
            # „Акутерингитис“ for „акутен фарингитис“: Whisper broke the term; flag, never decide which is right.
            return fact(field, value, Status.REVIEW_REQUIRED, anchor, "можна грешка при препознавање на говорот")
        return fact(field, value, Status.CONTRADICTED, anchor, "транскриптот вели друго")
    if hits:
        return fact(field, value, Status.REVIEW_REQUIRED, s, "делумно совпаѓање")
    return fact(field, value, Status.UNSUPPORTED, reason="нема доказ во транскриптот")


def drug_part(norm: str, name: str) -> str:
    """The part of the sentence that belongs to this drug: from its name up to the next known drug.

    "парацетамол 500 mg и ибупрофен 200 mg" -> "парацетамол 500 mg и " for парацетамол.
    ponytail: assumes the dose follows the name; "500 mg парацетамол" falls back to the next drug's part.
    """
    first = re.findall(r"\w+", normalise(name))[:1]
    words = list(re.finditer(r"\w+", norm))
    start = next((i for i, w in enumerate(words) if first and same_word(first[0], w[0])), None)
    if start is None:
        return norm
    end = next((w.start() for w in words[start + 1:] if any(same_word(d, w[0]) for d in DRUGS)), len(norm))
    return norm[words[start].start():end]


def check_medication(i: int, med: dict, sents) -> list[Fact]:
    """name: entity rule; dose: required (MISSING if absent), number + unit in the drug's sentence; frequency: every word there."""
    name = check_entity(f"medications[{i}].name", med["name"], sents)
    out = [name]
    ok = name.status == Status.SUPPORTED
    if ok and (sus := suspect_drug(med["name"])):  # Qwen copies Whisper's "цевтриаксон": it matches the transcript
        name.status, name.reason = Status.REVIEW_REQUIRED, f"„{sus[0]}“ не е познат лек, можна грешка при препознавање: „{sus[1]}“?"
    s = next((x for x in sents if (x[0], x[1]) == name.span), None) if ok else None  # the drug's sentence

    if med.get("dose") is None:  # every drug needs a dose, even when the transcript has none (DM_006)
        out.append(fact(f"medications[{i}].dose", None, Status.MISSING, s, "секој лек мора да има доза"))
    else:
        field, unit = f"medications[{i}].dose", (med.get("unit") or "").lower()
        doses = [(num(n), u) for n, u in DOSE.findall(drug_part(s[3], med["name"]))] if s else []
        if not s:
            out.append(fact(field, med["dose"], Status.UNSUPPORTED, reason="лекот не е потврден", unit=med.get("unit")))
        elif (num(med["dose"]), unit) in doses:
            out.append(fact(field, med["dose"], Status.SUPPORTED, s, unit=med.get("unit")))
        elif doses:
            said = ", ".join(f"{n:g} {u}" for n, u in doses)
            out.append(fact(field, med["dose"], Status.CONTRADICTED, s, f"транскрипт: {said}", med.get("unit")))
        else:
            out.append(fact(field, med["dose"], Status.REVIEW_REQUIRED, s, "дозата не е спомната", med.get("unit")))

    if med.get("frequency"):
        field, words = f"medications[{i}].frequency", re.findall(r"\w+", normalise(med["frequency"]))
        if s and all(w in re.findall(r"\w+", drug_part(s[3], med["name"])) for w in words):  # this drug's, not the next
            out.append(fact(field, med["frequency"], Status.SUPPORTED, s))
        else:
            out.append(fact(field, med["frequency"], Status.REVIEW_REQUIRED, s, "фреквенцијата не се совпаѓа"))
    return out


RULES = {
    **dict.fromkeys(NUMERIC, check_numeric),
    "fever": check_fever,
    **dict.fromkeys(["symptoms", "allergies", "diagnosis", "therapy", "recommendations"], check_entity),
}


def missing(report: dict, sents) -> list[Fact]:
    """None = not mentioned, but the transcript mentions it."""
    out = []
    patterns = {f: p + (f"|{BARE[f]}" if f in BARE else "") for f, (_, p, _, _) in NUMERIC.items()} | ANCHOR
    for field, pattern in patterns.items():
        if report.get(field) is None and (s := find(sents, pattern)):
            if field == "fever" and reading_only(s[3]):  # a reading is temperature_c, not a fever claim
                continue
            reason = "во транскриптот, а не во извештајот"
            if field == "medications" and report.get("therapy"):  # dictated, but no known drug in it
                reason = "терапијата е диктирана, но лекот не е препознаен; проверете го името"
            out.append(fact(field, None, Status.MISSING, s, reason))
    if report.get("recommendations") is None and (s := find(sents, REFERRAL)) and not negated(s[3], REFERRAL):
        out.append(fact("recommendations", None, Status.MISSING, s, "упат или препорака во транскриптот, а не во извештајот"))
    if report.get("symptoms") is None and (s := find(sents, SYMPTOM)) and not negated(s[3], SYMPTOM):
        out.append(fact("symptoms", None, Status.MISSING, s, "симптом во транскриптот, а не во извештајот"))
    return out


def left_out(field: str, values: list, pattern: str, sents) -> list[Fact]:
    """A dictated term no reported value covers: „кашлица и главоболка“ -> [кашлица] misses главоболка.

    A referral („упат кај пулмолог“) is covered by its target, the next long word. One MISSING per sentence.
    ponytail: stem match only; a synonym the report uses („диспнеа“ for „отежнато дишење“) is a false alarm.
    """
    have = [w for v in values for w in re.findall(r"\w+", normalise(str(v)))]
    out = []
    for s in sents:
        toks = re.findall(r"\w+", s[3])
        for i, tok in enumerate(toks):
            if not re.search(pattern, tok) or NEGATIONS & set(toks[max(0, i - 3):i]):
                continue
            term = next((t for t in toks[i + 1:] if len(t) > 3), tok) if tok.startswith("упат") else tok
            if not any(same_word(w, term) or same_word(term, w) for w in have):
                out.append(fact(field, None, Status.MISSING, s, f"„{term}“ во транскриптот, а не во извештајот"))
                break
    return out


def left_out_recommendations(values: list, sents) -> list[Fact]:
    """„Се препорачува одмор и доволно течности.“ -> [одмор] misses „доволно течности“.

    Items after „препорачува“ / „препорака:“ split on commas and „и“; an item is covered when any of its longer
    words matches a reported recommendation (or therapy) word. Negated („не се препорачува“) sentences are skipped.
    ponytail: one MISSING per sentence; a paraphrase with no shared word stem is a false alarm.
    """
    have = [w for v in values for w in re.findall(r"\w+", normalise(str(v))) if len(w) > 3]
    out = []
    for s in sents:
        m = re.search(r"препорач\w*\s*:?\s*|препорак\w*\s*:\s*", s[3])
        if not m or negated(s[3], r"препорач|препорак"):
            continue
        for item in re.split(r",|\s+и\s+", s[3][m.end():]):
            words = [w for w in re.findall(r"\w+", item) if len(w) > 3]
            if words and not any(same_word(h, w) or same_word(w, h) for w in words for h in have):
                out.append(fact("recommendations", None, Status.MISSING, s,
                                f"„{item.strip()}“ во транскриптот, а не во извештајот"))
                break
    return out


# Clinical plausibility: illustrative, NOT clinically validated. Flags a matching but implausible value for review.
# ponytail: a few ranges + one drug class; extend with a clinician, never auto-correct.
RANGE = {"spo2": (50, 100), "temperature_c": (34, 43), "pulse_bpm": (30, 220),
         "bp_systolic": (60, 260), "bp_diastolic": (30, 160)}
PENICILLINS = ("пеницилин", "амоксицилин")


def plausible(facts: list[Fact], report: dict) -> None:
    def flag(f, why):
        if f.status == Status.SUPPORTED:
            f.status, f.reason = Status.REVIEW_REQUIRED, why
        else:
            f.reason = f"{f.reason}; {why}" if f.reason else why

    by = {f.field: f for f in facts}
    for field, (lo, hi) in RANGE.items():
        if field in by and by[field].value is not None and not lo <= num(by[field].value) <= hi:
            flag(by[field], f"клинички неверојатно (очекувано {lo}–{hi})")
    sys, dia = report.get("bp_systolic"), report.get("bp_diastolic")
    if sys is not None and dia is not None and num(sys) <= num(dia) and "bp_systolic" in by:
        flag(by["bp_systolic"], "систолниот не е поголем од дијастолниот")
    if any(any(same_word("пеницилин", w) for w in re.findall(r"\w+", str(a).lower())) for a in report.get("allergies") or []):
        for f in facts:
            if f.field.endswith(".name") and any(same_word(p, str(f.value).lower()) for p in PENICILLINS):
                flag(f, f"алергија на пеницилин, а {f.value} е од истата група")


# Simulated omission, for the demo: the first of these the dictation mentions is dropped from the report.
OMIT_ORDER = ("allergies", "medications", "diagnosis", "spo2", "temperature_c", "symptoms",
              "recommendations", "duration_days", "follow_up_days", "therapy", "fever")


def omit_one(transcript: str, report: dict) -> tuple[dict, str | None]:
    """Drop one dictated fact (set it to None) so the check must report it as MISSING. Never in a DOCX."""
    sents = sentences(transcript)
    for field in OMIT_ORDER:
        if report.get(field) in (None, []):
            continue
        dropped = {**report, field: None}
        if field == "medications":
            dropped["therapy"] = None  # the therapy line names the same drug; drop both or nothing is missing
        if any(f.field == field for f in missing(dropped, sents)):
            return dropped, field
    return report, None


def check(transcript: str, report: dict, inject_error: bool, omit_fact: bool = False) -> tuple[list[Fact], bool]:
    """-> (facts, whether an error was injected or a fact omitted)."""
    injected = None
    omitted = None
    if omit_fact:
        report, omitted = omit_one(transcript, report)
    if inject_error:  # simulated, for the demo: 96 -> 98, or flip a negation
        if report.get("spo2") is not None:
            report = {**report, "spo2": report["spo2"] + 2}
            injected = "spo2"
        elif report.get("fever") is not None:
            report = {**report, "fever": not report["fever"]}
            injected = "fever"

    sents = sentences(transcript)
    said = [s for s in sents if not question(transcript, s)]  # evidence; missing() still sees the questions
    facts = []
    for field, value in flatten({k: v for k, v in report.items() if k != "medications"}):
        rule = RULES.get(field.split("[")[0])
        f = rule(field, value, said) if rule else fact(field, value, Status.REVIEW_REQUIRED, reason="нема правило за ова поле")
        if field == injected:
            f.reason = f"симулирана грешка; {f.reason}"
        facts.append(f)
    meds = report.get("medications")
    if meds == []:
        facts.append(fact("medications", [], Status.REVIEW_REQUIRED, reason="нема правило за ова поле"))
    for i, med in enumerate(meds or []):
        facts += check_medication(i, med, said)
    plausible(facts, report)
    for field, pattern in (("symptoms", SYMPTOM), ("recommendations", REFERRAL_TO)):
        if report.get(field):  # None and [] are handled by missing() and check_entity
            facts += left_out(field, report[field], pattern, said)
    if report.get("recommendations"):
        covered = list(report["recommendations"]) + ([report["therapy"]] if report.get("therapy") else [])
        flagged = {f.span for f in facts if f.field == "recommendations"}  # left_out() saw the referral: one flag
        facts += [f for f in left_out_recommendations(covered, said) if f.span not in flagged]
    for f in facts:
        in_context(f, report)
    gaps = missing(report, sents)
    for f in gaps:
        if f.field == omitted or (omitted == "medications" and f.field == "therapy"):
            f.reason = f"симулиран пропуст; {f.reason}"
    return facts + gaps, injected is not None or omitted is not None


# The right sentence in the wrong context is not evidence: a green field the doctor never stated is worse than one
# more check. ponytail: word cues on the evidence sentence only; no parser for who / when / how sure.
CONTEXT = (
    (r"\b(?:можеби|веројатно|евентуално|можн[аео]?)\b|сомнев", "неизвесно во диктатот"),
    (r"\b(?:мајка(?:та)?|татко(?:то)?|сестра(?:та)?|брат(?:от)?|сопруг(?:от|а|ата)?|син(?:от)?|ќерка(?:та)?)\b"
     r"|семејн\w*\s+анамнез|во\s+семејството", "се однесува на друго лице"),
    (r"\b(?:претходно|порано|вчера|земал[аио]?)\b|прекин|откаж", "историски, прекинат или откажан податок"),
)


# Where a dictated diagnosis ends when Whisper drops the full stops: the next field or a comma.
NEXT_FIELD = r"терапиј|препорак|препорач|контрол|алерг|сатурац|пулс|притис|температур|[,;]"


def words(text: str) -> list[str]:
    return re.findall(r"\w+", normalise(text))


def shortened(base: str, value, norm: str, report: dict) -> str | None:
    """A diagnosis without dictated words, a therapy without a dictated drug: true but not the whole fact."""
    if not isinstance(value, str):
        return None
    have = words(value)
    if base == "diagnosis" and len(parts := re.split(r"дијагноз\w*", norm, maxsplit=1)) > 1:
        said = re.split(NEXT_FIELD, parts[1])[0]
        lost = [w for w in re.findall(r"[а-шѓќѕјљњџ]{4,}", said)
                if not any(same_word(w, h) or same_word(h, w) for h in have)]
        return f"дијагнозата е скратена: недостасува „{' '.join(lost)}“" if lost else None
    if base == "therapy":
        said = re.split(r"терапиј\w*", norm, maxsplit=1)[-1]
        have += [w for m in report.get("medications") or [] if isinstance(m, dict) for w in words(str(m.get("name", "")))]
        lost = [d for d in DRUGS if any(same_word(d, t) for t in re.findall(r"\w+", said))
                and not any(same_word(d, h) for h in have)]
        return f"терапијата не ги содржи сите диктирани лекови: {', '.join(lost)}" if lost else None
    return None


def in_context(f: Fact, report: dict) -> None:
    """SUPPORTED -> REVIEW_REQUIRED when the evidence sentence hedges, is about someone else or the past,
    negates the number („не е 96%“), gives the parameter twice, never says „алерг“ for an allergy,
    or holds more of the diagnosis or therapy than the report does."""
    if f.status != Status.SUPPORTED or not f.evidence:
        return
    norm, base = normalise(f.evidence), f.field.split("[")[0].split(".")[0]
    reasons = [why for pattern, why in CONTEXT if re.search(pattern, norm)]
    if base in NUMERIC and f.value is not None and not isinstance(f.value, bool):
        if any(num(m) == num(f.value) for m in re.findall(r"\bне\s+(?:е\s+|беше\s+)?(\d+(?:[.,]\d+)?)", norm)):
            reasons.append("негирана вредност")
        if NUMERIC[base][0] and len(re.findall(NUMERIC[base][1], norm)) > 1:  # keyword + number, twice
            reasons.append("повеќе вредности за ист параметар")
    if base == "allergies" and f.value != [] and not re.search(ANCHOR["allergies"], norm):
        reasons.append("реченицата не зборува за алергија")
    if short := shortened(base, f.value, norm, report):
        reasons.append(short)
    if base in ("allergies", "symptoms") and isinstance(f.value, str) and (sus := misheard(base, f.value)):
        reasons.append(f"„{sus[0]}“ не е познат збор, можна грешка при препознавање: „{sus[1]}“?")
    if reasons:
        f.status, f.reason = Status.REVIEW_REQUIRED, "; ".join(reasons)


def _hide(text: str) -> str:
    """Identifiers in the dictation -> tags, for the DOCX copy. Fails closed: unmaskable text is not written."""
    try:
        return MaskedText(text).apply_regex().text
    except Exception:  # noqa: BLE001
        return "[транскриптот не е вклучен: личните податоци не можеа безбедно да се скријат]"


def referred(report: dict) -> bool:
    return any(re.search(REFERRAL_TO, r.lower()) for r in report.get("recommendations") or [])


def role_facts(report: dict, role: str | None, facts: list[Fact]) -> list[Fact]:
    """What the doctor's role needs before export, as checks the doctor can confirm, never a hard stop.

    Матичен лекар: settles the case (diagnosis + therapy) or refers it (упат). Specialist: diagnosis + therapy or
    advice back to the GP. A field already flagged is not flagged twice."""
    if role not in ("general", "specialist") or (role == "general" and referred(report)):
        return []
    treated = report.get("therapy") or report.get("medications") or (role == "specialist" and report.get("recommendations"))
    why = ("специјалистички извештај: потребни се дијагноза и терапија или препорака" if role == "specialist"
           else "матичен лекар без упат: потребни се дијагноза и терапија, или упат до специјалист")
    flagged = {f.field.split("[")[0].split(".")[0] for f in facts if f.status != Status.SUPPORTED}
    return [fact(field, None, Status.REVIEW_REQUIRED, reason=why)
            for field, ok in (("diagnosis", report.get("diagnosis")), ("therapy", treated)) if not ok and field not in flagged]


MEASUREMENTS = ("temperature_c", "spo2", "pulse_bpm", "bp_systolic", "bp_diastolic")


def required_facts(report: dict, facts: list[Fact]) -> list[Fact]:
    """The minimum every report holds before it goes out, whatever was dictated: a diagnosis, at least one
    measurement, the temperature when there is fever, how often each drug is taken, and a plan (recommendation
    or follow-up). Missing -> MISSING: the doctor fills it in, it is never ticked away.
    ponytail: one minimum for every specialty; a clinician should set it per specialty."""
    need = []
    if not (report.get("diagnosis") or "").strip():
        need.append(("diagnosis", "дијагноза"))
    if report.get("fever") is True and report.get("temperature_c") is None:  # the temperature is the measurement
        need.append(("temperature_c", "измерена температура кога има треска"))
    elif all(report.get(k) is None for k in MEASUREMENTS):
        need.append(("measurements", "барем едно мерење (температура, сатурација, пулс или притисок)"))
    for i, med in enumerate(report.get("medications") or []):
        if isinstance(med, dict) and not (med.get("frequency") or "").strip():
            need.append((f"medications[{i}].frequency", "колку често се зема лекот"))
    if not report.get("recommendations") and report.get("follow_up_days") is None:
        need.append(("recommendations", "препорака или контрола"))
    flagged = {f.field for f in facts if f.status != Status.SUPPORTED}
    return [fact(field, None, Status.MISSING, reason=f"задолжително за извештај: {what}")
            for field, what in need if field not in flagged]


@router.post("/verify")
def verify(body: VerifyRequest) -> VerifyResponse:
    report = body.report.model_dump()
    facts, injected = check(body.transcript, report, body.inject_error, body.omit_fact)
    from app.routers.document import document_facts  # here: document.py imports this module
    facts += document_facts(report, body.document, facts)
    facts += required_facts(report, facts)
    return VerifyResponse(facts=facts + role_facts(report, body.role, facts), source="injected" if injected else "live")


# Patient identifiers that must never reach the hospital record through a clinical field.
# Generic capitalised words and dates are left out on purpose: drug brands and follow-up dates are clinical.
PII = {"ID": "ЕМБГ / матичен број", "PHONE": "телефон", "EMAIL": "е-пошта", "ADDRESS": "адреса"}


def personal_data(report: dict) -> list[str]:
    """Clinical fields that carry patient identifiers or masking tags -> ["therapy: телефон", ...]. Never edits."""
    found = []
    for field, value in flatten(report):
        texts = value.values() if isinstance(value, dict) else [value]
        for text in (t for t in texts if isinstance(t, str)):
            kinds = [label for kind, pattern in _PATTERNS if (label := PII.get(kind)) and pattern.search(text)]
            # _NAME also masks „д-р Петровски“; a referral to a named doctor is not a patient identifier.
            if any(not re.match(r"(?i)д-р|доктор", m[0]) for m in _NAME.finditer(text)):
                kinds.append("име на пациент")
            if _TAG.search(text):
                kinds.append("маскирана ознака (" + _TAG.search(text)[0] + ")")
            found += [f"{field}: {k}" for k in dict.fromkeys(kinds)]
    return found


MUST_FIX = (Status.CONTRADICTED, Status.MISSING)
# ponytail: one third, set from the demo samples and the holdout, not clinically; tune with doctors.
MAX_DOUBT = 1 / 3


@router.post("/export")
def export(body: ExportRequest):
    if all(v is None for v in body.report.model_dump().values()):
        raise HTTPException(409, "Празен извештај.")
    # Data protection: a report with patient identifiers in its fields is never entered into the hospital record.
    # Not acknowledgeable on purpose: the doctor removes them in the report, the server never edits.
    if leaks := personal_data(body.report.model_dump()):
        raise HTTPException(409, "Лични податоци во извештајот, не се внесува во болничкиот систем. "
                                 f"Отстранете ги: {'; '.join(leaks)}")
    # A simulated error is for the demo screen only: its facts describe a value the report does not hold.
    if body.source == "injected":
        raise HTTPException(409, "Симулираната грешка не се извезува. Исклучете „Внеси грешка“.")
    # Never trust the client's facts: re-verify. A contradiction or an omission is fixed (in the report, or in the
    # transcript when Whisper misheard), never ticked away; only doubts get the doctor's "Потврдувам".
    report = body.report.model_dump()
    facts, _ = check(body.transcript, report, False)
    from app.routers.document import FROM_DOC, document_facts, trusted  # here: document.py imports this module
    conflicts = document_facts(report, body.document, facts)  # also marks undictated facts the document names
    checked = len(facts)  # the threshold below judges the draft, not the completeness checks
    facts += required_facts(report, facts)
    to_fix = [f.field for f in facts if f.status in MUST_FIX]
    if to_fix:
        raise HTTPException(409, f"Поправете ги во извештајот или транскриптот, не се потврдуваат: {', '.join(to_fix)}")
    # A fact the previous document names has (older) evidence: a tick, but not a doubt about the draft.
    doubts = sum(f.status != Status.SUPPORTED and not (f.reason or "").startswith(FROM_DOC) for f in facts[:checked])
    if doubts > MAX_DOUBT * checked:  # role checks below are about completeness, not counted here
        raise HTTPException(409, f"Нацртот е премногу несигурен ({doubts} од {checked} полиња означени). "
                                 "Диктирајте повторно или поправете ги полињата.")
    facts += conflicts + role_facts(report, body.role, facts)
    unconfirmed = [f.field for f in facts if f.status != Status.SUPPORTED and f.field not in body.acknowledged]
    if unconfirmed:
        raise HTTPException(409, f"Непотврдени полиња: {', '.join(unconfirmed)}")

    approved = body.model_copy(update={"facts": facts})
    # Hash the approved data, not the .docx bytes: python-docx stamps timestamps, so those change every export.
    digest = hashlib.sha256(approved.model_dump_json().encode()).hexdigest()
    now = datetime.now(timezone.utc)
    report_id = f"DM-{now:%Y%m%d}-{digest[:8]}"  # from the hash: no counter, no storage; same data, same day -> same ID

    content = docx_report.build(
        report=body.report.model_dump(), facts=facts, transcript_hidden=_hide(body.transcript),
        used_document=trusted(body.document) is not None,
        original_hidden=_hide(body.transcript_original)
        if body.transcript_original and body.transcript_original.strip() != body.transcript.strip() else None,
        doctor=body.doctor, patient=body.patient, source=body.source, acknowledged=body.acknowledged,
        report_source=body.report_source, role=body.role, referred=referred(report),
        report_id=report_id, digest=digest, now=now, hide=_hide)
    return Response(
        content,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": "attachment; filename=izvestaj.docx", "X-SHA256": digest, "X-Report-Id": report_id},
    )
