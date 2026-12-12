# ДиктаМед Guard

<!-- Member 2 assembles. ~400 words, max 700. Each member writes one paragraph for their slice. -->

## Problem

Ако сатурацијата е 96%, а пулсот 82, извештај со разменети вредности ги содржи двете диктирани бројки. За да се открие грешката, секоја бројка мора да се поврзе со својот параметар и единица. Слично, испуштањето на „нема“ го менува значењето на цел наод.

## Solution

ДиктаМед Guard претвора македонски диктат во структуриран нацрт. Лекарот може да ги спореди тврдењата со соодветните реченици од транскриптот и да ги прегледа означените полиња пред извоз.

## Audio → transcript (Member 1)

Лекарот диктира по прегледот во прелистувачот. Аудиото оди на VEZILKA Whisper MK преку gateway-от, а снимки подолги од 30 s се делат на делови од 28 s. Копчињата „Пробај“ користат зачуван излез од Whisper, означен како „кеширан“. Истиот кеш служи како резерва кога gateway-от не одговара. Јавниот линк го штитат лимити: 5 MB, 60 s, 5 снимки во минута по IP и еден Whisper повик наеднаш. На 15 диктати од DictaMed-MK Whisper има WER 9,9% и точно пренесува 85 од 86 бројки. Со шум WER е 11,4%, а бројките 81/86. Латинските термини ги пишува на кирилица, а 6 од 16 со правописна грешка. Ограничување: аудиото е синтетички говор (TTS), а не човечки глас.

## Transcript → report (Member 2)

Локални правила ги заменуваат препознаените идентификатори со ознаки. GLiNER на ВЕЗИЛКА бара дополнителни ентитети. При неуспех обработката запира пред Qwen4. По нормализација на броевите, Qwen4 подготвува 14 полиња. Pydantic ги проверува типовите и структурата на секој лек. Неспоменатите алергии остануваат `null`, а „без алергии“ дава `[]`. Дијагнозата и терапијата бараат изречен исказ. Потеклото на нацртот и намерната грешка се бележат одделно.

На три чисти синтетички развојни транскрипти тимскиот проверувач ги откри сите 18 внесени грешки. На трите непроменети извештаи немаше лажен аларм. При секоја замена на лек беше означена и непроменетата доза. Со тие три дополнителни аларми, прецизноста по поле е 87,5%, а одѕивот е 100%. [Постапката и ограничувањата](backend/REPORT.md) се однесуваат само на развојните примери. Грешките од аудиотранскрипција се надвор од овој експеримент.

Прототипот работи со измислени случаи. Аудиото стигнува до говорниот сервис пред маскирањето на текстот. Можно е да останат непрепознаени имиња. Потребни се независен преглед на референтните извештаи и клиничка валидација.

## Report → evidence (Member 3)

Every fact in the JSON report is checked against the original (not pseudonymised) transcript by deterministic rules, with no LLM involved. RapidFuzz only finds the candidate sentence; a rule decides the status, and a field with no rule gets REVIEW_REQUIRED. The transcript is normalised ("деведесет и шест проценти" → "96 %"). Each vital sign (SpO2, pulse, blood pressure, temperature, dose) needs its keyword, then the number, then the unit within a few words, so a bare number is never evidence. A negation such as "нема", "без" or "негира" just before the term decides fever, allergies and symptoms. A drug or allergen that differs from the dictated sentence is CONTRADICTED, and a field the transcript mentions but the report leaves empty is MISSING. Each fact carries its evidence sentence and character span. The engine never corrects. Before export the server re-verifies and refuses (409) until the doctor has confirmed every flagged fact; the DOCX footer carries the SHA-256 of the approved data. A clearly labelled "Внеси грешка" toggle changes 96 → 98, or flips a negation, to show a CONTRADICTED catch live.

## Models & libraries

Whisper MK, GLiNER и Qwen4 преку ВЕЗИЛКА. FastAPI, Pydantic, RapidFuzz и python-docx.

## Link

[Апликацијата на RepoRun](https://team22--ajhak.reporun.finki.net.mk)

[Репозиториум на тимот](https://github.com/MartinJanev/DictaMed)
