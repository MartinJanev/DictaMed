"""Request-local pseudonyms. The reverse mapping never crosses the API boundary."""

import re
from dataclasses import dataclass, field

from app.reporting import terminology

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
            if kind == "PERSON":
                self.text = pattern.sub(self._person_or_medical, self.text)
            else:
                self.text = pattern.sub(lambda m, kind=kind: self._tag(kind, m[0]), self.text)
        return self

    def _person_or_medical(self, m):
        """2-3 capitalised words are a name, unless medical words split them into runs shorter than 2.

        "Терапија Пантопразол" or "Изолиран Хеликобактер" is a sentence start + a medical term, not a
        person. A surname shape anywhere keeps the whole match masked: a known term inside a name or an
        address is never unmasked."""
        words = list(re.finditer(r"\S+", m[0]))
        if any(terminology.looks_like_surname(w[0]) for w in words):
            return self._tag("PERSON", m[0])
        text, base = self.text, m.start()
        medical = [
            terminology.is_medical(w[0], text[: base + w.start()], text[base + w.end():]) for w in words
        ]
        if not any(medical):
            return self._tag("PERSON", m[0])
        out, run = [], []
        def flush():
            if len(run) >= 2:
                out.append(self._tag("PERSON", " ".join(run)))
            else:
                out.extend(run)
            run.clear()
        for w, is_med in zip(words, medical):
            if is_med:
                flush()
                out.append(w[0])
            else:
                run.append(w[0])
        flush()
        return m[0][: words[0].start()] + " ".join(out) + m[0][words[-1].end():]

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
            # A role word is not an identifier; a medical term in medical context is not a person.
            # Ambiguous or surname-shaped entities fall through and are masked (fail safe).
            where = self.text.casefold().find(value.strip().casefold())
            if terminology.is_role_only(value) or (
                where >= 0
                and len(value.split()) == 1
                and terminology.is_medical(
                    value, self.text[:where], self.text[where + len(value.strip()):]
                )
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
        if not residual.strip() or any(
            pattern.search(residual) for kind, pattern in _PATTERNS if kind != "PERSON"
        ):
            raise ValueError("Потребен е преглед на личните податоци.")
        # The same name rule as masking: a capitalised run left only because medical words split it.
        probe = MaskedText(residual)
        if _PATTERNS[-1][1].sub(probe._person_or_medical, residual) != residual:
            raise ValueError("Потребен е преглед на личните податоци.")
        if re.search(
            r"\d{6,}|@|(?i:\b(?:ембг|телефон|мобилен|адреса|име и презиме)\b)\s*[:=]?\s*(?!\[)[\w+]",
            self.text,
        ):
            raise ValueError("Преостанат идентификатор.")
        if any(raw.casefold() in residual.casefold() for raw in self._mapping.values()):
            raise ValueError("Нецелосно маскирање.")
        return self.text
