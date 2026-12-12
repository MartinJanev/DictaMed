# OWNER: Member 1. No network: Whisper is replaced with a fake.
import subprocess
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import transcribe as tr

client = TestClient(app)


def tone(seconds: int) -> bytes:
    out = Path(tempfile.mkdtemp()) / "t.webm"
    subprocess.run([tr._ffmpeg(), "-y", "-loglevel", "error", "-f", "lavfi",
                    "-i", f"sine=frequency=440:duration={seconds}", "-c:a", "libopus", str(out)], check=True)
    return out.read_bytes()


@pytest.mark.parametrize("sid", ["DM_001", "DM_002", "DM_003"])
def test_sample_button_is_cached(sid):
    r = client.post("/transcribe", data={"sample_id": sid})
    assert r.status_code == 200
    assert r.json()["source"] == "cached" and r.json()["transcript"]


def test_unknown_sample_without_audio_is_400():
    assert client.post("/transcribe", data={"sample_id": "DM_999"}).status_code == 400


def test_path_traversal_is_rejected():
    assert client.post("/transcribe", data={"sample_id": "../../.env"}).status_code == 400


def test_live(monkeypatch):
    monkeypatch.setattr(tr, "whisper", lambda p: "пулс осумдесет и два")
    r = client.post("/transcribe", files={"audio": ("a.webm", tone(3), "audio/webm")})
    assert r.json() == {"transcript": "пулс осумдесет и два", "source": "live"}


def test_long_audio_is_chunked(monkeypatch):
    calls = []
    monkeypatch.setattr(tr, "whisper", lambda p: calls.append(p) or "дел")
    r = client.post("/transcribe", files={"audio": ("a.webm", tone(65), "audio/webm")})
    assert len(calls) == 3 and r.json()["transcript"] == "дел дел дел"


def test_gateway_down_falls_back_to_cache(monkeypatch):
    def down(p):
        raise RuntimeError("gateway busy")
    monkeypatch.setattr(tr, "whisper", down)
    r = client.post("/transcribe", files={"audio": ("a.webm", tone(2), "audio/webm")},
                    data={"sample_id": "DM_003"})
    assert r.status_code == 200 and r.json()["source"] == "cached"


def test_gateway_down_without_cache_is_502(monkeypatch):
    def down(p):
        raise RuntimeError("gateway down")
    monkeypatch.setattr(tr, "whisper", down)
    r = client.post("/transcribe", files={"audio": ("a.webm", tone(2), "audio/webm")})
    assert r.status_code == 502


def test_empty_upload_is_400():
    r = client.post("/transcribe", files={"audio": ("a.webm", b"", "audio/webm")})
    assert r.status_code == 400
