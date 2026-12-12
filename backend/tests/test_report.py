# OWNER: Member 2
from fastapi.testclient import TestClient

from app.main import app
from app.samples import load_fixtures

client = TestClient(app)


def test_report_matches_gold_for_each_fixture():
    for fx in load_fixtures():
        r = client.post("/report", json={"transcript": fx["reference_transcript"]})
        assert r.status_code == 200
        assert r.json() == fx["gold_report"], fx["id"]
