"""Синтетички (TTS) снимки за DictaMed-MK, во три аудиоуслови.

    pip install edge-tts imageio-ffmpeg
    python eval/tools/make_tts.py

Гласови: mk-MK-AleksandarNeural и mk-MK-MarijaNeural (Microsoft neural TTS).
Се праќа само измислениот текст од fixtures, без лични податоци.

Излез:
    eval/tts/clean/DM_xxx.wav   чисто, 16 kHz моно
    eval/tts/noisy/DM_xxx.wav   + кафеав шум (како амбуланта/вентилација)
    eval/tts/phone/DM_xxx.wav   телефонски опсег 300–3400 Hz, 8 kHz → 16 kHz

ВАЖНО: ова е синтетички говор. Во евалуацијата пријавувајте го одвоено од човечките снимки.
"""
import asyncio
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_dataset import ffmpeg_exe  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "fixtures"
TTS = ROOT / "tts"
VOICES = ["mk-MK-AleksandarNeural", "mk-MK-MarijaNeural"]


def tts_text(t: str) -> str:
    # ЕМБГ и телефони се читаат цифра по цифра, како што би ги кажал доктор
    return re.sub(r"\d{9,}", lambda m: " ".join(m.group()), t)


def ff(*args):
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", *args], check=True)


async def synth(text: str, voice: str, out: Path):
    import edge_tts
    await edge_tts.Communicate(text, voice).save(str(out))


def main():
    for d in ("_mp3", "clean", "noisy", "phone"):
        (TTS / d).mkdir(parents=True, exist_ok=True)
    meta = []
    for i, p in enumerate(sorted(FIX.glob("DM_*.json"))):
        c = json.loads(p.read_text(encoding="utf-8"))
        cid, voice = c["id"], VOICES[i % 2]
        mp3 = TTS / "_mp3" / f"{cid}.mp3"
        if not mp3.exists():
            asyncio.run(synth(tts_text(c["reference_transcript"]), voice, mp3))
        clean, noisy, phone = (TTS / k / f"{cid}.wav" for k in ("clean", "noisy", "phone"))
        ff("-i", str(mp3), "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", str(clean))
        ff("-i", str(clean), "-f", "lavfi", "-i", "anoisesrc=color=brown:amplitude=0.08:sample_rate=16000",
           "-filter_complex", "[0][1]amix=inputs=2:duration=first:weights='1 0.7':normalize=0",
           "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", str(noisy))
        ff("-i", str(clean), "-af", "highpass=f=300,lowpass=f=3400,aresample=8000,aresample=16000",
           "-ac", "1", "-sample_fmt", "s16", str(phone))
        meta.append({"id": cid, "voice": voice, "synthetic_audio": True})
        print(cid, voice)
    (TTS / "voices.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
