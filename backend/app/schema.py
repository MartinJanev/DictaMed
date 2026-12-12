# SHARED CONTRACT. Change only after agreeing in the team channel.
# Mirrored in frontend/src/api.ts — keep both in sync.
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class Status(str, Enum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    UNSUPPORTED = "UNSUPPORTED"
    MISSING = "MISSING"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


Source = Literal["live", "cached", "injected"]


# None = not mentioned; False / [] = explicitly none ("нема температура", "без алергии").
class Medication(BaseModel):
    name: str
    dose: float | None = None
    unit: str | None = None  # "mg", "ml", "IU"
    frequency: str | None = None  # "2 пати дневно"


class Report(BaseModel):
    symptoms: list[str] | None = None
    duration_days: int | None = None
    fever: bool | None = None  # False = "нема температура"
    temperature_c: float | None = None  # measured value
    spo2: int | None = None  # %
    pulse_bpm: int | None = None
    bp_systolic: int | None = None  # mmHg
    bp_diastolic: int | None = None  # mmHg
    allergies: list[str] | None = None  # [] = "нема алергии"
    medications: list[Medication] | None = None
    recommendations: list[str] | None = None
    follow_up_days: int | None = None
    diagnosis: str | None = None  # only if the doctor said it
    therapy: str | None = None  # only if the doctor said it


class Fact(BaseModel):
    field: str  # "spo2", "allergies[0]", "medications[0].dose"
    value: str | int | float | bool | list[str] | None  # [] = "explicitly none"
    unit: str | None = None
    status: Status
    evidence: str | None = None  # sentence from the transcript
    span: tuple[int, int] | None = None
    reason: str | None = None  # why CONTRADICTED or REVIEW_REQUIRED


class ReportResponse(BaseModel):
    transcript: str
    report: Report
    facts: list[Fact]
    source: Source = "live"
    acknowledged: list[str] = []  # fields the doctor explicitly confirmed


# --- request/response bodies for the 4 endpoints ---

class Transcript(BaseModel):  # POST /transcribe response, POST /report request
    transcript: str
    # "cached" = stored Whisper output (sample buttons / gateway down); UI and DOCX label it
    source: Literal["live", "cached"] = "live"


# Матичен лекар settles a case or refers it (упат); a specialist reports back. None: no demo profile chosen.
Role = Literal["general", "specialist"]


class VerifyRequest(BaseModel):
    transcript: str
    report: Report
    inject_error: bool = False
    omit_fact: bool = False  # demo: drop one dictated fact so the check shows it as MISSING
    role: Role | None = None
    document: dict | None = None  # signed sections from /document: a second witness, never a source


class VerifyResponse(BaseModel):
    facts: list[Fact]
    source: Source = "live"  # "injected" when "Внеси грешка" changed the report


class ExportRequest(ReportResponse):  # facts are re-verified on the server; the client's are ignored
    doctor: str
    patient: str | None = Field(None, max_length=120)  # from the dictation or typed by the doctor; DOCX header only
    report_source: Literal["live", "cached", "rules"] | None = None  # who drafted the report; printed in the DOCX
    role: Role | None = None
    # What Whisper (or the cache) wrote, when the doctor corrected a misheard word; the DOCX shows both.
    transcript_original: str | None = None
    document: dict | None = None  # signed sections from /document, re-checked here
