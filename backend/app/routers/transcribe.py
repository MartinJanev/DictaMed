# OWNER: Member 1 (Lamp). Audio -> transcript.
from fastapi import APIRouter, UploadFile

from app.samples import load_fixtures
from app.schema import Transcript

router = APIRouter()


@router.post("/transcribe")
async def transcribe(audio: UploadFile) -> Transcript:
    # TODO(Member 1): save upload -> `ffmpeg -i in.webm -ar 16000 -ac 1 out.wav`
    #   -> vezilka.client.audio.transcriptions.create(model="whisper", file=...)
    #   -> chunk audio longer than 30 s.
    # STUB: returns the DM_001 transcript so the UI works end to end.
    return Transcript(transcript=load_fixtures()[0]["reference_transcript"])
