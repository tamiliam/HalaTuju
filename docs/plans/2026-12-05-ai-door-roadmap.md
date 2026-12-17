# AI door roadmap: one door, many models (APPROVED by owner, 5 Dec 2026; UPDATED and PARKED 17 Dec 2026)

**Status, 17 Dec 2026 (owner rulings, said by the owner in the station session):** parked until after
v3.2.0. The order changes: the US$3 text bake-off (AID-03) runs FIRST as an eval-only tool, with no
door behind it. The door (AID-01, AID-02) is built only if a model beats Gemini in that bake-off. This
replaces the 5 Dec order "door first". The bake-off still needs the owner's yes to spend, at run time.

## Sprint IDs (standard of 17 Dec 2026)

Plan code `AID` (see `docs/plans/plan-codes.md`). IDs are permanent; the old names below stay in the body in brackets.

| ID | Goal | Status | Commit |
|---|---|---|---|
| AID-03 | AD3 bake-off tool and the text-job test (eval-only, runs FIRST) | planned, parked till after v3.2.0; owner yes to spend US$3 at run time |  |
| AID-01 | AD1 the door, Gemini only, no behaviour change | planned, parked; built only if a model wins the bake-off; no code found 17 Dec |  |
| AID-02 | AD2 the OpenRouter adapter, built and switched off | planned, parked; only if a model wins |  |
| AID-04 | AD4 switch the text jobs that won | planned, parked; only if a model wins |  |
| AID-05 | AD5 document reads | planned (only if the owner asks after AID-04; needs a NEW owner ruling that replaces the 28 Oct 2026 ruling, see below) |  |

Old name -> new ID: AD1 -> AID-01; AD2 -> AID-02; AD3 -> AID-03; AD4 -> AID-04; AD5 -> AID-05.

## Update, 17 Dec 2026 (owner rulings AID-1 and AID-2; review of the same day)

- **AID-1 (order).** Run the AID-03 bake-off first, as an eval-only caller with the US$3 cap. Build the
  door only if some model beats Gemini. If nothing wins, AID-01 and AID-02 are not needed (about 11 h
  of high-risk Opus work saved). The eval tools already build or patch their own clients
  (`eval/offer_fresh_read.py:589`, `eval/slip_s5_gate.py:373`), so the bake-off needs no door.
- **AID-2 (January price).** The Gemini bill about doubles on 1 Jan. Gemini 4 Hydrogen has the SAME
  standard price ($1.50 / $7.50), so there is nothing cheaper to switch to. The real risk is the
  AI Studio monthly spend cap: on 24 Nov it returned 429 on every model and stopped all reads, and
  Guna 2.0 leans on that cap as its only guard. Logged as a TD (see `technical-debt.md`, the TD
  raised on 17 Dec for the January price rise). The owner checks or raises the cap for January, from
  a December-spend estimate times about 2, before 1 Jan. No door is needed for this.
- **Facts corrected by the 17 Dec review.**
  1. 2.5 is NOT gone. The genuineness checks (ic, results_doc QR/crest, supporting_doc, sample_stamp)
     still call `FLASH_25_CASCADE` (gemini-2.5-flash, then 2.5-flash-lite) whenever
     `GENUINENESS_MODEL` is unset (`genuineness/ai_model.py:111-115`, `:159-164`;
     `profile_engine.py:52-56`). It is unset on live (OCR-16 is dormant). AID-01 must carry
     `FLASH_25_CASCADE` and the `ai_model.ask` path byte for byte. `_FLASH_25` is pinned in the ic
     and supporting_doc digests (`model_table.py:16`).
  2. Six production files build a Google client, not five: `gemini.py:112/114`,
     `profile_engine.py:151`, `vision/gemini_read.py:125` (it builds its own `genai.Client`, it does
     not borrow one), `report_engine.py:373`, `generate_stpm_headlines.py:92`,
     `map_course_careers.py:91`.
  3. Tests and eval tools patch `google.genai.Client` globally (`tests/ai_outage_support.py:48`,
     `eval/offer_s4_dry_run.py:124`, `eval/offer_fresh_gemini.py:253`). The door must keep the lazy
     `from google import genai; genai.Client(...)` lookup, or those patches stop working silently.
- **Clashes.** GOP-04 (`gopal.look`) and GUN-06 (`guna_check`) both call the existing seam
  `vision._call_gemini_json(..., models=(one,))`; AID-01 keeps that name and signature, so neither
  needs rework. The real collision is `halatuju/ai_registry.py`, which sits in 5 model digests:
  GUN-06 adds `guna_check`, GUN-08 removes `answer_relevance`, TD-1162 changes the ic digest, and
  AID-01 rewrites the patterns. **AID-01 never runs or merges beside GUN-06, GUN-08 or TD-1162**;
  the second to merge rebases and takes the next versions.
- **AID-02 additions.** (a) No detector watches text jobs today, so "the outage alert counting
  OpenRouter failures" is new work. `services/outage.py` and `read_retry` look only at document
  reads, so an OpenRouter 402 or 429 cannot reach the health light; drop the planned
  "OpenRouter credit-out does not raise the Gemini wording" test (it guards a path that cannot
  happen). (b) With Gemini as the fallback, an empty OpenRouter balance would fail over SILENTLY and
  the cost would move unseen: record and count every fallback, with a test. (c) With `zdr: true`,
  OpenRouter can refuse a model it cannot route to a ZDR host: check its answer (status and wording)
  against the current OpenRouter docs when AID-02 is built, and sort it as OUR error, never as
  `model_rejected_document` (`read_errors.py:55-67`).
- **AID-05.** The owner ruled on 28 Oct 2026 "No, not now": no second company reads student
  documents (TD-399, parked; `decisions.md`, 28 Oct 2026). AID-05 needs a fresh owner ruling that
  replaces that one, not just "the owner asks".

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

Six places build a Google client (the `genai.Client(...)` lines are listed in the 17 Dec update
above): `vision/gemini_read._call_gemini_json` (structured document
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

Order from 17 Dec 2026: AID-03 first (eval-only, nothing goes live, owner yes to spend). If no model
beats Gemini, stop: AID-01, AID-02 and AID-04 are not built. If one wins: AID-01 next (the riskiest,
every AI read moves, so it must be proved identical before anything rides on it), then AID-02, then
AID-04. AID-05 waits for evidence and a new ruling. Nothing starts before v3.2.0.

(The 5 Dec order was AD1, AD2, AD3, AD4: door first. Replaced by owner ruling AID-1.)

Total: 4 sprints planned (AD1-AD4), about 17 hours of build plus owner steps if a model wins; the
bake-off alone is about 4 h; AD5 later.

## Not in this arc

- The January price rise of Gemini 3.8 Flash is a separate item, logged as a TD on 17 Dec 2026. It is
  a spend-cap check for the owner, not a model move (Hydrogen costs the same).
- Any change to prompts, schemas or what a job asks.
