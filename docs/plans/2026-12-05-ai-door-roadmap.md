# AI door roadmap: one door, many models (APPROVED by owner, 5 Dec 2026)

## Sprint IDs (standard of 17 Dec 2026)

Plan code `AID` (see `docs/plans/plan-codes.md`). IDs are permanent; the old names below stay in the body in brackets.

| ID | Goal | Status | Commit |
|---|---|---|---|
| AID-01 | AD1 the door, Gemini only, no behaviour change | planned (no code found 17 Dec) |  |
| AID-02 | AD2 the OpenRouter adapter, built and switched off | planned |  |
| AID-03 | AD3 bake-off tool and the text-job test | planned |  |
| AID-04 | AD4 switch the text jobs that won | planned |  |
| AID-05 | AD5 document reads | planned (only if the owner asks after AID-04) |  |

Old name -> new ID: AD1 -> AID-01; AD2 -> AID-02; AD3 -> AID-03; AD4 -> AID-04; AD5 -> AID-05.

Owner decision, 5 Dec 2026 (option A): build ONE provider-neutral "AI door" that can call Gemini
directly or any model through OpenRouter. Test OpenRouter models first on text jobs that carry NO
personal data. A document-reading job moves only when a model beats Gemini on a paid test with our
own documents. Reason: flexibility, no lock-in to one vendor, falling prices of open models, the best
model for each job.

## Facts this plan rests on (checked 5 Dec 2026)

- Gemini 3.8 Flash costs $0.75 in / $3.75 out per 1M tokens as a discount "through the end of the
  year". Standard price is $1.50 / $7.50, the same as its successor Gemini 4 Hydrogen (GA 12 Nov
  2026). Our Gemini bill roughly doubles from January whatever we do here.
- OpenRouter passes the provider's list price through and adds 5.5% when credit is bought (minimum
  $0.80). It speaks the OpenAI API, and `openai==2.54.0` is already in `requirements.lock`.
- OpenRouter can force "zero data retention" (ZDR) per request (`provider: {zdr: true}`); it then
  routes only to hosts that keep no copy.
- First candidates looked at: Kimi K3 / K3.1 Pro (Moonshot, open weights; K3 $3 / $15, vision MMMU-Pro 81%
  against Gemini 3.8 Flash 86%; about 25 hosts, locations not stated). Amazon Ergo 1.0 (1 Dec 2026,
  about $1 / $3, a coding and agent model; image input not confirmed). Public scores disagree from
  page to page; only our own test counts.

## Where we are tied to Google today

Six places build a Google client: `vision/gemini_read._call_gemini_json` (structured document
reads), `profile_engine._call_gemini_text` (prose), `gemini.generate_text` (contracts, sponsor
terms, apply copy, request triage), `reports/report_engine.py` (counsellor report, with an OpenAI
fallback), and the two batch commands `map_course_careers` and `generate_stpm_headlines`.

Google-only features in use: `response_schema` (our schemas are plain lowercase JSON schema, held to
`type/enum/properties/required/items` by `vision/schemas.gemini_schema_problems`), `media_resolution`
(offer reader), `HttpOptions(timeout)`, token counts from `usage_metadata` (`usage.gemini_tokens`),
and the error sorter `read_errors.model_rejected_document` (reads Google's codes and wording). The
guard `test_ai_registry.py` finds AI calls by four patterns, and `halatuju/ai_registry.py` sits in
five model digests (`results_doc`, `ic`, `supporting_doc`, `sample_stamp`, `offer_reader`), so
editing it needs version bumps.

## Hard rules for the whole arc

1. ⛔ No MyKad, payslip, STR, EPF, income or offer document goes to a non-Google host until the
   owner says yes to that job, by name, after AD5. The door refuses it in code, not by habit.
2. Every OpenRouter call carries ZDR and "deny data collection". A test pins this.
3. Gemini stays the default and the fallback for every job. A switch is a setting, reversible
   without a deploy where the job already reads a setting.
4. Every paid test runs only on the owner's yes, with a dollar cap.
5. Metering never goes dark: every OpenRouter call is recorded like a Gemini call.

## Sprints

### AID-01 [AD1] — The door, Gemini only (no behaviour change)
- **Goal:** one module (`apps/scholarship/ai_door.py` or `halatuju/ai_door.py`, decided in the
  build) that every one of the six places calls. Behind it, a Gemini adapter that does exactly what
  each place does today.
- **Scope:** the six call sites, `usage.py` (unchanged contract), `test_ai_registry.py` (patterns
  follow the door), tests that pin byte-identical requests per seam. The mockable seams the suite
  patches (`_call_gemini_json`, `_call_gemini_text`, each module's `_gemini_generate`) keep their
  names.
- **Done when:** the full suite passes with no test changed except the registry guard; a recorded
  request per seam is identical before and after; no model version moves (or each bump is listed).
- **Complexity:** high (touches every AI read, including eligibility reads). Opus build, adversarial
  review. **Estimate:** 6 h.

### AID-02 [AD2] — The OpenRouter adapter (built, switched off)
- **Goal:** the door can send a call to OpenRouter. Nothing uses it yet.
- **Scope:** adapter (OpenAI SDK, `base_url` OpenRouter), `OPENROUTER_API_KEY` setting, ZDR forced,
  `response_format` JSON schema from our existing schemas, images as data URLs, timeout, token and
  cost read from the response into `usage` (new `usage.OPENROUTER`), error sorting (402 credit out,
  429 limit, content rejection) into the same `read_errors` classes, the outage alert counting
  OpenRouter failures, the personal-data refusal from hard rule 1, the registry showing the provider.
- **Done when:** mocked tests cover each error class, the ZDR flag and the refusal; one live smoke
  call on a harmless prompt (owner yes, under $0.05).
- **Complexity:** medium. Sonnet build, Opus review (it touches outage and metering).
  **Estimate:** 5 h.
- **Owner steps first:** make an OpenRouter account, buy a small credit (for example $10), turn on
  ZDR in its privacy settings, set a monthly spend limit, put the key in the HalaTuju `.env` and
  Bitwarden (`secrets_sync.py push`), and later in Cloud Run.

### AID-03 [AD3] — The bake-off tool and the text-job test
- **Goal:** one eval command runs the same inputs through several models and writes the answers side
  by side with tokens, cost and time. Then a paid run on the three no-personal-data jobs:
  STPM headlines, course-to-career mapping, and apply-page copy in Malay and Tamil.
- **Models (owner chose, 5 Dec 2026):** Gemini 3.8 Flash (baseline), Gemini 4 Hydrogen, Claude Haiku
  5.5, DeepSeek V4.1 Flash, GLM 5.3 Flash. Kimi K3.1 Pro and Ergo dropped as poor value (public
  scores: Kimi index 47 at $3.68 per task, Ergo 38 at $1.67, against Haiku 5.5 37 at $0.41).
  Ling 3.0 Flash VL, Mistral OCR and Qwen 3.8 Flash wait for AD5 (they matched or beat Gemini 3.8
  Flash on a public OCR test at a small part of the cost).
- **Done when:** a results sheet the owner can judge (the owner judges Tamil and Malay quality);
  cost per good answer per model. **Cap:** US$3, owner yes.
- **Complexity:** low. Sonnet build. **Estimate:** 4 h + the owner's reading time.

### AID-04 [AD4] — Switch the text jobs that won
- **Goal:** each winning job runs on its winner, with Gemini as the fallback.
- **Scope:** the job's setting or cascade; the two batch commands lose their fixed model lists.
- **Done when:** registry screen shows the new model; a live run of each job; rollback line written.
  Release train, owner yes. **Complexity:** low. **Estimate:** 2 h.

### AID-05 [AD5] — Document reads (only if the owner asks after AD4)
- **Goal:** the same bake-off on the existing document eval sets (98 results slips, offer letters,
  genuineness set), limited to Google-hosted or ZDR hosts the owner approves.
- **Done when:** a model beats Gemini on our own documents with no rise in wrong reads. Then a
  separate owner decision per document type. Paid, owner yes per run.
- **Complexity:** high (eligibility). Planned only after AD4.

## Order and why

AD1 first: it is the riskiest (every AI read moves) and gives nothing visible, so it must be proved
identical before anything new rides on it. AD2 adds the new road while it is still closed. AD3 is
where the value shows. AD4 is small. AD5 waits for evidence.

Total: 4 sprints planned (AD1-AD4), about 17 hours of build plus owner steps; AD5 later.

## Not in this arc

- The January price rise of Gemini 3.8 Flash is a separate item (log a TD; decide whether to move
  the cascade to Gemini 4 Hydrogen or stay).
- Any change to prompts, schemas or what a job asks.
