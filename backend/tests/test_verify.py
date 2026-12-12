# OWNER: Member 3
from fastapi.testclient import TestClient

from app.main import app
from app.routers.verify import flatten
from app.samples import load_fixtures

client = TestClient(app)


def test_flatten():
    assert flatten({"spo2": 96, "fever": None, "allergies": ["a", "b"], "symptoms": []}) == [
        ("spo2", 96), ("allergies[0]", "a"), ("allergies[1]", "b"),
    ]


def test_verify_returns_fact_per_field():
    fx = load_fixtures()[0]
    r = client.post("/verify", json={"transcript": fx["reference_transcript"], "report": fx["gold_report"]})
    assert r.status_code == 200
    assert {f["field"] for f in r.json()["facts"]} == {"symptoms[0]", "duration_days", "fever", "spo2", "allergies[0]"}
