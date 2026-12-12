"""Request-local pseudonyms. The reverse mapping never crosses the API boundary."""

import re
from dataclasses import dataclass, field

_PATTERNS = (
    ("EMAIL", re.compile(r"[\w.+-]+@[\w.-]+\.\w+")),
    ("ID", re.compile(r"(?<!\d)(?:\d[ -]?){12}\d(?!\d)")),
    ("DATE", re.compile(r"(?<!\d)(?:\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}-\d\d-\d\d)(?!\d)")),
    (
        "PHONE",
        re.compile(r"(?<!\d)(?:(?:\+|00)389[\s-]?(?:\(0\))?|0)[\s-]?[2374](?:[ /-]?\d){7}(?!\d)"),
    ),
    (
        "ADDRESS",
        # „ул.“, „бул.“ and „бр.“ are abbreviations inside one address, not the end of it.
        re.compile(
            r"(?i)\b(?:улица|ул\.|булевар|бул\.|адреса|живее (?:во|на))\s*:?\s*"
            r"(?:(?:ул|бул|бр|бб)\.|[^,\n;.])+"
        ),
    ),
    (
        "PERSON",
        re.compile(
            r"\b(?:[А-ШЃЌЅЈЉЊЏA-Z][а-шѓќѕјљњџa-z]+[ \t]+){1,2}[А-ШЃЌЅЈЉЊЏA-Z][а-шѓќѕјљњџa-z]+\b"
        ),
    ),
)
_NAME = re.compile(
    r"(?i:\b(?:пациент(?:от|ка(?:та)?)?|име(?: и презиме)?|се вика|д-р|доктор(?:от)?))"
    # A name after the label, also in capitals as forms print it („ПАЦИЕНТ: АНА СТОЈАНОВА“).
    r"[ \t]*:?[ \t]+((?:[А-ШЃЌЅЈЉЊЏA-Z](?:[а-шѓќѕјљњџa-z]+|[А-ШЃЌЅЈЉЊЏA-Z]+))"
    r"(?:[ \t]+[А-ШЃЌЅЈЉЊЏA-Z](?:[а-шѓќѕјљњџa-z]+|[А-ШЃЌЅЈЉЊЏA-Z]+)){0,2})"
)
_TAG = re.compile(r"\[[A-Z]+_\d+\]")


@dataclass(repr=False)
class MaskedText:
    text: str
    _mapping: dict[str, str] = field(default_factory=dict, repr=False)

    def _tag(self, kind, raw):
        for token, value in self._mapping.items():
            if value == raw:
                return token
        index = 1
        while f"[{kind}_{index}]" in self.text or f"[{kind}_{index}]" in self._mapping:
            index += 1
        token = f"[{kind}_{index}]"
        self._mapping[token] = raw
        return token

    def apply_regex(self):
        if _TAG.search(self.text):
            raise ValueError("Влезот содржи резервирана ознака.")
        self.text = _NAME.sub(
            lambda m: m[0][: m.start(1) - m.start()] + self._tag("PERSON", m[1]), self.text
        )
        for kind, pattern in _PATTERNS:
            self.text = pattern.sub(lambda m, kind=kind: self._tag(kind, m[0]), self.text)
        return self

    def apply_entities(self, entities):
        if not isinstance(entities, list):
            raise TypeError("Се очекува листа на ентитети.")
        replacements = []
        for entity in entities:
            if not isinstance(entity, dict):
                raise TypeError("Непознат формат на ентитет.")
            label = entity.get("label") or entity.get("type") or entity.get("entity_group")
            if not isinstance(label, str) or not label.strip():
                raise ValueError("Неважечка ознака.")
            label = label.strip().casefold()
            value = entity.get("text") or entity.get("word")
            if not label or not isinstance(value, str) or not value.strip():
                raise ValueError("Недостига тип или текст на ентитетот.")
            if "start" in entity or "end" in entity:
                start, end = entity.get("start"), entity.get("end")
                if (
                    type(start) is not int
                    or type(end) is not int
                    or not 0 <= start < end <= len(self.text)
                    or self.text[start:end].strip().casefold() != value.strip().casefold()
                ):
                    raise ValueError("Несовпаѓање на позицијата на ентитетот.")
                # GLiNER sometimes reports PERSON_1 inside the generated [PERSON_1].
                # Only ignore a verified span entirely contained in our own tag.
                if any(
                    tag.start() <= start and end <= tag.end() and tag[0] in self._mapping
                    for tag in _TAG.finditer(self.text)
                ):
                    continue
            kind = {
                "person": "PERSON",
                "per": "PERSON",
                "name": "PERSON",
                "лице": "PERSON",
                "organization": "ORG",
                "organisation": "ORG",
                "org": "ORG",
                "location": "LOC",
                "loc": "LOC",
                "gpe": "LOC",
                "локација": "LOC",
            }.get(label, "ENTITY")
            replacements.append((value.strip(), kind))
        for value, kind in sorted(replacements, key=lambda pair: -len(pair[0])):
            if _TAG.fullmatch(value) and value in self._mapping:
                continue
            pattern = re.compile(r"(?<!\w)" + re.escape(value) + r"(?!\w)", re.IGNORECASE)
            parts = re.split(r"(\[[A-Z]+_\d+\])", self.text)
            if not any(pattern.search(part) for part in parts[::2]):
                if any(value.casefold() in raw.casefold() for raw in self._mapping.values()):
                    continue
                raise ValueError("Ентитетот не може да се лоцира.")
            for i in range(0, len(parts), 2):
                parts[i] = pattern.sub(lambda m, kind=kind: self._tag(kind, m[0]), parts[i])
            self.text = "".join(parts)
        return self

    def checked_text(self):
        residual = _TAG.sub(" ", self.text)
        if not residual.strip() or any(pattern.search(residual) for _, pattern in _PATTERNS):
            raise ValueError("Потребен е преглед на личните податоци.")
        if re.search(
            r"\d{6,}|@|(?i:\b(?:ембг|телефон|мобилен|адреса|име и презиме)\b)\s*[:=]?\s*(?!\[)[\w+]",
            self.text,
        ):
            raise ValueError("Преостанат идентификатор.")
        if any(raw.casefold() in residual.casefold() for raw in self._mapping.values()):
            raise ValueError("Нецелосно маскирање.")
        return self.text
