# SHARED CONTRACT. Change only after agreeing in the team channel.
# Mirrored in frontend/src/api.ts — keep both in sync.
from enum import Enum
from typing import Literal

from pydantic import BaseModel


class Status(str, Enum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    UNSUPPORTED = "UNSUPPORTED"
    MISSING = "MISSING"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"


# None = not mentioned; False / [] = explicitly none ("нема температура", "без алергии").
class Report(BaseModel):
    symptoms: list[str] | None = None
    duration_days: int | None = None
    fever: bool | None = None
    spo2: int | None = None
    pulse: int | None = None  # удари/мин
    blood_pressure: str | None = None  # "120/80"
    temperature: float | None = None  # °C
    allergies: list[str] | None = None
    diagnosis: str | None = None  # only if the doctor said it
    therapy: str | None = None  # only if the doctor said it


class Fact(BaseModel):
    field: str  # "spo2", "allergies[0]"
    value: str | int | float | bool | list[str] | None  # [] = "explicitly none"
    status: Status
    evidence: str | None = None  # sentence from the transcript
    span: tuple[int, int] | None = None
    reason: str | None = None  # why CONTRADICTED or REVIEW_REQUIRED
    source: Literal["injected"] | None = None  # set when "Внеси грешка" changed this fact


class ReportResponse(BaseModel):
    transcript: str
    report: Report
    facts: list[Fact]
    injected_error: bool = False


# --- request/response bodies for the 4 endpoints ---

class Transcript(BaseModel):  # POST /transcribe response, POST /report request
    transcript: str


class VerifyRequest(BaseModel):
    transcript: str
    report: Report
    inject_error: bool = False


class VerifyResponse(BaseModel):
    facts: list[Fact]


class ExportRequest(ReportResponse):  # facts are re-verified on the server; the client's are ignored
    doctor: str
    acknowledged: list[str] = []  # fields the doctor confirmed ("Потврдувам"); every non-SUPPORTED fact must be here
