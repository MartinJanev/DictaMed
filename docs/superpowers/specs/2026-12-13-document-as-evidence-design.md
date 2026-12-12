# Previous document as a second witness in the check (Sunday 13.12)

_Agreed 12.12.2026, 21:00. To be built Sunday morning (09:30–15:00) for the demo. It is not in the 22:00 submission and not in SOLUTION.md._

## Why
The "Претходен документ" (discharge letter, referral, lab result) should give the **system** broader context about the admission, so that the new report is checked more intelligently. Today the feature is an island:
- OCR, masking and sections (diagnoses, history, allergies, therapy, recommendations) plus warnings in its own panel;
- nothing reaches the check, the report minimum, the "Не е готово за извоз" box or the DOCX.

## Approaches
1. **The document as a second source of evidence (chosen).** The check uses the document as an additional witness; the document never writes into the report.
2. The document as context for the draft (Qwen gets the sections). Rejected for now: the report would contain undictated facts, an old therapy could be read as current, and changing the prompt puts the measured 23/24 result at risk.
3. Both. Rejected: too much for one morning.

## What gets built
1. **An undictated fact present in the document**, for example a diagnosis or therapy that is not in the dictation but is in the document. It goes from UNSUPPORTED "нема доказ" to **REVIEW_REQUIRED** with the reason "не е диктирано; во претходниот документ: „…“", and the document line as evidence. The doctor ticks it.
   - Never green: an old document does not prove what is true today.
   - Does not count towards the 1/3 doubt threshold (`MAX_DOUBT` in `verify.py:export`).
2. **A red document conflict becomes a fact in the check.** This covers the `warnings()` cases with level `danger` in `document.py` (allergy vs drug in either direction, "no allergies" vs a dictated allergy), plus `patient_match == False`.
   - It becomes **REVIEW_REQUIRED** on the report field it concerns (`allergies`, `medications[i].name`). For the other patient, the field is `document`.
   - It shows in the to-do box and blocks export until ticked.
   - It is ticked, not fixed: the document may be old, and the new dictated allergy may be the correct one.
   - Field `document` → `data-field="document"` on DocumentPanel, so the jump works.
   - `info` warnings stay information only.
3. **DOCX:** a fact from the document says so in its reason, plus one line under the title: "Користен претходен документ за проверка".
4. **Trust:** `/document` returns the sections together with an HMAC signature (`hmac` + `hashlib`, a random key per process in memory, no storage). `/verify` and `/export` take `document: {sections, patient_match, sig}` and **ignore it if the signature does not match**, so a client cannot invent a document that confirms facts.

## Not doing
The document does not fill in fields, does not go to Qwen, is not stored, and its text does not reach the DOCX (the masked text stays only in the panel).

## Constraints and notes for the builder
- **Circular import:** `document.py` already imports `DRUGS`/`same_word` from `verify.py`. The new `document_facts(report, doc, facts)` goes in `document.py`, and `verify.py` imports it locally inside `verify()`/`export()`.
- **Reuse:** `sections()`, `warnings()`, `drugs_in()`, `allergens_in()`, `patient_match` from `document.py`; `target()`/`needs()` from `frontend/src/need.ts`; `fact()` from `verify.py`.
- **Frontend:** App holds the document result (lifted from DocumentPanel via `onDocument`) and sends it in the `/verify` and `/export` bodies. A new document re-runs the check.
- **Tests:**
  - an undictated diagnosis present in the document → REVIEW, not counted in the threshold;
  - an allergy conflict → 409 until ticked;
  - another patient → 409 until ticked;
  - a forged signature → the document is ignored;
  - no document → everything as before (318 tests).
- **Measurement:** run the 3 synthetic documents from `eval/` against the matching dictations and report how many facts changed from "нема доказ" to "во документот", without a false green.
