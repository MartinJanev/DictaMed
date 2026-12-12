"""Member 2. Local medical terminology layer, v1: decides medical vs personal for capitalised words.

Interface (stable, so a versioned dictionary or ATC/ICD import can replace the lists later):
    is_medical(token, before, after) -> bool   one word in its sentence context
    is_role_only(text) -> bool                 "Пациентката", "Лекар д-р": a role, not an identifier
    looks_like_surname(token) -> bool          Macedonian surname shape: never unmasked

Rules are deliberately one-sided: a word becomes "medical" only on positive evidence (dictionary,
INN stem, microorganism, dose right after it, eponym context) and never if it has a surname shape.
Anything ambiguous stays masked. Nothing here is used to diagnose; it only keeps clinical words
visible to the report generator.
"""

import re

VERSION = "mk-terms-1"

# Small seed dictionary; INN stems below cover unseen drugs of the same class.
DRUGS = {
    "пеницилин", "амоксицилин", "амоксиклав", "ампицилин", "азитромицин", "кларитромицин",
    "цефтриаксон", "цефуроксим", "ципрофлоксацин", "доксициклин", "метронидазол", "аспирин",
    "парацетамол", "ибупрофен", "диклофенак", "бисопролол", "метопролол", "амлодипин", "лизиноприл",
    "еналаприл", "рамиприл", "лосартан", "валсартан", "аторвастатин", "розувастатин", "метформин",
    "инсулин", "левотироксин", "пантопразол", "омепразол", "есомепразол", "фуросемид", "варфарин",
    "хепарин", "еноксапарин", "салбутамол", "будесонид", "преднизон", "преднизолон", "дексаметазон",
    "монтелукаст", "цетиризин", "лоратадин", "клопидогрел", "ривароксабан", "апиксабан", "дабигатран",
}
DRUG_STEMS = (
    "празол", "цилин", "мицин", "циклин", "флоксацин", "статин", "прил", "сартан", "олол",
    "дипин", "формин", "глиптин", "глифлозин", "тидин", "нидазол", "коназол", "лукаст", "сетрон",
    "триптан", "парин", "профен", "семид", "тиазид", "низон", "низолон", "метазон", "азепам",
    "цетамол", "ксабан", "гатран", "сонид", "терол", "тропиум", "фенак", "оксетин", "пиридон",
)
DRUG_PREFIXES = ("цеф",)  # cephalosporins: цефтриаксон, цефуроксим, цефалексин
MICROBES = (
    "хеликобактер", "стрептокок", "стафилокок", "ешерихија", "клебсиела", "псеудомонас", "кандида",
    "микоплазма", "хламидија", "салмонела", "клостридиум", "ентерокок", "пнеумокок", "легионела",
    "листерија", "шигела", "кампилобактер", "хемофилус", "мораксела", "аспергилус",
)
ROLES = {
    "пациент", "пациентот", "пациентка", "пациентката", "пациентик", "лекар", "лекарот", "лекарка",
    "доктор", "докторот", "докторка", "д-р", "др", "сестра", "сестрата", "болен", "болниот", "болната",
    "медицинска", "специјалист", "специјализант",
}

_SURNAME = re.compile(r"(?:ски|ска|цки|цка|ов|ова|ев|ева|иќ|ић)$")
_DOSE_AFTER = re.compile(
    r"^\s*(?:[\w-]+\s+)?\d+(?:[.,]\d+)?\s*"
    r"(?:мг|mg|милиграм\w*|мл|ml|грам\w*|g\b|mcg|микрограм\w*|iu\b|ие\b|единиц\w*|таблет\w*|капсул\w*)",
    re.IGNORECASE,
)
_EPONYM_BEFORE = re.compile(r"(?:синдром|болест|болеста|знак|тест)\s+на\s*$", re.IGNORECASE)


def looks_like_surname(token: str) -> bool:
    return bool(_SURNAME.search(token.casefold().strip(".,;:")))


def is_medical(token: str, before: str = "", after: str = "") -> bool:
    word = token.casefold().strip(".,;:")
    if not word or looks_like_surname(word):
        return False
    if word in DRUGS or word.endswith(DRUG_STEMS) or word.startswith(DRUG_PREFIXES):
        return True
    if word.startswith(MICROBES):
        return True
    return bool(_DOSE_AFTER.match(after) or _EPONYM_BEFORE.search(before))


def is_role_only(text: str) -> bool:
    words = [w.strip(".,;:") for w in text.casefold().split()]
    return bool(words) and all(w in ROLES for w in words)
