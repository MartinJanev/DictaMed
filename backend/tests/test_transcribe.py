# OWNER: Member 1. No network: Whisper is replaced with a fake.
import subprocess
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.routers import transcribe as tr

client = TestClient(app)


@pytest.fixture(autouse=True)
def fresh_rate_limit():
    tr.LIVE_LIMIT.reset()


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


def test_asr_spelling_of_embg_is_fixed(monkeypatch):
    # Whisper/Moonshine hear the abbreviation ЕМБГ as a word: „Ембик“, „ембики“, „ембиг“.
    monkeypatch.setattr(tr, "whisper", lambda p: "Пациентот Марко, Ембик 0101980450012, ембики 0101980450012, ембиг 1.")
    r = client.post("/transcribe", files={"audio": ("a.webm", tone(3), "audio/webm")})
    assert r.json()["transcript"] == "Пациентот Марко, ЕМБГ 0101980450012, ЕМБГ 0101980450012, ЕМБГ 1."


def test_long_audio_is_chunked(monkeypatch):
    calls = []
    monkeypatch.setattr(tr, "whisper", lambda p: calls.append(p) or "дел")
    r = client.post("/transcribe", files={"audio": ("a.webm", tone(50), "audio/webm")})
    assert len(calls) == 2 and r.json()["transcript"] == "дел дел"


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
    assert "gateway down" not in r.text  # internal details stay in the server log


def test_empty_upload_is_400():
    r = client.post("/transcribe", files={"audio": ("a.webm", b"", "audio/webm")})
    assert r.status_code == 400


# --- limits for the public link ---

def test_audio_over_60_seconds_is_chunked(monkeypatch):
    calls = []
    monkeypatch.setattr(tr, "whisper", lambda p: calls.append(p) or "дел")
    r = client.post("/transcribe", files={"audio": ("a.webm", tone(65), "audio/webm")})
    assert r.status_code == 200 and len(calls) == 3


def test_audio_over_the_limit_is_413(monkeypatch):
    assert 0 < tr.MAX_SECONDS <= 300  # 5 MB of Opus is over an hour: the length cap is the real bound
    monkeypatch.setattr(tr, "whisper", lambda p: "не смее да се повика")
    monkeypatch.setattr(tr, "MAX_SECONDS", 60)
    r = client.post("/transcribe", files={"audio": ("a.webm", tone(65), "audio/webm")})
    assert r.status_code == 413 and "60" in r.json()["detail"]


def test_audio_over_5_mb_is_413(monkeypatch):
    monkeypatch.setattr(tr, "whisper", lambda p: "не смее да се повика")
    r = client.post("/transcribe", files={"audio": ("a.wav", b"0" * (tr.MAX_BYTES + 1), "audio/wav")})
    assert r.status_code == 413


def test_live_rate_limit_per_ip(monkeypatch):
    monkeypatch.setattr(tr, "whisper", lambda p: "ок")
    monkeypatch.setattr(tr.LIVE_LIMIT, "limit", 2)
    audio, ip_a, ip_b = tone(1), {"X-Forwarded-For": "1.1.1.1"}, {"X-Forwarded-For": "2.2.2.2"}
    send = lambda h: client.post("/transcribe", files={"audio": ("a.webm", audio, "audio/webm")}, headers=h)  # noqa: E731
    assert [send(ip_a).status_code for _ in range(3)] == [200, 200, 429]
    assert "Retry-After" in send(ip_a).headers
    assert send(ip_b).status_code == 200  # another IP has its own budget


def test_sample_buttons_are_not_rate_limited(monkeypatch):
    monkeypatch.setattr(tr.LIVE_LIMIT, "limit", 0)
    assert client.post("/transcribe", data={"sample_id": "DM_001"}).status_code == 200


def test_whisper_busy_is_503(monkeypatch):
    monkeypatch.setattr(tr, "whisper", lambda p: "не смее да се повика")
    monkeypatch.setattr(tr, "WHISPER_WAIT_S", 0.01)
    assert tr.WHISPER_SLOT.acquire(timeout=1)  # another transcription holds the slot
    try:
        r = client.post("/transcribe", files={"audio": ("a.webm", tone(1), "audio/webm")})
        assert r.status_code == 503 and "Retry-After" in r.headers
        r = client.post("/transcribe", files={"audio": ("a.webm", tone(1), "audio/webm")},
                        data={"sample_id": "DM_001"})
        assert r.json()["source"] == "cached"
    finally:
        tr.WHISPER_SLOT.release()


def test_spoofed_forwarded_for_does_not_bypass_the_limit(monkeypatch):
    # The client writes the left part of X-Forwarded-For; RepoRun's proxy appends the real address.
    monkeypatch.setattr(tr, "whisper", lambda p: "ок")
    monkeypatch.setattr(tr.LIVE_LIMIT, "limit", 2)
    audio = tone(1)
    codes = [client.post("/transcribe", files={"audio": ("a.webm", audio, "audio/webm")},
                         headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.7"}).status_code for i in range(3)]
    assert codes == [200, 200, 429]
