"""Македонски броеви со зборови → цифри.

VEZILKA Whisper MK враќа „деведесет и шест проценти“, а Moonshine „96%“.
Оваа функција ги изедначува, за WER и за Verification Engine (Numerical Consistency).

    >>> words_to_digits("сатурација деведесет и шест проценти")
    'сатурација 96 проценти'
    >>> words_to_digits("температура триесет и осум запирка пет")
    'температура 38,5'
"""
import re

UNITS = {"нула": 0, "еден": 1, "една": 1, "едно": 1, "два": 2, "две": 2, "три": 3, "четири": 4,
         "пет": 5, "шест": 6, "седум": 7, "осум": 8, "девет": 9}
TEENS = {"десет": 10, "единаесет": 11, "дванаесет": 12, "тринаесет": 13, "четиринаесет": 14,
         "петнаесет": 15, "шеснаесет": 16, "седумнаесет": 17, "осумнаесет": 18, "деветнаесет": 19}
TENS = {"дваесет": 20, "триесет": 30, "четириесет": 40, "педесет": 50, "шеесет": 60,
        "седумдесет": 70, "осумдесет": 80, "деведесет": 90}
HUNDS = {"сто": 100, "двесте": 200, "триста": 300, "четиристотини": 400, "петстотини": 500,
         "шестотини": 600, "шестстотини": 600, "седумстотини": 700, "осумстотини": 800,
         "деветстотини": 900}
THOUSAND = {"илјада", "илјади"}
DECIMAL = {"запирка", "цело", "цели"}
CLASS = {**{w: 1 for w in UNITS}, **{w: 1 for w in TEENS}, **{w: 2 for w in TENS}, **{w: 3 for w in HUNDS}}
VALUE = {**UNITS, **TEENS, **TENS, **HUNDS}


def _parse(tok: list[str], i: int):
    """Чита еден број од позиција i. Враќа (вредност, нова позиција) или None."""
    total, cur, top, j = 0, 0, 5, i
    while j < len(tok):
        w = tok[j]
        if w == "и" and (cur or total) and j + 1 < len(tok) and CLASS.get(tok[j + 1], 9) < top:
            j += 1
            continue
        if w in THOUSAND and (cur or j == i):
            total += (cur or 1) * 1000
            cur, top = 0, 4
            j += 1
            continue
        c = CLASS.get(w)
        if c is None or c >= top:
            break
        cur += VALUE[w]
        top = 0 if w in UNITS or w in TEENS else c   # единици/тинејџери го завршуваат бројот
        j += 1
    if j == i or (tok[j - 1] == "и"):
        return None
    return total + cur, j


def words_to_digits(text: str) -> str:
    tok = text.split()
    out, i = [], 0
    while i < len(tok):
        raw = tok[i]
        core = raw.strip(".,;:!?").lower()
        lead = re.match(r"^\W*", raw).group()
        r = _parse([t.strip(".,;:!?").lower() for t in tok], i) if core in VALUE or core in THOUSAND else None
        if not r:
            out.append(raw)
            i += 1
            continue
        val, j = r
        s = str(val)
        # децимала: „... запирка пет“ / „... цело пет“
        if j + 1 < len(tok) and tok[j].strip(".,").lower() in DECIMAL:
            d = _parse([t.strip(".,;:!?").lower() for t in tok], j + 1)
            if d:
                s += "," + str(d[0])
                j = d[1]
        trail = re.search(r"[.,;:!?]*$", tok[j - 1]).group()
        out.append(lead + s + trail)
        i = j
    return merge_mixed(" ".join(out))


def merge_mixed(text: str) -> str:
    """Whisper MK понекогаш меша цифри и зборови: „30 и 8,5“ = 38,5; „90 и 8“ = 98; „100 и 65“ = 165.

    Се спојува само десетка+„и“+единица (или стотка+„и“+1–2 цифри), бидејќи така се кажува бројот.
    """
    text = re.sub(r"\b([1-9]00) и ([1-9]\d?)(?=[,.]\d|\b)", lambda m: str(int(m[1]) + int(m[2])), text)
    return re.sub(r"\b([1-9]?[2-9]0) и ([1-9])(?=[,.]\d|\b)", lambda m: str(int(m[1]) + int(m[2])), text)


def normalize_for_wer(text: str) -> str:
    """Иста форма за референца и хипотеза: броеви, %, ЕМБГ кажан цифра по цифра."""
    t = words_to_digits(text.lower())
    t = t.replace("%", " проценти").replace("процента", "проценти")
    t = re.sub(r"\bпроцент\b", "проценти", t)
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)
    t = re.sub(r"[^\w\s.]", " ", t)
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)
    # ЕМБГ/телефон кажан цифра по цифра: „1 4 0 3 ...“ → „1403...“ (само низи од 3+ поединечни цифри)
    t = re.sub(r"\b\d(?:\s+\d\b){2,}", lambda m: m.group().replace(" ", ""), t)
    return re.sub(r"\s+", " ", t).strip()


if __name__ == "__main__":
    tests = {
        "сатурација деведесет и шест проценти": "сатурација 96 проценти",
        "кашлица пет дена, пулс осумдесет и два.": "кашлица 5 дена, пулс 82.",
        "температура триесет и осум запирка пет": "температура 38,5",
        "притисок сто и шеесет и пет на сто": "притисок 165 на 100",
        "фуросемид четириесет милиграми": "фуросемид 40 милиграми",
        "две илјади и дваесет и шест": "2026",
        "една недела и три дена": "1 недела и 3 дена",
        "нема покачена температура": "нема покачена температура",
        "хемоглобин деведесет и осум грама": "хемоглобин 98 грама",
        "двесте и педесет": "250",
        "температура 30 и 8,5 три дена": "температура 38,5 3 дена",   # вистински излез од Whisper MK
        "хемоглобин 90 и 8 грама": "хемоглобин 98 грама",            # вистински излез од Whisper MK
        "притисок 100 и 65 на 100": "притисок 165 на 100",
        "пулс 80 и сатурација 96": "пулс 80 и сатурација 96",
    }
    bad = 0
    for k, v in tests.items():
        got = words_to_digits(k)
        ok = got == v
        bad += not ok
        print("OK " if ok else "ERR", k, "→", got, "" if ok else f"(очекувано: {v})")
    print(normalize_for_wer("ЕМБГ еден четири нула три. Сатурација 96%"))
    raise SystemExit(bad)
