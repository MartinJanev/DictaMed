# SHARED: fixture loader. Every slice tests against these, never against another slice's output.
import json
from pathlib import Path

from fastapi import APIRouter

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "samples" / "fixtures"

router = APIRouter()


def load_fixtures() -> list[dict]:
    return [json.loads(p.read_text("utf-8")) for p in sorted(FIXTURES.glob("DM_*.json"))]


@router.get("/samples")
def samples() -> list[dict]:
    """Fixtures for the 'Пробај со пример' buttons."""
    return load_fixtures()
