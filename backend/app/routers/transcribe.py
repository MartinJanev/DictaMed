# OWNER: Member 1 (Lamp). Audio -> transcript.
"""POST /transcribe  (multipart)

    audio      recording from the browser (webm/wav/m4a...), optional
    sample_id  "DM_001".."DM_003" for the "Пробај со пример" buttons, optional

Response: Transcript {transcript, source}
    source="live"    real call to VEZILKA Whisper
    source="cached"  stored Whisper output from samples/cache/DM_00x.txt:
                     - always for a sample button without audio (the jury never waits in the gateway queue)
                     - as a fallback when the gateway fails and a sample_id was sent

Limits (public link, shared team key): audio at most 5 MB and 300 s -> 413 (5 MB of Opus holds over an hour);
live transcriptions per IP (5/min) -> 429 with Retry-After; one Whisper call at a time, a caller
waiting over 45 s gets 503 (or the cache). Sample buttons are not rate limited.
"""
import logging
import os
import re
import subprocess
import tempfile
import threading
import wave
from pathlib import Path
from shutil import which

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool

from app import vezilka
from app.ratelimit import RateLimit
from app.samples import ROOT
from app.schema import Transcript

router = APIRouter()

CACHE = ROOT / "samples" / "cache"
ASR_MODEL = os.environ.get("ASR_MODEL", "whisper")
WINDOW_S = 30   # Whisper listens in 30 s windows
CHUNK_S = 28
MAX_BYTES = int(os.environ.get("MAX_AUDIO_BYTES", 5 * 1024 * 1024))
# Always finite: one request holds the single Whisper slot for all its chunks (300 s = 11 calls).
MAX_SECONDS = int(os.environ.get("MAX_AUDIO_SECONDS", 300))
LIVE_LIMIT = RateLimit(int(os.environ.get("TRANSCRIBE_PER_MINUTE", 5)), 60)
# One Whisper call at a time per process (the team key is shared). In memory: RepoRun runs one
# container with one uvicorn worker; more workers would each get their own semaphore.
WHISPER_SLOT = threading.Semaphore(1)
WHISPER_WAIT_S = float(os.environ.get("WHISPER_WAIT_S", 45))


class AudioTooLong(Exception):
    pass


class WhisperBusy(Exception):
    pass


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
    # -t: decode at most just past the limit, so a small file with hours of audio costs nothing
    subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-i", str(src), "-t", str(MAX_SECONDS + 1),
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


# ASR hears the abbreviation ЕМБГ as a word („Ембик“, „ембики“, „ембиг“); spelled right, the masking and the
# privacy checks that look for „ЕМБГ“ see it too.
EMBG = re.compile(r"(?i)\bемби[кг]\w*")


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
        if duration > MAX_SECONDS:
            raise AudioTooLong
        if not WHISPER_SLOT.acquire(timeout=WHISPER_WAIT_S):
            raise WhisperBusy
        try:
            return EMBG.sub("ЕМБГ", " ".join(whisper(p) for p in _chunks(wav, duration, tmp)).strip())
        finally:
            WHISPER_SLOT.release()


@router.post("/transcribe")
async def transcribe(request: Request, audio: UploadFile | None = File(None),
                     sample_id: str | None = Form(None)) -> Transcript:
    cached = cached_transcript(sample_id)

    if audio is None:
        if cached is None:
            raise HTTPException(400, "No audio and no cached sample for this sample_id")
        return Transcript(transcript=cached, source="cached")

    LIVE_LIMIT.check(request)
    data = await audio.read(MAX_BYTES + 1)
    if not data:
        raise HTTPException(400, "Empty audio file")
    if len(data) > MAX_BYTES:
        raise HTTPException(413, f"Аудиото е поголемо од {MAX_BYTES // (1024 * 1024)} MB")
    try:
        # in a worker thread: a slow Whisper call must not block the sample buttons of other users
        text = await run_in_threadpool(transcribe_audio, data, audio.filename or "audio.webm")
        return Transcript(transcript=text, source="live")
    except AudioTooLong:
        raise HTTPException(413, f"Аудиото е подолго од {MAX_SECONDS} s. Диктирајте пократко.")
    except WhisperBusy:
        if cached is not None:
            return Transcript(transcript=cached, source="cached")
        raise HTTPException(503, "Друга транскрипција е во тек. Обидете се повторно за момент.",
                            headers={"Retry-After": "10"})
    except Exception as e:
        if cached is not None:  # gateway busy or down -> stored result, labelled as cached
            return Transcript(transcript=cached, source="cached")
        logging.exception("ASR failed")  # details stay in the server log, not in the browser
        raise HTTPException(502, "Транскрипцијата не успеа. Обидете се повторно за момент.") from e
