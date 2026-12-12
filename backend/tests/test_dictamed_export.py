"""Member 2 export regression cases. From the repository root, run
python -m pytest backend/tests/test_dictamed_export.py -k empty-report -q

On f25c509 the empty report exports a DOCX (200) instead of being blocked (409).
Uses only synthetic inputs and in-process FastAPI requests.
"""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Also allow running the downloaded file directly from the repository root.
if (Path.cwd() / "backend" / "app" / "main.py").is_file():
    sys.path.insert(0, str(Path.cwd() / "backend"))
from app.main import app

client = TestClient(app)


@pytest.mark.parametrize(
    "transcript, report, required",
    [
        (
            "Зема парацетамол 500 mg и ибупрофен 200 mg.",
            {
                "medications": [
                    {"name": "парацетамол", "dose": 200, "unit": "mg"},
                    {"name": "ибупрофен", "dose": 500, "unit": "mg"},
                ]
            },
            {"medications[0].dose": "CONTRADICTED", "medications[1].dose": "CONTRADICTED"},
        ),
        ("Нема алергија на пеницилин.", {"allergies": []}, {"allergies": "REVIEW_REQUIRED"}),
        (
            "Температура 37,5 степени.",
            {"temperature_c": 37.5, "fever": True},
            {"temperature_c": "SUPPORTED", "fever": "REVIEW_REQUIRED"},
        ),
        (
            "Не зема парацетамол 500 mg.",
            {"medications": [{"name": "парацетамол", "dose": 500, "unit": "mg"}]},
            {},
        ),
        ("Има кашлица.", {}, {}),
        ("Сатурација 96%.", {"spo2": 98}, {"spo2": "CONTRADICTED"}),
    ],
    ids=[
        "swapped-doses",
        "specific-allergy",
        "measurement-only",
        "negated-drug",
        "empty-report",
        "control-wrong-spo2",
    ],
)
def test_unconfirmed_export(transcript, report, required):
    data = {"transcript": transcript, "report": report}
    checked = client.post("/verify", json=data)
    assert checked.status_code == 200
    facts = checked.json()["facts"]
    statuses = {f["field"]: f["status"] for f in facts}
    result = client.post(
        "/export", json={**data, "doctor": "Демо", "facts": facts, "acknowledged": []}
    )
    assert result.status_code == 409, (
        f"Expected HTTP 409, got {result.status_code}. "
        f"/verify returned {len(facts)} facts. Content-Type: {result.headers.get('content-type')}"
    )
    for field, expected in required.items():
        assert statuses.get(field) == expected, statuses
