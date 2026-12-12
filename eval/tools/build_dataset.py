"""DictaMed-MK: снимки → WAV 16 kHz моно → Whisper транскрипт → WER/CER (+ опционално извештај).

Снимките ги ставаш во eval/raw/ со име по ID, во било кој формат:
    eval/raw/DM_001.m4a, DM_002.webm, DM_003.wav ...

Чекори:
    python eval/tools/build_dataset.py convert          # само WAV (без API), проверува должина
    python eval/tools/build_dataset.py transcribe       # + Whisper преку VEZILKA gateway
    python eval/tools/build_dataset.py transcribe --backend http://localhost:8000
                                                   # + POST /report и /verify на вашиот backend

Потребно:  pip install openai imageio-ffmpeg   (imageio-ffmpeg само ако немаш ffmpeg)
Клуч:      $env:VEZILKA_API_KEY = "..."         (никогаш во Git)

Излез:
    eval/audio/DM_xxx.wav
    eval/asr/<source>_<model>/DM_xxx.txt (кеш: веќе транскрибираните не се праќаат пак; --force за повторно)
    eval/outputs/<source>_<model>/DM_xxx.report.json / .verify.json
    eval/results_<source>_<model>.csv    (WER, CER, времетраење, латенција по диктат)
"""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend" / "app"))
from mk_numbers import normalize_for_wer  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
S = ROOT
RAW, AUDIO, ASR, OUT, FIX = S / "raw", S / "audio", S / "asr", S / "outputs", S / "fixtures"
SOURCES = {"human": RAW, "tts-clean": S / "tts" / "clean", "tts-noisy": S / "tts" / "noisy",
           "tts-phone": S / "tts" / "phone"}
BASE_URL = os.environ.get("VEZILKA_BASE_URL", "https://litellm.vezilka.ai/v1")


# ---------- аудио ----------
def ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        sys.exit("Нема ffmpeg. Инсталирај: pip install imageio-ffmpeg")


def to_wav(src: Path, dst: Path) -> float:
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(src),
                    "-ar", "16000", "-ac", "1", "-sample_fmt", "s16", str(dst)], check=True)
    with wave.open(str(dst)) as w:
        return w.getnframes() / w.getframerate()


# ---------- метрики (без надворешни библиотеки) ----------
def normalize(t: str) -> str:
    t = t.lower().replace("ѐ", "е").replace("ѝ", "и")
    t = re.sub(r"(\d),(\d)", r"\1.\2", t)          # 38,5 → 38.5
    t = re.sub(r"[^\w\s.]", " ", t)                # интерпункција
    t = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", t)       # точки што не се децимални
    return re.sub(r"\s+", " ", t).strip()


def edit_distance(a, b) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def wer(ref: str, hyp: str, norm=normalize_for_wer) -> float:
    """WER по нормализација: „деведесет и шест“ = „96“, „%“ = „проценти“."""
    r, h = norm(ref).split(), norm(hyp).split()
    return edit_distance(r, h) / max(len(r), 1)


def cer(ref: str, hyp: str) -> float:
    r, h = normalize_for_wer(ref), normalize_for_wer(hyp)
    return edit_distance(r, h) / max(len(r), 1)


# ---------- API ----------
def transcribe(wav: Path, model: str) -> str:
    try:
        from openai import OpenAI
    except ImportError:
        raise RuntimeError("нема openai: pip install openai")
    key = os.environ.get("VEZILKA_API_KEY")
    if not key:
        raise RuntimeError("постави VEZILKA_API_KEY во околината")
    client = OpenAI(base_url=BASE_URL, api_key=key, timeout=600)
    with open(wav, "rb") as f:
        return client.audio.transcriptions.create(model=model, file=f).text.strip()


def post(url: str, payload: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.loads(r.read().decode("utf-8"))


# ---------- главно ----------
def find_raw(case_id: str, folder: Path) -> Path | None:
    hits = sorted(p for p in folder.glob(f"{case_id}.*") if p.is_file())
    return hits[0] if hits else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["convert", "transcribe"])
    ap.add_argument("--model", default="whisper", help="име на ASR модел на gateway (GET /v1/models)")
    ap.add_argument("--backend", help="URL на вашиот FastAPI, на пр. http://localhost:8000")
    ap.add_argument("--only", nargs="*", help="само овие ID, на пр. DM_001 DM_003")
    ap.add_argument("--source", default="human", choices=list(SOURCES),
                    help="human = eval/raw (вашите снимки); tts-* = eval/tts/* (синтетички)")
    ap.add_argument("--force", action="store_true", help="транскрибирај повторно и кешираните")
    a = ap.parse_args()

    cases = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIX.glob("DM_*.json"))]
    if a.only:
        cases = [c for c in cases if c["id"] in a.only]
    rows, missing = [], []
    tag = f"{a.source}_{a.model}"
    audio_dir = AUDIO if a.source == "human" else AUDIO / a.source
    asr_dir, out_dir, results = ASR / tag, OUT / tag, S / f"results_{tag}.csv"

    for c in cases:
        cid = c["id"]
        src = find_raw(cid, SOURCES[a.source])
        if not src:
            missing.append(f"{cid} ({c['speaker']})")
            continue
        wav = audio_dir / f"{cid}.wav"
        dur = to_wav(src, wav)
        warn = "  ⚠ над 30 s: Whisper ќе бара chunking, сними пократко" if dur > 30 else ""
        print(f"{cid}: {src.name} → {wav.name}  {dur:.1f} s{warn}")
        row = {"id": cid, "speaker": c["speaker"], "specialty": c["specialty"], "duration_s": round(dur, 1)}

        if a.step == "transcribe":
            cache = asr_dir / f"{cid}.txt"
            if cache.exists() and not a.force:
                hyp, lat = cache.read_text(encoding="utf-8"), None
            else:
                t0 = time.time()
                try:
                    hyp = transcribe(wav, a.model)
                except Exception as e:  # gateway зафатен, нема клуч, итн.: продолжи со следниот
                    print(f"   ✗ ASR грешка: {e}")
                    row["error"] = str(e)[:200]
                    rows.append(row)
                    continue
                lat = round(time.time() - t0, 1)
                asr_dir.mkdir(parents=True, exist_ok=True)
                cache.write_text(hyp, encoding="utf-8")
            row.update(wer=round(wer(c["reference_transcript"], hyp), 4),
                       wer_no_number_norm=round(wer(c["reference_transcript"], hyp, normalize), 4),
                       cer=round(cer(c["reference_transcript"], hyp), 4), asr_latency_s=lat)
            print(f"   WER {row['wer']:.1%}  CER {row['cer']:.1%}\n   ASR: {hyp}")

            if a.backend:
                out_dir.mkdir(parents=True, exist_ok=True)
                t0 = time.time()
                rep = post(f"{a.backend}/report", {"transcript": hyp})
                (out_dir / f"{cid}.report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
                ver = post(f"{a.backend}/verify", {"transcript": hyp, "report": rep, "inject_error": False})
                (out_dir / f"{cid}.verify.json").write_text(json.dumps(ver, ensure_ascii=False, indent=2), encoding="utf-8")
                row["report_latency_s"] = round(time.time() - t0, 1)
        rows.append(row)

    if rows:
        keys = list(dict.fromkeys(k for r in rows for k in r))
        with open(results, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
        scored = [r for r in rows if "wer" in r]
        if scored:
            print(f"\nПросек: WER {sum(r['wer'] for r in scored)/len(scored):.1%}  "
                  f"CER {sum(r['cer'] for r in scored)/len(scored):.1%}  на {len(scored)} диктати")
        print(f"→ {results.name}")
    if missing:
        print("\nУште не се снимени:", ", ".join(missing))


if __name__ == "__main__":
    main()
