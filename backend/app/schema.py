# SHARED CONTRACT. Change only after agreeing in the team channel.
# Mirrored in frontend/src/types.ts — keep both in sync.
from enum import Enum
from typing import Literal

from pydantic import BaseModel


class Status(str, Enum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    UNSUPPORTED = "UNSUPPORTED"
    MISSING = "MISSING"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


class Report(BaseModel):
    symptoms: list[str] = []
    duration_days: int | None = None
    fever: bool | None = None
    spo2: int | None = None
    allergies: list[str] = []
    diagnosis: str | None = None  # only if the doctor said it
    therapy: str | None = None  # only if the doctor said it


class Fact(BaseModel):
    field: str  # "spo2", "allergies[0]"
    value: str | int | float | bool | None
    status: Status
    evidence: str | None = None  # sentence from the transcript
    span: tuple[int, int] | None = None
    reason: str | None = None  # why CONTRADICTED or REVIEW_REQUIRED


class ReportResponse(BaseModel):
    transcript: str
    report: Report
    facts: list[Fact]
    injected_error: bool = False


# --- request/response bodies for the 4 endpoints ---

class Transcript(BaseModel):  # POST /transcribe response, POST /report request
    transcript: str
    # "cached" = stored Whisper output (sample buttons / gateway down); UI and DOCX label it
    source: Literal["live", "cached"] = "live"


class VerifyRequest(BaseModel):
    transcript: str
    report: Report
    inject_error: bool = False


class VerifyResponse(BaseModel):
    facts: list[Fact]


class ExportRequest(ReportResponse):
    doctor: str
