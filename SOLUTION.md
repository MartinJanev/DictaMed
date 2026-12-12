# ДиктаМед Guard

<!-- Member 2 assembles. ~400 words, max 700. Each member writes one paragraph for their slice. -->

## Problem

## Solution

## Audio → transcript (Member 1)

## Transcript → report (Member 2)

## Report → evidence (Member 3)

Every fact in the JSON report is checked against the original (not pseudonymised) transcript by deterministic rules, with no LLM involved. The transcript is split into sentences and normalised ("деведесет и шест проценти" → "96 %", "милиграми" → mg). Numbers (SpO2, days, doses) must match exactly. A negation such as "нема", "без" or "негира" within three words of the term decides `fever` and allergies. Entities are matched with RapidFuzz: if the report names a drug or allergen the dictated sentence does not contain, it is CONTRADICTED rather than merely UNSUPPORTED. A field dictated but absent from the report is MISSING. Each fact carries its evidence sentence and character span. The engine only flags and never corrects; the doctor approves and exports a DOCX whose footer carries the SHA-256 of the approved data. A clearly labelled "Внеси грешка" toggle changes 96 → 98, or flips a negation, to show a CONTRADICTED catch live.

## Models & libraries

## Link
