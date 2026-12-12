# OWNER: Member 3 (Martanac). Report -> per-fact evidence + status; DOCX export.
from fastapi import APIRouter, HTTPException

from app.schema import ExportRequest, Fact, Status, VerifyRequest, VerifyResponse

router = APIRouter()


def flatten(report: dict) -> list[tuple[str, object]]:
    """{"spo2": 96, "allergies": ["x"]} -> [("spo2", 96), ("allergies[0]", "x")]; skips None/empty."""
    out = []
    for k, v in report.items():
        if isinstance(v, list):
            out += [(f"{k}[{i}]", item) for i, item in enumerate(v)]
        elif v is not None:
            out.append((k, v))
    return out


@router.post("/verify")
def verify(body: VerifyRequest) -> VerifyResponse:
    # TODO(Member 3): numeric (regex + normalisation), negation window, RapidFuzz entities,
    #   evidence sentence + span; inject_error flips 96->98 or drops a negation.
    # STUB: every field REVIEW_REQUIRED.
    facts = [
        Fact(field=f, value=v, status=Status.REVIEW_REQUIRED, reason="stub")
        for f, v in flatten(body.report.model_dump())
    ]
    return VerifyResponse(facts=facts)


@router.post("/export")
def export(body: ExportRequest):
    # TODO(Member 3): python-docx document + hashlib.sha256 of the approved version.
    raise HTTPException(501, "export not implemented yet")
