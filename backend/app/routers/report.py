"""Member 2. Never pass an unverified transcript to the report generator."""

import json
import os
import re
from hashlib import sha256
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, HTTPException, Request, Response
from openai import APITimeoutError, OpenAIError
from pydantic import ValidationError

from app import vezilka
from app.ratelimit import RateLimit
from app.reporting.contract import CONFIG, Draft, ReportResult
from app.reporting.extraction import (
    REPAIR,
    SYSTEM_PROMPT,
    normalize,
    rules,
    validate_draft,
)
from app.reporting.privacy import MaskedText
from app.schema import Transcript

router = APIRouter()
_team_queue = Lock()
_live_limit = RateLimit(CONFIG["reports_per_minute"], 60)
_CACHE = Path(__file__).resolve().parents[1] / "reporting" / "cache.json"


def _chat(role, messages):
    options = {**vezilka.QWEN_FAST, "max_tokens": CONFIG["max_tokens"]} if role == "report" else {}
    client = vezilka.client.with_options(timeout=CONFIG[f"{role}_timeout"], max_retries=0)
    answer = client.chat.completions.create(
        model=CONFIG[f"{role}_model"], messages=messages, **options
    )
    if not answer.choices or not answer.choices[0].message.content:
        raise ValueError("Празен одговор.")
    return answer.choices[0].message.content


def _generate(text: str) -> Draft:
    instruction = SYSTEM_PROMPT
    for attempt in range(2):
        raw = _chat(
            "report",
            [
                {"role": "system", "content": instruction},
                {"role": "user", "content": text},
            ],
        )
        try:
            return validate_draft(raw, text)
        except (ValueError, TypeError) as exc:
            if attempt:
                raise
            # Do not echo model output, server exception text or input in a repair request.
            instruction = SYSTEM_PROMPT + "\n" + REPAIR
            if isinstance(exc, ValidationError):
                path = exc.errors(include_input=False)[0]["loc"]
                if path and path[0] in Draft.model_fields:
                    instruction += f" Провери го полето {path[0]}."
    raise ValueError("Невалиден одговор.")


def _fallback(original: str, clean: str, reason: str) -> ReportResult:
    # Read only precomputed live results for exact synthetic inputs. No runtime writes.
    try:
        cache = json.loads(_CACHE.read_text(encoding="utf-8"))
        if cache["model"] == CONFIG["report_model"]:
            entry = cache["reports"][sha256(original.encode()).hexdigest()]
            draft = validate_draft(json.dumps(entry), clean)
            return ReportResult(report=draft, source="cached", fallback=reason)
    except (OSError, TypeError, KeyError, ValueError):
        pass
    return ReportResult(report=rules(clean), source="rules", fallback=reason)


def unresolved(clean: str, draft: Draft, limit: int = 10) -> list[str]:
    """Masked sentences with no value of the draft in them. A coverage hint, not a completeness proof."""
    values = []
    for value in draft.model_dump().values():
        items = value if isinstance(value, list) else [value]
        for item in items:
            parts = item.values() if isinstance(item, dict) else [item]
            values += [str(v).casefold() for v in parts if v not in (None, True, False)]
    numbers = {v.removesuffix(".0") for v in values if re.fullmatch(r"\d+(?:\.\d+)?", v)}
    words = [v for v in values if len(v) >= 3 and v not in numbers]
    out = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", clean):
        s = sentence.strip()
        bare = re.sub(r"\[[A-Z]+_\d+\]", "", s)
        if len(re.findall(r"[^\W\d_]{3,}", bare)) < 2:
            continue  # only tags, a name line or a fragment
        low = s.casefold()
        if any(w in low or low.rstrip(".") in w for w in words):
            continue
        if numbers & set(re.findall(r"\d+(?:[.,]\d+)?", s.replace(",", "."))):
            continue
        out.append(s)
    return out[:limit]


def _limited(result: ReportResult, clean: str) -> ReportResult:
    if result.source == "rules":
        result.unresolved = unresolved(clean, result.report) or None
    return result


def _unsafe():
    return HTTPException(503, "Маскирањето не е потврдено. Текстот не е испратен до генераторот.")


def draft_for(text: str, request: Request) -> ReportResult:
    if not text.strip() or len(text) > CONFIG["max_chars"]:
        raise HTTPException(422, "Проверете ја должината на транскриптот.")
    try:
        masked = MaskedText(text).apply_regex()
        preliminary = masked.checked_text()
    except Exception:  # noqa: BLE001 - fail closed even on unexpected masking errors
        raise _unsafe() from None

    if not os.environ.get("VEZILKA_API_KEY", "").strip():
        return _limited(_fallback(text, preliminary, "no_key"), preliminary)
    _live_limit.check(request)
    if not _team_queue.acquire(blocking=False):
        raise HTTPException(429, "Во тек е друго барање. Обидете се повторно.")
    try:
        try:
            raw = _chat("ner", [{"role": "user", "content": preliminary}])
            payload = json.loads(raw)
            if payload.get("error") or payload.get("success") is False:
                raise ValueError("Непотврдено маскирање.")
            masked.apply_entities(payload["entities"])
            masked.text = normalize(masked.checked_text())
            clean = masked.checked_text()
        except Exception:  # noqa: BLE001 - never continue to Qwen after any NER failure
            # Unknown NER responses and invalid offsets must stop the request.
            raise _unsafe() from None
        try:
            return ReportResult(report=_generate(clean), source="live")
        except (APITimeoutError, TimeoutError):
            return _limited(_fallback(text, clean, "timeout"), clean)
        except OpenAIError:
            return _limited(_fallback(text, clean, "gateway_error"), clean)
        except (ValueError, TypeError, RecursionError):
            return _limited(_fallback(text, clean, "invalid_draft"), clean)
    finally:
        _team_queue.release()


@router.post("/report")
def report(
    body: Transcript, request: Request, response: Response, include_meta: bool = False
) -> Draft | ReportResult:
    result = draft_for(body.transcript, request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Report-Source"] = result.source
    response.headers["X-Injected-Error"] = str(result.injected_error).lower()
    if result.fallback:
        response.headers["X-Report-Fallback"] = result.fallback
    if result.unresolved:
        response.headers["X-Report-Unresolved"] = str(len(result.unresolved))
    return result if include_meta else result.report
