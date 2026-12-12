# OWNER: Member 2 (MakyBoss). Transcript -> pseudonymised -> structured Report.
from fastapi import APIRouter

from app.samples import load_fixtures
from app.schema import Report, Transcript

router = APIRouter()


@router.post("/report")
def report(body: Transcript) -> Report:
    # TODO(Member 2): regex (EMBG, phone) + gliner-ner -> [PERSON_1] placeholders,
    #   qwen4-1 with **vezilka.QWEN_FAST -> Report.model_validate_json;
    #   strip ``` fences, retry once with the validation error.
    # STUB: returns the gold report of the matching fixture, else an empty Report.
    for fx in load_fixtures():
        if fx["reference_transcript"] == body.transcript:
            return Report(**fx["gold_report"])
    return Report()
