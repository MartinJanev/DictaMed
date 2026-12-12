"""Strict LLM boundary. The public fields follow the team's extended Report contract."""

import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

# JSON-compatible YAML keeps the existing backend dependency set.
CONFIG = json.loads(Path(__file__).with_name("config.yaml").read_text(encoding="utf-8"))
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Count = Annotated[int, Field(ge=0)]


class StrictModel(BaseModel):
    model_config = ConfigDict(
        strict=True, extra="forbid", allow_inf_nan=False, hide_input_in_errors=True
    )


class Medication(StrictModel):
    name: Text
    dose: Annotated[float, Field(gt=0)] | None
    unit: Literal["mg", "ml", "g", "mcg", "IU"] | None
    frequency: Text | None

    @model_validator(mode="after")
    def paired(self):
        if (self.dose is None) != (self.unit is None):
            raise ValueError("Наведете ги дозата и единицата заедно.")
        return self


class Draft(StrictModel):
    # All keys are required, even if their values are unknown.
    symptoms: list[Text] | None
    duration_days: Count | None
    fever: bool | None
    temperature_c: float | None
    spo2: Annotated[int, Field(ge=0, le=100)] | None
    pulse_bpm: Count | None
    bp_systolic: Count | None
    bp_diastolic: Count | None
    allergies: list[Text] | None
    medications: list[Medication] | None
    recommendations: list[Text] | None
    follow_up_days: Count | None
    diagnosis: Text | None
    therapy: Text | None


class ReportResult(StrictModel):
    report: Draft
    source: Literal["live", "cached", "rules"]
    injected_error: bool = False
    # Content-free reason for a non-live draft. Never exception text or model output.
    fallback: Literal["no_key", "timeout", "gateway_error", "invalid_draft"] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    # Rules mode only: masked source sentences the draft does not represent, kept for the doctor's
    # review instead of silently disappearing. Additive: absent when empty, the 14 fields are unchanged.
    unresolved: list[str] | None = Field(default=None, exclude_if=lambda value: not value)
