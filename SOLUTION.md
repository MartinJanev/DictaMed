# ДиктаМед Guard

<!-- Member 2 assembles. ~400 words, max 700. Each member writes one paragraph for their slice. -->

## Problem

## Solution

## Audio → transcript (Member 1)

## Transcript → report (Member 2)

## Report → evidence (Member 3)

Every fact in the JSON report is checked against the original (not pseudonymised) transcript by deterministic rules, with no LLM involved. RapidFuzz only finds the candidate sentence; a rule decides the status, and a field with no rule gets REVIEW_REQUIRED. The transcript is normalised ("деведесет и шест проценти" → "96 %"). Each vital sign (SpO2, pulse, blood pressure, temperature, dose) needs its keyword, then the number, then the unit within a few words, so a bare number is never evidence. A negation such as "нема", "без" or "негира" just before the term decides fever, allergies and symptoms. A drug or allergen that differs from the dictated sentence is CONTRADICTED, and a field the transcript mentions but the report leaves empty is MISSING. Each fact carries its evidence sentence and character span. The engine never corrects. Before export the server re-verifies and refuses (409) until the doctor has confirmed every flagged fact; the DOCX footer carries the SHA-256 of the approved data. A clearly labelled "Внеси грешка" toggle changes 96 → 98, or flips a negation, to show a CONTRADICTED catch live.

## Models & libraries

## Link
