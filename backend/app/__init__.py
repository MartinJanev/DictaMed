# Local runs: read the repo-root .env (gitignored, holds the team keys) before any module reads os.environ.
# Real env wins (RepoRun sets VEZILKA_API_KEY itself); skipped under pytest so tests never call live models.
import os as _os
import sys as _sys
from pathlib import Path as _Path

_ENV = _Path(__file__).resolve().parents[2] / ".env"
if _ENV.is_file() and "pytest" not in _sys.modules:
    for _line in _ENV.read_text(encoding="utf-8").splitlines():
        _key, _sep, _value = _line.strip().partition("=")
        if _sep and _key and not _key.startswith("#"):
            _os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))
