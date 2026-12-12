"""L4: што пишува VEZILKA Whisper за латински медицински термини во македонски диктат.

    pip install edge-tts imageio-ffmpeg openai rapidfuzz
    VEZILKA_API_KEY=... python eval/tools/latin_asr.py [папка]   # стандардно eval/latin (L2); пробата е во eval/latin_probe

Влез: <id>.json = {"id": "...", "text": "диктат со латински термини", "terms": ["dyspnoea", ...] или [["dyspnoea", "диспноа"], ...],
                    "say": "истиот диктат, термините фонетски на кирилица (диспноа)"}
       "say" е она што го чита TTS (ист глас како eval/asr: Microsoft neural mk-MK). Без него TTS ја
       чита латиницата со англиски изговор („хајпортеншио“), што лекар не го прави.
Излез: eval/asr/latin_whisper/<id>.txt   излезот од Whisper
       eval/asr/latin_whisper/table.md   термин -> што напиша Whisper -> латиница / кирилица / погрешно

Ограничување: TTS чита латиница со македонски изговор, како што често зборуваат и лекарите,
но не е човечки глас. Бројките се пријавуваат одвоено од човечките снимки.
"""
import asyncio
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from rapidfuzz import fuzz

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_dataset import ffmpeg_exe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "asr" / "latin_whisper"
VOICE = "mk-MK-AleksandarNeural"

# Latin -> Macedonian Cyrillic as a doctor would write it; only to recognise a transliteration.
DIGRAPHS = [("ae", "е"), ("oe", "е"), ("ph", "ф"), ("th", "т"), ("ch", "х"), ("qu", "кв"), ("ci", "ци"),
            ("ce", "це"), ("cy", "ци"), ("ti", "ци"), ("sch", "сх")]
LETTERS = dict(zip("abcdefghijklmnopqrstuvwyz", "абкдефгхијклмнопкрстувwиз")) | {"w": "в", "x": "кс"}


def to_cyrillic(latin: str) -> str:
    s = latin.lower()
    for a, b in sorted(DIGRAPHS, key=lambda d: -len(d[0])):
        s = s.replace(a, b)
    return "".join(LETTERS.get(c, c) for c in s)


def classify(term: str, output: str, cyr: str | None = None) -> tuple[str, str]:
    """-> (what Whisper wrote, латиница | кирилица, точно | кирилица, со грешка | погрешно).

    cyr: the expected Cyrillic spelling (as in "say"); without it a rough transliteration is used."""
    low = output.lower()
    cyr = (cyr or to_cyrillic(term)).lower()
    if term.lower() in low:
        return term, "латиница"
    n = len(term.split())
    words = re.findall(r"[\wѓќѕјљњџ]+", low)
    windows = [" ".join(words[i:i + k]) for k in range(1, n + 2) for i in range(len(words) - k + 1)] or [low]
    glued = lambda a, b: fuzz.ratio(a.replace(" ", ""), b.replace(" ", ""))  # noqa: E731  „прорената“
    sim = lambda a, w: max(fuzz.ratio(a, w), glued(a, w))  # noqa: E731
    best = max(windows, key=lambda w: max(sim(term.lower(), w), sim(cyr, w)))
    if best == cyr:
        return best, "кирилица, точно"
    if sim(cyr, best) >= 75:
        return best, "кирилица, со грешка"
    if sim(term.lower(), best) >= 75:
        return best, "латиница (со грешка)"
    return best, "погрешно"


async def synth(text: str, mp3: Path):
    import edge_tts
    await edge_tts.Communicate(text, VOICE).save(str(mp3))


def whisper(wav: Path) -> str:
    from openai import OpenAI
    client = OpenAI(base_url="https://litellm.vezilka.ai/v1", api_key=os.environ["VEZILKA_API_KEY"])
    with open(wav, "rb") as f:
        return client.audio.transcriptions.create(model="whisper", file=f).text.strip()


def main():
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "latin"
    OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    for p in sorted(src.glob("*.json")):
        c = json.loads(p.read_text(encoding="utf-8"))
        mp3, wav, txt = OUT / f"{c['id']}.mp3", OUT / f"{c['id']}.wav", OUT / f"{c['id']}.txt"
        if not txt.exists():
            asyncio.run(synth(c.get("say", c["text"]), mp3))
            subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(mp3),
                            "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", str(wav)], check=True)
            txt.write_text(whisper(wav), encoding="utf-8")
            mp3.unlink(missing_ok=True)
            wav.unlink(missing_ok=True)  # audio is reproducible from the text; keep only Whisper's output
        out = txt.read_text(encoding="utf-8")
        print(f"== {c['id']}\n   диктат:  {c['text']}\n   whisper: {out}")
        for t in c["terms"]:
            lat, cyr = (t, None) if isinstance(t, str) else t
            rows.append((c["id"], lat, *classify(lat, out, cyr)))

    counts = {k: sum(r[3].startswith(k) for r in rows)
              for k in ("латиница", "кирилица, точно", "кирилица, со грешка", "погрешно")}
    lines = ["| Диктат | Латински термин | Whisper напиша | Како |", "|---|---|---|---|"]
    lines += [f"| {i} | {t} | {w} | {k} |" for i, t, w, k in rows]
    lines += ["", f"Вкупно {len(rows)} термини: " + ", ".join(f"{k} {v}" for k, v in counts.items()) + "."]
    (OUT / "table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
