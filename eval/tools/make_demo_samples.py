"""Demo audio + cached Whisper transcripts for the app's "Пробај со пример" buttons.

    pip install edge-tts imageio-ffmpeg openai
    $env:VEZILKA_API_KEY = "..."
    python eval/tools/make_demo_samples.py            # all fixtures in samples/fixtures
    python eval/tools/make_demo_samples.py --no-tts   # keep existing samples/audio (e.g. your own recordings)

Reads   samples/fixtures/DM_00x.json (the app's shared fixtures)
Writes  samples/audio/DM_00x.wav   synthetic voice (Microsoft neural TTS, mk-MK), 16 kHz mono
        samples/cache/DM_00x.txt   REAL VEZILKA Whisper output for that audio, served by /transcribe as source="cached"

Replace samples/audio/*.wav with human recordings and rerun with --no-tts to refresh the cache.
"""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_dataset import to_wav  # noqa: E402
from make_tts import VOICES, synth, tts_text  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
FIX, AUDIO, CACHE = REPO / "samples" / "fixtures", REPO / "samples" / "audio", REPO / "samples" / "cache"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-tts", action="store_true")
    ap.add_argument("--model", default="whisper")
    a = ap.parse_args()

    from openai import OpenAI
    client = OpenAI(base_url="https://litellm.vezilka.ai/v1", api_key=os.environ["VEZILKA_API_KEY"], timeout=300)
    AUDIO.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)

    for i, p in enumerate(sorted(FIX.glob("DM_*.json"))):
        c = json.loads(p.read_text("utf-8"))
        cid, wav = c["id"], AUDIO / f"{c['id']}.wav"
        if not a.no_tts:
            mp3 = AUDIO / f"{cid}.mp3"
            asyncio.run(synth(tts_text(c["reference_transcript"]), VOICES[i % 2], mp3))
            to_wav(mp3, wav)
            mp3.unlink()
        with open(wav, "rb") as f:
            text = client.audio.transcriptions.create(model=a.model, file=f).text.strip()
        (CACHE / f"{cid}.txt").write_text(text + "\n", "utf-8")
        print(f"{cid}: {text}")


if __name__ == "__main__":
    main()
