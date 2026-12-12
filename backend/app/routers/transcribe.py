# OWNER: Member 1 (Lamp). Audio -> transcript.
"""POST /transcribe  (multipart)

    audio      recording from the browser (webm/wav/m4a...), optional
    sample_id  "DM_001".."DM_003" for the "Пробај со пример" buttons, optional

Response: Transcript {transcript, source}
    source="live"    real call to VEZILKA Whisper
    source="cached"  stored Whisper output from samples/cache/DM_00x.txt:
                     - always for a sample button without audio (the jury never waits in the gateway queue)
                     - as a fallback when the gateway fails and a sample_id was sent
"""
import os
import re
import subprocess
import tempfile
import wave
from pathlib import Path
from shutil import which

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from app import vezilka
from app.samples import ROOT
from app.schema import Transcript

router = APIRouter()

CACHE = ROOT / "samples" / "cache"
ASR_MODEL = os.environ.get("ASR_MODEL", "whisper")
WINDOW_S = 30   # Whisper listens in 30 s windows
CHUNK_S = 28


def cached_transcript(sample_id: str | None) -> str | None:
    if not sample_id or not re.fullmatch(r"DM_\d{3}", sample_id):  # no ../ in the path
        return None
    p = CACHE / f"{sample_id}.txt"
    return p.read_text("utf-8").strip() if p.exists() else None


def _ffmpeg() -> str:
    exe = which("ffmpeg")
    if exe:
        return exe
    try:  # local dev without system ffmpeg: pip install imageio-ffmpeg
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        raise RuntimeError("ffmpeg is not installed")


def _to_wav(src: Path, dst: Path) -> float:
    subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-i", str(src),
                    "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", str(dst)], check=True)
    with wave.open(str(dst)) as w:
        return w.getnframes() / w.getframerate()


def _chunks(wav: Path, duration: float, tmp: Path) -> list[Path]:
    if duration <= WINDOW_S:
        return [wav]
    parts = []
    for i, start in enumerate(range(0, int(duration) + 1, CHUNK_S)):
        part = tmp / f"part{i:02d}.wav"
        subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-ss", str(start), "-t", str(CHUNK_S),
                        "-i", str(wav), str(part)], check=True)
        parts.append(part)
    return parts


def whisper(path: Path) -> str:
    with open(path, "rb") as f:
        return vezilka.client.audio.transcriptions.create(model=ASR_MODEL, file=f).text.strip()


def transcribe_audio(data: bytes, filename: str) -> str:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        src = tmp / ("in" + (Path(filename).suffix or ".webm"))
        src.write_bytes(data)
        wav = tmp / "audio.wav"
        duration = _to_wav(src, wav)
        return " ".join(whisper(p) for p in _chunks(wav, duration, tmp)).strip()


@router.post("/transcribe")
async def transcribe(audio: UploadFile | None = File(None), sample_id: str | None = Form(None)) -> Transcript:
    cached = cached_transcript(sample_id)

    if audio is None:
        if cached is None:
            raise HTTPException(400, "No audio and no cached sample for this sample_id")
        return Transcript(transcript=cached, source="cached")

    data = await audio.read()
    if not data:
        raise HTTPException(400, "Empty audio file")
    try:
        return Transcript(transcript=transcribe_audio(data, audio.filename or "audio.webm"), source="live")
    except Exception as e:
        if cached is not None:  # gateway busy or down -> stored result, labelled as cached
            return Transcript(transcript=cached, source="cached")
        raise HTTPException(502, f"ASR failed: {e}")
