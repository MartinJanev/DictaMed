# SHARED: OpenAI-compatible client for the VEZILKA LiteLLM gateway.
# Models: "whisper" (/audio/transcriptions), "gliner-ner" and "qwen4-4" (/chat/completions),
# "qwen3-embedding-0.6b" (/embeddings).
import os
from pathlib import Path

from openai import OpenAI

# Local dev: read the gitignored repo-root .env. Real env vars (RepoRun env values) win.
_ENV = Path(__file__).resolve().parents[2] / ".env"
if _ENV.exists():
    for line in _ENV.read_text("utf-8").splitlines():
        k, sep, v = line.partition("=")
        if sep and not k.lstrip().startswith("#"):
            os.environ.setdefault(k.strip(), v.strip())

# "missing" placeholder lets the app and tests import without a key; real calls will 401.
client = OpenAI(
    base_url="https://litellm.vezilka.ai/v1",
    api_key=os.environ.get("VEZILKA_API_KEY") or "missing",  # empty key: start, then rules mode
    timeout=300,  # one Qwen request per team key at a time; others queue
)

# Pass as **QWEN_FAST to client.chat.completions.create(model="qwen4-4", ...)
QWEN_FAST = dict(temperature=0, extra_body={"chat_template_kwargs": {"enable_thinking": False}})
