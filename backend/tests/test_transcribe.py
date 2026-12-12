# OWNER: Member 1
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_transcribe_returns_text():
    r = client.post("/transcribe", files={"audio": ("a.webm", b"fake", "audio/webm")})
    assert r.status_code == 200
    assert r.json()["transcript"]
