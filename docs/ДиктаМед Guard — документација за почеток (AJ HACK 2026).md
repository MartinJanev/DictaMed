# ДиктаМед Guard — документација за почеток (AJ HACK 2026)

Dec 12, 2026 · @Martin Janev

> **Историски документ од почетокот на хакатонот (12.12, наутро). Не е тековна состојба.** Подоцна сменето:
> - моделот е `qwen4-4`;
> - се користи само `master` (без `develop`);
> - аудиото е до 300 s и 5 MB;
> - freeze е во 21:00, а `/submit` во 21:30.
>
> Тековно: [`SOLUTION.md`](../SOLUTION.md), [`eval/RESULTS.md`](../eval/RESULTS.md) и `docs/задачи-*.md`.

## Преглед и цел за денес

ДиктаМед Guard го претвора македонскиот медицински диктат во структуриран извештај и го проверува секој генериран факт против транскриптот пред докторот да потпише. Идејата одговара директно на предизвикот „Dictation of reports“ од темата Healthcare во [каталогот на ВЕЗИЛКА](https://vezilka.ai/hackathon/datasets/). Во формуларот за интерес на ВЕЗИЛКА, „доктори диктираат извештаи со глас“ е прва наведена типична потреба.

**Проблем.** ASR и LLM прават тивки грешки што се опасни во медицината: 96% станува 98%, „нема температура“ станува „има температура“, пеницилин станува друг лек.

**Цел.** Систем што не само пишува извештај, туку покажува доказ за секој факт и ги означува фактите без доказ.

**MVP до сабота 22:00** (оценката најмногу ја носи работното демо, K1 = 25%):

1. Снимање во прелистувач и транскрипција преку ВЕЗИЛКА gateway.
2. Псевдонимизација со Regex + GLiNER пред повикот кон LLM.
3. JSON извештај со Qwen4 и Pydantic шема.
4. Verification Engine со детерминистички проверки за бројки, негации и ентитети.
5. Екран за докторска проверка и DOCX извоз.

**Надвор од MVP (недела или подоцна):** двајца говорници, споредба со Gemma 4 MK и VezilkaLLM, PDF, fine-tuning.

## Инфраструктура на хакатонот

Сите модели се повикуваат преку еден OpenAI-компатибилен gateway (LiteLLM) со еден тимски клуч; моделите не ги хостираме ние. Апликацијата се поставува на RepoRun, кој има само 2 CPU и 2 GB RAM по тим, па таму не може да работи ниту еден модел локално.

| Поставка | Вредност |
| --- | --- |
| Base URL | `https://litellm.vezilka.ai/v1` |
| Клуч | `Authorization: Bearer <api_key>`, во променлива `VEZILKA_API_KEY` (никогаш во Git) |
| LLM | `qwen4-1` (Qwen4 35B-A3B) на `/chat/completions` |
| Говор во текст | `whisper` на `/audio/transcriptions`; Moonshine Base и Tiny на истиот endpoint (точното име: `GET /v1/models`) |
| Лични податоци (NER) | `gliner-ner` на `/chat/completions`, враќа JSON со `entities` |
| Embeddings | `qwen3-embedding-0.6b` на `/embeddings` |
| Deploy | [RepoRun](https://reporun.finki.net.mk): `docker-compose.yml` + `stack.yml`, 2 CPU, 2 GB RAM, 4 GB диск по тим |

**Правила за Qwen4 што ни се битни:**

- Еден Qwen барање по тимски клуч во исто време; другите чекаат во ред до 100 минути. Повиците одат секвенцијално.
- За брз одговор: `extra_body={"chat_template_kwargs": {"enable_thinking": False}}` и `temperature=0`.
- Ако размислувањето е вклучено, `max_tokens` мора да е висок, бидејќи reasoning токените се трошат од излезниот буџет.
- На зафатен уред очекувај 30–50 токени/s по сесија; streaming и долги timeout-и.

**Правила за RepoRun:** `cpus` и `mem_limit` на секој сервис, без `ports` (се отвора во `stack.yml`), без `env_file` (клучот оди во RepoRun env), слушај на `0.0.0.0`. RepoRun поставува само тоа што е push-нато во Git.

**Рокови:**

| Кога | Што | Каде |
| --- | --- | --- |
| Сабота 22:00 | `/submit`: SOLUTION.md (околу 400 збора, макс. 700) + јавен линк до апликацијата | Discord |
| Сабота 24:00 | Финалисти (до 20 тима) | #најави |
| Недела 15:00 | `/presentation`, потоа финале: 4 мин. говор со демо + 3 мин. прашања | Discord, A1 |

Критериуми: K1 работно решение 25%, K2 влијание 20%, K3 иновативност 15%, K4 изводливост 15%, K5 придонес кон ВЕЗИЛКА 15%, K6 доверлива AI 5%, K7 презентација 5%. Здравството е приоритетна област за K5.

## AI модели

За денес главниот LLM е Qwen4 (`qwen4-1`), бидејќи Macedonian Gemma 4 E4B и VezilkaLLM-Instruct постојат на Hugging Face, но не се на gateway-от. Двата македонски LLM остануваат експеримент: ги бараме од организаторите во #ресурси (имаат слободен VRAM) или ги пуштаме за споредба во недела.

### Говор во текст (ASR)

| Модел | Линк | Параметри | WER / CER (FINKI benchmark) | Лиценца | Улога |
| --- | --- | --- | --- | --- | --- |
| VEZILKA Whisper Large V3 Turbo MK (LoRA) | [vezilka-whisper-large-v3-turbo-mk-lora](https://huggingface.co/vezilka-ai/vezilka-whisper-large-v3-turbo-mk-lora) | LoRA (rank 64) врз openai/whisper-large-v3-turbo | 4.51% / 1.52% | CC BY-NC 4.0 | Главен ASR |
| VEZILKA Whisper MK, ggml | [vezilka-whisper-large-v3-turbo-mk-ggml](https://huggingface.co/vezilka-ai/vezilka-whisper-large-v3-turbo-mk-ggml) | исто, за whisper.cpp | — | — | Локално тестирање |
| VEZILKA Moonshine Base MK | [vezilka-moonshine-base-mk](https://huggingface.co/vezilka-ai/vezilka-moonshine-base-mk) | 61.5M | 10.21% / 3.94% | Apache-2.0 | Споредба (систем D) |
| VEZILKA Moonshine Tiny MK | [vezilka-moonshine-tiny-mk-lr5e-4](https://huggingface.co/vezilka-ai/vezilka-moonshine-tiny-mk-lr5e-4) | 27.1M | 12.06% / 5.33% | Apache-2.0 | Слаб хардвер |
| Moonshine Base MK, GGUF | [vezilka-moonshine-base-mk-GGUF](https://huggingface.co/vezilka-ai/vezilka-moonshine-base-mk-GGUF) | 61.5M | — | — | Локално тестирање |

Картичката на Whisper LoRA предупредува дека драфт-транскриптите на benchmark-от доаѓаат од истиот адаптер, па 4.51% може да е оптимистички. Whisper слуша прозорци од 30 секунди; подолг диктат бара chunking. Сите бројки се за предавања, не за медицински термини: тоа го мериме ние со DictaMed-MK.

### Генерирање извештај (LLM)

| Модел | Линк | Големина | На gateway | Улога |
| --- | --- | --- | --- | --- |
| Qwen4 35B-A3B | gateway: `qwen4-1` | 35B, 3B активни | Да | Главен LLM денес |
| Macedonian Gemma 4 E4B Instruct | [mk-gemma-4-e4b-it](https://huggingface.co/vezilka-ai/mk-gemma-4-e4b-it) | \~9B (BF16) | Не | Експеримент; страницата нема model card |
| VezilkaLLM-Instruct | [VezilkaLLM-Instruct](https://huggingface.co/vezilka-ai/VezilkaLLM-Instruct) | \~4B (gemma3\_text) | Не | Втор експеримент |
| VezilkaLLM (base) | [VezilkaLLM](https://huggingface.co/finki-ukim/VezilkaLLM) | 4B, Gemma 3 4B | Не | Само за fine-tuning |

### Лични податоци и пребарување

| Модел | Линк | Лиценца | Улога |
| --- | --- | --- | --- |
| GLiNER (gateway) | gateway: `gliner-ner` | — | Имиња, локации, организации пред LLM |
| GLiNER Multi v2.1 | [urchade/gliner\_multi-v2.1](https://huggingface.co/urchade/gliner_multi-v2.1) | Apache-2.0 | Референтен модел, локален тест со `pip install gliner` |
| Qwen3 Embedding 0.6B | gateway: `qwen3-embedding-0.6b` | — | Опционално: семантичко поврзување факт → реченица |

Сите VEZILKA модели и datasets: [huggingface.co/vezilka-ai](https://huggingface.co/vezilka-ai).

## Datasets

Не постои јавен dataset со македонски медицински диктат и структуриран извештај, па главната евалуација е на сопствениот DictaMed-MK. Македонските speech datasets мерат општ ASR, а англиските медицински служат за benchmark и за дизајн на шемата.

| Dataset | Јазик | Содржина | За што го користиме | Лиценца / услови |
| --- | --- | --- | --- | --- |
| DictaMed-MK (наш) | mk | 15–30 симулирани диктати со JSON и критични факти | Главна евалуација | Наш, сите случаи измислени |
| [VEZILKA Macedonian Speech](https://huggingface.co/datasets/vezilka-ai/macedonian-speech) | mk | \~3.448 h: предавања FINKI, Собрание, дијалекти; FINKI benchmark \~6 h (само test) | Општ ASR, WER/CER | CC-BY-4.0; секој клип ја чува својата лиценца |
| [Common Voice 23.0 MK](https://datacollective.mozillafoundation.org/datasets/cmflnuzw674xck80zlmjw3dea) | mk | Читан говор, 1.01 GB, MP3 | Општ ASR | CC-0 |
| [FLEURS](https://huggingface.co/datasets/google/fleurs) | mk | 973 test изјави во македонскиот subset | Брз ASR тест | види страница |
| [Synthetic Medical Dictation](https://huggingface.co/datasets/modulate/synthetic-medical-dictation) | en | 1.8k редови (462 test, 1.34k dev), синтетички гласови, 6 аудиоуслови (clean, telephone, ward…) | Медицински ASR benchmark, отпорност на шум | CC BY 4.0 |
| [Med-Dictate](https://huggingface.co/datasets/corti/med-dictate) | en, de, fr | 40 човечки диктати (24 en, 9 de, 7 fr), означени медицински термини | Евалуација на ASR | Само евалуација: забрането тренирање и fine-tuning |
| [PriMock57](https://github.com/babylonhealth/primock57) | en | 57 симулирани консултации: аудио, транскрипти, белешки | End-to-end тест, идна верзија со двајца говорници | види LICENSE.md во repo |
| [Fareez et al. 2022](https://doi.org/10.1038/s41597-022-01423-1) | en | 272 mp3 + транскрипти, OSCE, главно респираторни случаи | Медицинска транскрипција | види figshare од трудот |
| [ACI-Bench](https://github.com/wyim/aci-bench) | en | Разговори + клинички белешки (67 train, 20 valid, 3×40 test) | Генерирање извештаи | CC BY 4.0 |
| [MTS-Dialog](https://github.com/abachaa/MTS-Dialog) | en | \~1.7k разговори со белешки, 20 секции (HPI, Medications, Plan…) | Секции на шемата | CC BY 4.0 |
| [MEDIQA-CORR-2024](https://github.com/abachaa/MEDIQA-CORR-2024) | en | Клинички текстови со една грешка или без грешка (2.189 + 574 + 160) | Дополнителен benchmark за верификација | Лиценца не е наведена |

За тестирање на GLiNER на македонски имиња, каталогот на ВЕЗИЛКА го наведува WikiANN со околу 12.000 македонски редови (PERSON, LOC, ORG). Здравствената тема во [каталогот](https://vezilka.ai/hackathon/datasets/) нуди само FDG-PET-CT-Lesions и MIMIC-IV Demo, кои не се за диктат.

## Архитектура

&#91;embedded content: архитектура · 7 чекори, 4 модели на gateway-от\]

Само псевдонимизираниот транскрипт оди до Qwen4. Мапирањето \[PERSON\_1\] → име и оригиналниот транскрипт остануваат во нашиот stack, а Verification Engine ги споредува фактите од JSON со оригиналот.

## Medical Evidence Verification Engine

Секој факт од JSON извештајот добива статус и доказ (реченица од транскриптот) пред да стигне до докторот; ова е нашата алгоритамска иновација и разликата од обичен Whisper + LLM. Engine-от никогаш не поправа сам: само означува, а одлуката е на докторот.

| Механизам | Што проверува | Како во MVP | Грешка што ја фаќа |
| --- | --- | --- | --- |
| Numerical Consistency | Тројка параметар + вредност + единица: SpO2, пулс, крвен притисок, температура, доза | По еден regex за секој параметар: клучен збор („сатурација“, „пулс“, „притисок“…), па бројка, па единица во краток прозорец; нормализација на бројки („деведесет и шест“ → 96) и единици („милиграми“ → mg). Самата бројка во транскриптот не е доказ | 96% станува 98%; пулс 96 се чита како сатурација 96 |
| Negation Preservation | Негации, алергии | Прозорец пред терминот: „нема“, „не“, „без“, „негира“. `fever: false` и `allergies: []` бараат негиран доказ; `null` значи „не е споменато“ | „Нема температура“ станува „има температура“ |
| Entity Consistency | Лекови, алергени, дијагнози | Нормализирано точно совпаѓање со термин во реченицата-кандидат + мал речник на лекови | Пеницилин станува друг лек |
| Evidence Retrieval | Каде во транскриптот се зборува за фактот | RapidFuzz ја наоѓа најсличната реченица-кандидат. Служи само за пребарување, не како доказ за точност | — |

| Статус | Кога се доделува | Боја во UI |
| --- | --- | --- |
| SUPPORTED | Доказ пронајден, вредноста се совпаѓа | Зелена |
| CONTRADICTED | Доказ пронајден, но бројка, негација или ентитет се разликува | Црвена |
| UNSUPPORTED | Нема доказ во транскриптот | Портокалова |
| MISSING | Критичен факт е во транскриптот, а го нема во JSON | Сива |
| REVIEW\_REQUIRED | Слабо совпаѓање или нејасна негација | Жолта |

Статусот секогаш го одредува детерминистичко правило врз реченицата-кандидат. Поле без правило (на пр. препораки во слободен текст) добива REVIEW\_REQUIRED, никогаш SUPPORTED. LLM проверка, ако ја додадеме, може да предложи REVIEW\_REQUIRED, но не може да поништи CONTRADICTED. LLM-от има строга инструкција само да извлекува од транскриптот, без сопствена дијагноза или терапија; `diagnosis` и `therapy` се `null` ако докторот не ги кажал.

По секое уредување од докторот, верификацијата се пушта повторно. Одобрувањето и export-от ги контролира backend-от: `/export` ја повторува верификацијата на сервер и одбива export ако некој факт со статус различен од SUPPORTED не е експлицитно потврден од докторот (`acknowledged`).

## DictaMed-MK: сопствен dataset

DictaMed-MK е нашиот придонес кон ВЕЗИЛКА (K5): мал benchmark со симулирани македонски медицински диктати и рачно проверени извештаи. За демото денес доволни се 3 диктати; за хакатонот 15 (секој член по 5), а целта потоа е 30: по 5 од пулмологија, кардиологија, општа медицина, ендокринологија, гастроентерологија и неврологија.

Секој пример има аудиоснимка, точен рачен транскрипт, очекуван JSON извештај и листа критични факти:

```json
{
  "id": "DM_001",
  "language": "mk",
  "specialty": "pulmonology",
  "synthetic": true,
  "audio": "DM_001.wav",
  "reference_transcript": "Пациентот има кашлица пет дена, нема температура. Сатурација 96 проценти. Алергија на пеницилин.",
  "gold_report": {
    "symptoms": ["кашлица"],
    "duration_days": 5,
    "fever": false,
    "spo2": 96,
    "allergies": ["пеницилин"],
    "diagnosis": null,
    "therapy": null
  },
  "critical_facts": ["кашлица", "5 дена", "нема температура", "SpO2 96%", "алергија на пеницилин"]
}
```

**Правила за снимање:**

- Сите случаи се измислени; нема вистински пациентски податоци. Имињата и ЕМБГ се измислени и служат за тест на псевдонимизацијата.
- Секој диктат содржи барем една бројка со единица, една негација и еден лек или алерген.
- Рачниот транскрипт и gold JSON се пишуваат пред да се види излезот од моделите.
- WAV, 16 kHz, моно; најмалку еден диктат по член со позадински шум.
- Идеално, извештаите ги прегледува медицинско лице пред да се користат за научна евалуација.

## Експерименти и метрики

Експериментите се за недела и по хакатонот; до 22:00 само го наведуваме планот во SOLUTION.md. Споредбата A–C го мери придонесот на верификацијата, а C–D влијанието на ASR моделот.

| Систем | Архитектура |
| --- | --- |
| A | Whisper + LLM со слободен текст |
| B | Whisper + LLM со JSON шема |
| C | Whisper + JSON + Verification Engine |
| D | Moonshine + JSON + Verification Engine |

| Метрика | Што мери | Референца |
| --- | --- | --- |
| WER, CER | Грешки во препознавање зборови и карактери | Рачен транскрипт (JiWER) |
| Medical Term Recall | Зачувани медицински термини | `critical_facts` од DictaMed-MK |
| Numerical Accuracy | Точен параметар + вредност + единица | gold\_report |
| Negation Accuracy | Негации (`False` или `[]` наспроти `None`) | gold\_report |
| Hallucination Rate | Генерирани факти што ги нема во gold\_report | gold\_report |
| Omission Rate | Факти од gold\_report што ги нема во генерираниот извештај | gold\_report |
| Verification Precision / Recall | Дали Engine-от ги означува вистинските грешки и само нив | Грешки добиени од споредба со gold\_report |
| Latency | Време од аудио до извештај | Мерење по чекор во backend |

Ниту една метрика не се пресметува од статусите на самиот Engine. Прво генерираниот извештај се споредува со независниот gold\_report, а добиените вистински грешки се етикети за precision/recall на Engine-от. Секој LLM систем се тестира двапати, со рачниот и со ASR транскриптот, за да се одделат грешките на говорот од грешките на генерирањето.

### Error Injection тест (денес)

Ова е првиот мерлив резултат за SOLUTION.md. За секој gold\_report правиме детерминистички мутации, без LLM. Непроменетиот gold\_report мора да добие само SUPPORTED, а секоја мутација има очекуван статус.

| Мутација | Пример | Очекуван статус |
| --- | --- | --- |
| Променета бројка | `spo2` 96 → 98 | CONTRADICTED |
| Променета единица | 500 mg → 500 g | CONTRADICTED |
| Свртена негација | `fever` False → True | CONTRADICTED |
| Заменет лек или алерген | пеницилин → амоксицилин | CONTRADICTED |
| Измислена дијагноза | `diagnosis` null → „пневмонија“ | UNSUPPORTED |
| Испуштен факт | `allergies` → None | MISSING |

Резултатот се пишува како „X од Y внесени грешки фатени, Z лажни аларми на gold извештаите“. Тестот работи врз чист транскрипт и го мери само Engine-от, не и ASR грешките.

До 22:00 градиме едно тенко демо од крај до крај, не целосен систем: еден диктат минува низ сите чекори, а Verification Engine видливо фаќа грешка. Жирито во сабота го чита SOLUTION.md и го отвора линкот, па линкот мора да работи и без микрофон и без македонски медицински диктат од нивна страна.

**Што мора да има демото:**

- Копче „Сними“ и три копчиња „Пробај со пример“ со подготвени диктати (пулмологија, кардиологија, општа медицина).
- Три панели: транскрипт, извештај и докази; секој факт со боја на статусот и реченицата-доказ под него.
- Прекинувач „Внеси грешка“ што намерно менува 96 → 98 или ја брише негацијата, за жирито да види CONTRADICTED. Во UI јасно пишува дека грешката е симулирана.
- Копче „Одобри и извези DOCX“ со SHA-256 хеш во подножјето.

**Што чека (може со mock или подоцна):** MISSING и Evidence Grounding преку embeddings, Moonshine споредба, Gemma/VezilkaLLM, PDF, метрики.

Секој член поседува еден слајс од крај до крај: свој endpoint, своја frontend компонента и свои тестови. Слајсовите се поврзуваат само преку JSON шемата и заедничките тест-примери, па никој не чека никого до интеграцијата во 18:00.

| Член | Слајс | Backend | Frontend компонента | Дополнително |
| --- | --- | --- | --- | --- |
| Член 1 - Lamp | Аудио → транскрипт | `routers/transcribe.py`: `POST /transcribe`, FFmpeg + `whisper`, chunking над 30 s | `RecorderPanel.tsx`: снимање, 3 копчиња „Пробај со пример“, приказ на транскриптот | Dockerfile и RepoRun deploy; ги снима 3-те демо аудио; ограничувања на јавниот API; поле `source` |
| Член 2 - MakyBoss | Транскрипт → извештај | `routers/report.py`: псевдонимизација (Regex + `gliner-ner`), `qwen4-1`, Pydantic валидација | `ReportPanel.tsx`: полињата од извештајот, уредување на вредност | Ја склопува SOLUTION.md; проширена `Report` шема; Error Injection тест |
| Член 3 - Martanac  | Извештај → докази | `routers/verify.py`: бројки, негации, ентитети (RapidFuzz), „Внеси грешка“ | `EvidencePanel.tsx`: листа факти со боја по статус и реченица-доказ, копче DOCX | `POST /export`: повторна верификација на сервер, python-docx + SHA-256 |

**Правила за независност:**

- Заедничките фајлови (`schema.py`, `vezilka.py`, `App.tsx`, `samples/fixtures/`) се пишуваат заедно во првите 30 минути. Потоа се менуваат само по договор во тимскиот канал.
- Секој слајс го чита својот влез од fixtures, не од излезот на другиот слајс. Член 2 тестира со рачно напишан транскрипт, Член 3 со транскрипт и gold JSON.
- Секој работи само во своите фајлови (свој router, свој панел, свој тест), па merge конфликти речиси нема. `main` секогаш треба да може да се deploy-не.
- Интеграцијата е само замена: `App.tsx` го праќа излезот од претходниот endpoint наместо fixture. Fixtures остануваат како резерва ако gateway-от е бавен.

**Контролни точки:**

1. **Првите 30 минути, сите заедно:** `schema.py` (договорот од „Почетен setup“), `App.tsx` со три празни панели, hello-world на RepoRun. Секој пишува по еден fixture (пулмологија, кардиологија, општа медицина): транскрипт, gold JSON и очекувани факти. Тоа се и првите три примери од DictaMed-MK.
2. **До 18:00, секој сам:** endpoint + панел + 2–3 pytest теста за својот слајс, сè врз fixtures.
3. **18:00–18:30, интеграција:** `App.tsx` ги повикува трите endpoints по ред (1 → 2 → 3), уште на факултет. Од 18:30 работата продолжува од дома.
4. **До 20:30:** сите три примери минуваат од крај до крај на RepoRun; „Внеси грешка“ работи.
5. **21:15:** feature freeze. Само поправки на грешки и SOLUTION.md.
6. **21:30:** некој надвор од тимот го отвора линкот и го пробува без објаснување.
7. **21:45:** `/submit` со SOLUTION.md и линкот, потоа `/submission` за проверка. Може повторно до 22:00.

Ако почнувате подоцна од попладне, поместете ги точките 2–4, но точките 5–7 останете ги исти. Во недела (ако сте финалисти): Moonshine споредба, мал DictaMed-MK, бројки за метриките и 4-минутна презентација.

## Затворање на слајс 1: задачи по член (1 час)

**Цел.** Слајс 1 е сегашниот pipeline од крај до крај: аудио → извештај → докази → DOCX. Го затвораме за 1 час, како сопствен рок, за да остане време за слајс 2 и 3. На крајот на часот pipeline-от е безбеден и поставен на RepoRun. Ова не е рокот на жирито.

Состојбата е проверена на `develop` @ `770ea0c`, по PR #3 и #4. Секој проблем подолу е репродуциран со вистински повик кон `/verify` и `/export`.

| Проблем | Сега | Причина во кодот | Сопственик |
| --- | --- | --- | --- |
| Парацетамол 500 mg и ибупрофен 200 mg, дозите заменети во извештајот | двете дози SUPPORTED | `check_medication` прифаќа која било доза од целата реченица (`DOSE.findall(s[3])`) | Martanac |
| „Нема алергија на пеницилин“ → `allergies: []` | SUPPORTED, export 200 | `check_entity`: `[]` е SUPPORTED штом „алерг“ е негирано, без да провери дали е именуван алерген | Martanac |
| „Температура 37,5 степени“ → `fever: true` | SUPPORTED, export 200 | `check_fever`: секое ненегирано „температур“ значи „има температура“, и кога е само мерење | Martanac |
| Нема лимит 60 s / 5 MB / по IP | нема | `transcribe.py` нема ниту лимит ниту семафора | Lamp |
| `stack.yml` има `access: team` | жирито можеби не може да влезе | непроверено | Lamp |
| ReportPanel не се уредува; изворот на извештајот не се гледа | `<pre>` со TODO | изворот (`live/cached/rules`) оди само во header `X-Report-Source` | MakyBoss |
| GitHub отвора `master` | стара верзија (`ee272ab`) | `develop` уште не е споен во `master` | сите, на крај |

**Распоред (T = почеток):**

1. **T+0–45:** секој работи паралелно на своја гранка, само во своите фајлови.
2. **T+45:** PR кон `develop`, сите `pytest` зелени, frontend build успешен.
3. **T+55:** PR `develop` → `master`, deploy на RepoRun, трите примери преку линкот. Слајс 1 е затворен; почнуваат слајс 2 и 3.

Правило: во овој час нема нови функции. Задача што не е готова до T+45 оди во „Backlog за слајс 2“ подолу. Пасусите за SOLUTION.md чекаат до крај.

### Martanac (Член 3): `verify.py`, `test_verify.py` 🔴 прв приоритет

Сега серверот дозволува DOCX export за трите погрешни извештаи. Ова е најважната поправка.

- [ ] **Доза по лек.** Во `check_medication` земи ги само дозите помеѓу името на *овој* лек и следниот лек (или крајот на реченицата), не сите дози во реченицата. Тест: заменетите дози → `CONTRADICTED`.
- [ ] **Конкретна алергија не е „без алергии“.** `allergies: []` е SUPPORTED само ако негираната реченица не именува алерген (термин од `DRUGS` или збор по „на“). „Нема алергија на пеницилин“ → `REVIEW_REQUIRED`, причина: „негирана е конкретна алергија“.
- [ ] **Мерење не е треска.** Ако реченицата за температура има само измерена вредност, без „треска“, „фебрил“ или „има температура“, тогаш `fever: true` → `REVIEW_REQUIRED`, причина: „измерена вредност, не исказ за температура“. `temperature_c` и понатаму се проверува како бројка.
- [ ] Во сите три теста провери и дека `/export` без `acknowledged` враќа **409**.

**Готово кога:** 3 нови теста, сите `pytest` зелени, Error Injection и понатаму 18/18 без лажни аларми.

### Lamp (Член 1): `transcribe.py`, `test_transcribe.py`, `requirements.txt`, `stack.yml`, deploy 🔴

- [ ] **Пристап за жирито (прво, веднаш):** прашај во #техничка-помош дали постои јавен `access` тип и постави го во `stack.yml`.
- [ ] **Лимити:**
  - `len(data) > 5 MB` → 413.
  - По `_to_wav`, ако `duration > 60` → 413.
  - Една `threading.Semaphore(1)` околу повиците кон Whisper.
  - Лимит по IP: речник со времиња во меморија, на пр. 5 барања во минута → 429. Зад proxy земи `X-Forwarded-For`, ако постои.
  - Ограничувањето „меморија, еден процес“ означи го во коментар.
- [ ] 3 теста: 413 за големина, 413 за траење, 429.
- [ ] `imageio-ffmpeg` во `requirements.txt`, за да минуваат тестовите за транскрипција и локално без системски ffmpeg.
- [ ] **T+55:** deploy од `master` на RepoRun. Преку линкот пробај ги трите копчиња „Пробај“ и една снимка.

**Готово кога:** нови тестови зелени, линкот се отвора надвор од тимот (или имаме одговор од организаторите).

### MakyBoss (Член 2): `ReportPanel.tsx`, `report.py` 🟠

- [ ] **Уредување во ReportPanel.** Едно поле по поле од извештајот:
  - бројка или текст;
  - checkbox за `fever`;
  - листите одделени со запирка;
  - лековите како редови `name / dose / unit / frequency`.

  При секоја промена: `onChange(report)`. `App.tsx` веќе ја повторува верификацијата при секоја промена (`useEffect`).
- [ ] **Ознака за изворот на извештајот:** „во живо“ / „кеширан“ / „локални правила“. Го чита `X-Report-Source` во `App.tsx` (заеднички фајл: договор во каналот) и го праќа до `ReportPanel`. „Локални правила“ мора да се гледа, бидејќи тогаш DM_002 го пропушта лекот.
- [ ] (само ако остане време) Во резервниот режим `rules`, спој ги разделените имиња на лекови („би сопролол“ → бисопролол) со `verify.suspect_drug` / `DRUGS`.

**Готово кога:** вредноста се уредува и статусот во EvidencePanel веднаш се менува; ознаката се гледа за сите три примери.

### Сите

- `source` и `injected` веќе се пренесуваат до `/export` (`b257d57`). Само провери дека за копче „Пробај“ DOCX пишува „Извор: кеширан пример“.
- Секој своја гранка → PR кон `develop`. Туѓи фајлови само по договор во каналот.

### Backlog за слајс 2 (се пополнува на T+45)

- Задачите од горе што не се завршени до T+45.
- SOLUTION.md: пасусот за Член 1 (Whisper + chunking, кеш и резерва, лимити, WER од `eval/RESULTS.md`) и склопување до 700 зборови.

## Почетен setup

Еден контејнер е доволен за демото: FastAPI ги служи и API-то и изградениот React, а FFmpeg е инсталиран во истиот image. Така има помалку проблеми со 2 CPU и 2 GB RAM на RepoRun.

```
diktamed-guard/
├─ backend/app/main.py                   # заедничко: ги вклучува трите routers + static React
├─ backend/app/schema.py                 # заедничко: Pydantic договор (подолу)
├─ backend/app/vezilka.py                # заедничко: OpenAI клиент кон gateway-от
├─ backend/app/routers/transcribe.py     # Член 1
├─ backend/app/routers/report.py         # Член 2 (+ псевдонимизација)
├─ backend/app/routers/verify.py         # Член 3 (+ /export)
├─ backend/tests/test_<слајс>.py         # секој свој
├─ frontend/src/App.tsx                  # заедничко: три панели
├─ frontend/src/panels/RecorderPanel.tsx # Член 1
├─ frontend/src/panels/ReportPanel.tsx   # Член 2
├─ frontend/src/panels/EvidencePanel.tsx # Член 3
├─ samples/fixtures/DM_001..003.json     # заеднички влезови: транскрипт, gold JSON, очекувани факти
├─ samples/audio/                        # 3 демо диктати (.wav)
├─ Dockerfile                            # python + ffmpeg + build на frontend
├─ docker-compose.yml
├─ stack.yml
└─ SOLUTION.md
```

### API договор (се договара во првите 30 минути)

| Endpoint | Влез | Излез | Сопственик |
| --- | --- | --- | --- |
| `POST /transcribe` | аудио (multipart, webm или wav) | `{"transcript": "...", "source": "live"}` | Член 1 |
| `POST /report` | `{"transcript": "..."}` | `Report` | Член 2 |
| `POST /verify` | `{"transcript": "...", "report": Report, "inject_error": false}` | `{"facts": [Fact]}` | Член 3 |
| `POST /export` | `ReportResponse` (со `acknowledged`) + име на доктор | DOCX + `sha256`, или 409 ако има непотврдени факти | Член 3 |

**Ограничувања за јавниот API** (линкот го троши тимскиот клуч, а Qwen обработува едно барање по клуч): аудио до 60 s и 5 MB, транскрипт до 4.000 знаци, лимит на барања по IP и една семафора за повиците кон gateway-от. Копчињата „Пробај со пример“ ги користат кешираните резултати, означени со `source: cached`.

```python
from enum import Enum
from typing import Literal
from pydantic import BaseModel

class Status(str, Enum):
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    UNSUPPORTED = "UNSUPPORTED"
    MISSING = "MISSING"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"

# Правило: None = не е споменато; False или [] = експлицитно негирано.
class Medication(BaseModel):
    name: str
    dose: float | None = None
    unit: str | None = None          # "mg", "ml", "IU"
    frequency: str | None = None     # "2 пати дневно"

class Report(BaseModel):
    symptoms: list[str] | None = None
    duration_days: int | None = None
    fever: bool | None = None              # False = „нема температура“
    temperature_c: float | None = None     # измерена вредност
    spo2: int | None = None                # %
    pulse_bpm: int | None = None
    bp_systolic: int | None = None         # mmHg
    bp_diastolic: int | None = None        # mmHg
    allergies: list[str] | None = None     # [] = „нема алергии“
    medications: list[Medication] | None = None
    recommendations: list[str] | None = None
    follow_up_days: int | None = None
    diagnosis: str | None = None           # само ако докторот го кажал
    therapy: str | None = None             # само ако докторот го кажал

class Fact(BaseModel):
    field: str                     # "spo2", "medications[0].dose"
    value: str | int | float | bool | None
    unit: str | None = None
    status: Status
    evidence: str | None = None    # реченица од транскриптот
    span: tuple[int, int] | None = None
    reason: str | None = None      # зошто CONTRADICTED или REVIEW_REQUIRED

class ReportResponse(BaseModel):
    transcript: str
    report: Report
    facts: list[Fact]
    source: Literal["live", "cached", "injected"] = "live"
    acknowledged: list[str] = []   # полиња што докторот експлицитно ги потврдил
```

### Повици кон gateway-от

```python
import os, json
from openai import OpenAI

client = OpenAI(base_url="https://litellm.vezilka.ai/v1",
                api_key=os.environ["VEZILKA_API_KEY"])

# говор → текст
with open("samples/DM_001.wav", "rb") as f:
    transcript = client.audio.transcriptions.create(model="whisper", file=f).text

# лични податоци
ner = client.chat.completions.create(model="gliner-ner",
        messages=[{"role": "user", "content": transcript}])
entities = json.loads(ner.choices[0].message.content)["entities"]

# псевдонимизиран транскрипт → JSON извештај
reply = client.chat.completions.create(
    model="qwen4-1", temperature=0,
    messages=[{"role": "system", "content": SYSTEM_PROMPT},
              {"role": "user", "content": pseudo_text}],
    extra_body={"chat_template_kwargs": {"enable_thinking": False}},
)
report = Report.model_validate_json(reply.choices[0].message.content)
```

Ако Qwen4 го завитка JSON во \`\`\` или валидацијата падне, исечи го блокот и повтори еднаш со пораката за грешка. Полињата во `entities` испечати ги при првиот повик; на слајдот се гледаат тип, текст и score. Конверзија на аудио од прелистувачот: `ffmpeg -i in.webm -ar 16000 -ac 1 out.wav`.

### Deploy на RepoRun

```yaml
# docker-compose.yml
services:
  app:
    build: .
    cpus: 1.5
    mem_limit: 1g
    environment:
      VEZILKA_API_KEY: ${VEZILKA_API_KEY}  # вредноста е во RepoRun env values; провери во Guide
```

```yaml
# stack.yml
version: 1
ingress:
  - name: app
    service: app
    port: 8000
    primary: true
    access:
      type: team
```

Uvicorn мора да слуша на `0.0.0.0:8000`. RepoRun skill за coding агент: `git clone git@gitlab.finki.ukim.mk:reporun/reporun-skill.git .agents/skills/reporun`.

### Библиотеки

| Библиотека | За што | Линк |
| --- | --- | --- |
| FastAPI | Backend | [fastapi.tiangolo.com](https://fastapi.tiangolo.com) |
| Pydantic | Шема и валидација | [docs.pydantic.dev](https://docs.pydantic.dev) |
| openai (Python) | Клиент кон gateway-от | [github.com/openai/openai-python](https://github.com/openai/openai-python) |
| RapidFuzz | Приближно совпаѓање | [github.com/rapidfuzz/RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) |
| python-docx | DOCX извештај | [python-docx.readthedocs.io](https://python-docx.readthedocs.io) |
| JiWER | WER и CER | [github.com/jitsi/jiwer](https://github.com/jitsi/jiwer) |
| Pytest | Тестови | [docs.pytest.org](https://docs.pytest.org) |
| FFmpeg | Конверзија на аудио | [ffmpeg.org](https://ffmpeg.org) |
| MediaRecorder API | Снимање во прелистувач | [MDN](https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder) |
| hashlib (SHA-256) | Audit хеш, стандардна библиотека | [docs.python.org](https://docs.python.org/3/library/hashlib.html) |

Кодот се пишува за време на хакатонот; секоја библиотека и модел се наведуваат во SOLUTION.md.

## Ризици и отворени прашања

Најголем ризик за денес е линкот: тимскиот пристап на RepoRun е само за најавени членови, а жирито бара линк што се отвора без помош. Ова се прашува веднаш.

- [ ] Прашај во #техничка-помош како жирито го отвора RepoRun линкот (дали постои јавен `access` тип).
- [ ] Провери дали `whisper` на gateway-от е VEZILKA MK верзијата или оригиналниот Whisper (прашај или спореди еден диктат).
- [ ] Провери ги endpoints на gateway-от со вистински повик: `/audio/transcriptions`, `/chat/completions` за `qwen4-1` и `gliner-ner`; `GET /v1/models` за имињата на Moonshine.
- [ ] Прашај во #ресурси дали можат да ги сервираат mk-gemma-4-e4b-it и VezilkaLLM-Instruct.

| Ризик | Последица | Решение |
| --- | --- | --- |
| Јавниот линк го троши тимскиот клуч | Странец го блокира Qwen (едно барање по клуч) и го руши демото | Ограничувањата од „Почетен setup“: големина на аудио, лимит по IP, семафора |
| Qwen4 е бавен или редот е долг | Демото чека минути | `enable_thinking: False`; кеш за 3-те примери |
| Кеширани и симулирани резултати | Жирито може да мисли дека се живи | Поле `source: live \| cached \| injected` и видлива ознака во UI |
| Псевдонимизацијата е ограничена | Аудиото и транскриптот со имиња стигнуваат до Whisper и GLiNER пред маскирањето; маскирањето го штити само повикот кон LLM | Само синтетички пациенти; сите модели се на инфраструктурата на ВЕЗИЛКА и ФИНКИ; ограничувањето е наведено и во SOLUTION.md |
| GLiNER слабо препознава македонски имиња | Име стигнува до LLM | Regex за ЕМБГ и телефон секогаш; тест на WikiANN mk во недела |
| ASR грешки во медицински термини | Погрешен доказ | Повеќе REVIEW\_REQUIRED; докторот го слуша аудиото |
| Whisper MK LoRA е CC BY-NC 4.0 | За комерцијална употреба треба договор (K4) | Moonshine MK е Apache-2.0: оттука и систем D |
| Med-Dictate забранува тренирање | Правен проблем ако се користи за fine-tuning | Само евалуација |
| Медицинска одговорност | Системот не смее да решава | Без дијагноза од LLM; `/export` блокиран додека докторот не ги потврди означените факти; SHA-256 audit |

### Извори

- Документите во проектот ДиктаМед: презентациите AJ HACK (теми и правила), Infrastructure v0.1.1 и Data & Models од 12.12.2026.
- [Каталог на datasets за хакатонот](https://vezilka.ai/hackathon/datasets/)
- [VEZILKA на Hugging Face](https://huggingface.co/vezilka-ai)
- Страниците на моделите и datasets, поврзани во табелите погоре.
