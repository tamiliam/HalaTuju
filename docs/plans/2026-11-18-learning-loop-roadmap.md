# HalaTuju learning loop — roadmap for steps 1 to 3

## Sprint IDs (standard of 17 Dec 2026)

Plan code `LRN` (see `docs/plans/plan-codes.md`). IDs are permanent; the old names below stay in the body in brackets.

| ID | Goal | Status | Commit |
|---|---|---|---|
| LRN-00 | Owner steps (LL6 bucket and key, proof run; the LL2b phone check) | PARKED until 40+ decided cases exist on one engine version (owner, 17 Dec 2026); only the LL2b phone check is open |  |
| LRN-01 | LL1 scoreboard | done | live 21 Nov 2026 |
| LRN-02 | LL2 one clear question on green to fail | done | live 21 Nov 2026 |
| LRN-03 | LL2b human check inside QC | done | live 21 Nov 2026 |
| LRN-04 | LL3 version guard and register | done | live 21 Nov 2026 |
| LRN-05 | LL4 record what fed each decision | done | live 21 Nov 2026 |
| LRN-06 | LL5 replay | done | a2036dd51 |
| LRN-07 | LL6 exam-file bucket | done (built and live; real-bucket run waits on LRN-00) | ee2d58f7b |
| LRN-08 | LL7 close the gap, a standing cycle | standing; rounds 1 to 3 done (27 Nov, hand counts, no rule change); round 4 waits for 40+ decided cases on ONE engine version (counted by version, not by date) |  |

Old name -> new ID: LL1 -> LRN-01; LL2 -> LRN-02; LL2b -> LRN-03; LL3 -> LRN-04; LL4 -> LRN-05; LL5 -> LRN-06; LL6 -> LRN-07; LL7 -> LRN-08; Owner steps -> LRN-00.

Status (17 Dec 2026, owner rulings): LRN-01 to LRN-07 are DONE and live (the build is finished). LRN-08 is a standing cycle; round 4 is gated by a count of cases on one engine version, not by date. LRN-00 (the replay lens on real data) is PARKED until 40+ such cases exist; it is built and costs nothing parked. Of the five old phone checks only LL2b (the QC "Facts in doubt" block) stays open; LL1 and the withdraw card have been in daily use, LL2 was replaced by F3 (22-23 Nov), and LL4 is a data check (the column exists and writes). TD-704 (the old `read_wrong` mapping) is a small change.

Earlier status (26 Nov 2026): APPROVED by the owner on 2026-11-18. LL1, LL2, LL2b, LL3 and LL4 are LIVE (21 Nov). LL5 is DONE and LIVE (25 Nov, 16:00 batch). Two sprints were added on 25 Nov: LL6 (exam-file bucket) and LL7 (close the gap). LL6 is LIVE (26 Nov 2026, main ee2d58f7b) and closed as a build; it has NOT yet run against a real bucket (the bucket does not exist yet; the owner steps 2b, 4b and 4c are open). LL7 rounds 1 and 2 are done, with no rule change; its routine is approved (26 Nov). The owner sets the start date of each sprint.

Updated 2026-11-18 (same day, two owner ideas, owner chose option A):
1. Humans make mistakes too. The tap means "is this fact true for the student?" (owner ruling A). The words on the box change (LL2). A second person checks a small list (new sprint LL2b).
2. The scoreboard is a trend line on the Organisation Overview and the Programme Overview (LL1), not a hidden card for the super admin.

Updated 2026-11-18 (third owner note): the QC is also the principal funder and the organisation admin. He backs his decision with money.
3. The second person in LL2b is the QC. His second look rides on the QC step that he already does. No new page. Almost no new taps.
4. Two layers stay apart. The **facts** come from the documents. The **decision** belongs to the funder. The scoreboard also shows how often the QC agrees with the reviewer's decision (LL1).

## Context

The owner asked for an audit of the HalaTuju prediction chain (2026-11-18).
The chain decides four facts for each student: identity, academic, pathway, income.
The design intent was a model that learns from each human decision.

The audit found that the system **stores** the lesson but does not **use** it.

| Finding (live counts, 2026-11-18) | Number |
|---|---|
| Decided applications (engine answer + human answer both stored) | 173 |
| Fact decisions | 692 |
| Engine said green, human said fail ("wrong green") | 21 of 541 (3.9%) |
| Engine was not sure, human said pass ("too careful") | 133 of 151 (88%) |
| Scoreboard card | Built, but hidden since 2026-06-13 |
| Structured reason when a human fails a green fact | None (free text only) |
| Inputs of a decided case | Not frozen. Documents change after the decision. |
| Version bump when logic changes | Habit only. No check. One admitted miss. |
| Stored ID-card results with no version | 1,053 |
| Reviewers who made the 21 "wrong green" taps | 6 of 23 (one reviewer made 10) |
| Cases with a failed fact, but the student was accepted | 5 |
| Cases with all four facts passed, but the student was declined | 39 (can be normal: merit, interview) |
| QC decisions so far | 70, all by 1 person (the funder) |
| QC agreed with the reviewer's decision | 63 of 70 (24 recommended, 39 declined) |
| QC did not agree | 7 of 70 (6 sent back, 1 rejected) |

**The human answer is not always the true answer.** The box title is "Rate AI Prediction" and the buttons say "Pass" / "Fail".
The code reads the tap as "this fact is true for the student". A reviewer can read it as "the AI did well".
The stored data cannot tell the two readings apart. So the 3.9% is not a safe number until a second person checks a sample.

So today we cannot say: "version X is better than version Y".
We also cannot trace an error to the version that made it, in every case.

**Outcome wanted:** each model version gets a score against real human answers.
A logic change cannot ship without a version change. Reviewers do almost no extra work.

The owner approved a plan for steps 1 to 3 of the audit list:
1. Turn the scoreboard on.
2. One-tap reason when a human disagrees.
3. Freeze the inputs. Replay each new version. Force the version change.

## Roadmap in one view

Six small sprints were planned (LL1 to LL5 plus LL2b); LL6 and LL7 were added on 25 Nov. Code name **LL** (learning loop).

| Sprint | Deliverable | Audit step | Size | Reviewer sees a change? | DB migration |
|---|---|---|---|---|---|
| LL1 | Scoreboard on: trend line on the two Overview pages | 1 | Medium | Yes (a new section to read) | None |
| LL2 | One clear question + one-tap reason on "green → fail" | 2 | Low | Yes (new words, one rare tap) | None |
| LL2b | Human check: the QC checks the facts in doubt, inside the QC step | 2 | Medium | QC only (one small block) | Decide at sprint start |
| LL3 | Version guard + one version register | 3 (force) | Medium | No | None |
| LL4 | Record what fed each decision | 3 (freeze) | Medium | No | One additive |
| LL5 | Replay: score each version against human answers | 3 (replay) | Medium | No | None |
| LL6 | Exam-file home in a Cloud Storage bucket (added 25 Nov) | 3 (replay) | Medium | No | None |
| LL7 | Close the gap: the biggest error groups, one at a time (added 25 Nov, standing cycle) | 3 (replay) | Per round | Only if a rule sprint follows | None |

**Why six (before LL6 and LL7):** each sprint is one deliverable that the owner can check alone.
Each sprint touches fewer than 20 files. LL1, LL2 and LL3 do not depend on each other.
LL2b needs LL2 (the question must be clear before a second person judges the answers).
LL4 needs LL3. LL5 needs LL4 and the A5 replay harness.

```
LL1 ──────────────────────┐
LL2 ──► LL2b ─────────────┤
LL3 ──► LL4 ──► LL5 ◄── A5 replay harness (sprints R1, R2 — already designed)
```

### Status and plan forward (2026-11-19)

**Built.** LL1, LL2, LL2b, LL3 and LL4 are built and reviewed. They were saved to `main` on 2026-11-19
(landing order: the Requests work, then the OCR-first work, then this stack). Nothing is published.
Before a publish the owner applies migration `0218_application_verdict_context` by hand and does the phone checks.
**Left (as of 19 Nov).** LL5 only; it starts when LL4 is live. Update 25 Nov: LL1-LL4 live since 21 Nov; LL5 live 25 Nov; LL6 live 26 Nov. Update 17 Dec: all built; what is left is the standing LRN-08 cycle, the parked LRN-00 owner steps and the one LL2b phone check.

**Who owns what (owner ruling 2026-11-19).**
- The **HalaTuju lead session** owns the A5 replay: branch `a5` (R1 + R2, built 13-14 Nov) and the R3 run.
- The **learning-loop session** owns this stack and LL5. It does not touch `a5`.

**Order of work.**
1. DONE 2026-11-19: the stack was brought up to date with `main` and saved to `main` (not published).
2. Owner applies the migration 0218 SQL by hand, does the phone checks, then says "publish". (Done in November. 17 Dec: only the LL2b phone check is still open; see Owner steps below.)
   The publish goes in a release slot **outside** the A5 replay window (rule: no deploy during the replay).
   The learning-loop session sends the commit list to the HalaTuju lead before the publish.
3. The HalaTuju lead (its plan, 2026-11-19): bring `a5` up to date with `main` and land R1 + R2 on `main` **before** the run;
   then a new step **R2b** (add the engine changes made after 14 Nov to the ruling catalogue; check the 25 adapters
   that were tested on made-up data only; confirm the readers accept the new 0218 column); then R3 with the owner.
   **The R3 date is not set.** The owner picks it after `a5` is on `main`. Until the HalaTuju lead sends the date, there is no no-deploy window.
   Steps 1-2 and step 3 do not depend on each other; only the publish and the replay run must not overlap.
   Whoever lands on `main` second brings their branch up to date. The overlap should be docs only (`CHANGELOG.md`, `docs/technical-debt.md`).
4. LL5 starts when the replay code (R1 + R2) is on `main` (the HalaTuju lead sends word) and LL4 is live.
   It adds one lens; it builds no second harness.

**For the replay.** This stack changes no scoring logic and no engine answer, so it should add no old-vs-new difference.
After migration 0218 the application table has one new column (`ai_verdict_context`).

**Aligned with the OCR session (2026-11-19, on the owner's word).** The OCR session leads `docs/plans/archive/ocr-first-roadmap.md`. Its open branch is `ocr-visible`: a PDF with an invisible text layer is read from the visible page (Cloud Vision), not from its hidden text.
- **Objectives fit.** The OCR work makes the reader better. This stack measures it: LL3 and LL4 record which model version each verdict saw; the LL2 reason `read_wrong` and the LL2b QC disagreement are the **one** human feed for "the reader was wrong". The OCR session builds no feedback store of its own. LL5 will report the feed per model version.
- **Superseded (17 Dec 2026).** The `read_wrong` feed is gone since F3 (30f3037b2, 22 Nov): the reason codes are now `proof_missing`, `document_false`, `documents_differ`, `interview_differs`, `other`, and the four old LL2 codes are stored as `other` (`OLD_CODES_READ_AS_OTHER`, TD-704). What is left of the reader feed is the LL2b QC disagreement, with `documents_differ` as a weak proxy (it says the papers disagree, not that the reader erred). Do not read any OCR claim from `read_wrong`; LRN-08 uses bands, facts and doubt codes, not reasons. Old rows coded under LL2 are all `other`.
- **Overlap, measured with git.** Only `CHANGELOG.md` is changed by both. No shared code file. No migration clash (`ocr-visible` has none; the LL migration stays here, renumbered 0218 after the requests work landed on main).
- **The one real link is the LL3 guard.** `ocr-visible` moves genuineness `MODEL_VERSION` 1.29.0 to 1.31.0 and `OFFER_READER_VERSION` 2.6.0 to 2.7.0, and edits helper files that other models' digests may follow (`pdf_pages.py`, `spm_cert_parse.py`, `vision/ocr.py`, `vision/field_extraction.py`). Whoever lands on `main` second runs `test_model_versions.py` and `test_model_digest.py`, and for each model the guard names, bumps the version and its `model_versions/<model>.json` entry. Never re-seed a digest without a version bump.
- **Answers do change on their side, for a narrow set** (new reads of invisible-layer PDFs; no automatic backfill). LL4 needs no change: the version bump is the marker. The OCR session tells the HalaTuju lead for the replay catalogue.
- **Order.** `ocr-visible` aims for `main` around 20 Nov. Whoever lands second brings their branch up to date. This session tells the OCR session when LL3 is on `main`.

---

## Sprint LL1 — Scoreboard on — DONE (2026-11-18; LIVE 21 Nov)

Built: an "AI prediction" section on the Programme Overview and the Organisation Overview (`/admin/organisation/programmes`): green and too-careful counts per fact, by engine version, by month (trend), the doubt table, how often the QC agreed with the reviewer, and by reviewer (leads only). Counts always shown; under 30 cases reads "few cases". A reviewer sees assigned applicants only. The old hidden card is deleted. No migration. Detail: `CHANGELOG.md` (LL1 entry), the Guide and FAQ ("What does the AI prediction block mean?"), `halatuju_api/apps/scholarship/prediction_metrics.py` and `audit.py`.

Open known gaps:
- Two differences from the approved picture: the trend chart has no 80% axis start and no grey points (the shared `LineChart` has neither); a "few cases" month shows a pill under the chart.
- The Programmes landing shares one payload and keeps the all-programmes note, so the assigned-only note shows on the Organisation Overview surface only.
- `programme_overview.py` is at its growth cap (839 lines); it needs a split before its next change. Tracked as TD-675.
- No dedicated query-budget test for the `ai_prediction` section. Tracked as TD-674.
- Guide and FAQ are English only (they have no ms/ta copy).

---

## Sprint LL2 — One clear question + one-tap reason on "green → fail" — DONE (2026-11-19; LIVE 21 Nov)

Built: the rating box reads "Check the four facts" with a one-line help (the tap is about the student, owner ruling A). Failing a fact the engine showed green asks "Why is this fact not true?" with five reasons (`engine_wrong`, `read_wrong`, `new_information`, `programme_rule`, `other`), stored in `officer_verdict.fail_reasons`; a soft warning shows when a fact failed and the decision is accept. The reason counts show on the AI prediction card. No migration. The server never refuses a missing reason; the web holds Save. Detail: `CHANGELOG.md` (LL2 server and web entries), `apps/scholarship/fail_reasons.py`, the Guide and FAQ. The approved strings are in the message files.

Open known gaps:
- A recorded decline from before LL2 with a failed green fact cannot be re-saved until a reason is picked (web only). Tracked as TD-683.
- The warning says "One fact failed" for two or more failed facts. Tracked as TD-682.
- Guide and FAQ are English only.

---

## Sprint LL2b — Human check (a second look) — DONE (2026-11-19; LIVE 21 Nov)

Built: the QC (also the funder) checks the facts in doubt inside the QC step. A "Facts in doubt" block shows on the QC panel only when a fact is in doubt (AI green and reviewer fail, or a failed fact with an accept); doing nothing agrees with the reviewer, one tap disagrees (`officer_verdict.qc_fact_checks`, and the `qc_decision` activity meta). The AI prediction card shows the "checked by the QC" counts, and leads see them by reviewer. The second look never changes a decision. No migration. Detail: `CHANGELOG.md` (LL2b entries), `apps/scholarship/second_look.py`, the QC Guide section "Facts in doubt", `docs/decisions.md` (2026-11-19).

Open known gaps:
- A QC tab loaded before the reviewer re-recorded the same facts in doubt can still save "agreed" (fix: send `verdict_decided_at`). Tracked as TD-671.
- A verdict record that is not a dict is skipped with no log line. Tracked as TD-672.
- Not confirmed: what `reopen_decision` does to `verdict_decided_at` for the second look. Tracked as TD-673.
- The QC panel does not show the stored answers after the decision; on Reopen or Reject silence records nothing; a reviewer re-record drops the answers, so sent-back cases are undercounted on screen (LL5 counts them from the activity meta). Tracked as TD-681.
- The first batch of old cases (21 + 5 + 7) was left out by the owner on 2026-11-19. Build it only if the owner asks; it then needs a picture first. No sample of cases that never reach the QC.
- The block shows "Recommend" where the Guide says "Approve" (the cockpit's own key). Change that key separately if "Approve" is wanted.
- No two-fact QC surface in the mobile sandbox: a new surface needs mobile-check baselines.
- A super's numbers are platform-wide (as LL1). Nobody checks the QC on the facts (accepted; the page says "checked by the QC").

---

## Sprint LL3 — Version guard + one version register — DONE (2026-11-19; LIVE 21 Nov)

Built: `apps/scholarship/model_registry.py` lists 14 models (version constant, source files, cross-file pins); `apps/scholarship/model_versions/<model>.json` is one append-only log per model; `tests/test_model_versions.py` and `tests/test_model_digest.py` fail when a registered file or pin changes without a new version and log line, or when a `*VERSION` constant is neither registered nor excused. The digest is a hash of cleaned source text (not `ast.dump`, which differs between Python 3.11 and 3.13). `genuineness/ic.py` and `supporting_doc.py` now carry `MODEL_VERSION = '1.0.0'` and each new result stores it; no back-fill. Brought up to main's verdict-engine bump before the first merge; two digests were re-seeded with dated notes (main moved the IPTS reason texts into constants, same text). Detail: `CHANGELOG.md` (LL3 entry), `docs/decisions.md`, `docs/technical-debt.md` (TD-243, still open until live).

Open known gaps:
- About 30 helper modules the verdict engine's files import are not in its digest (listed with reasons in the guard). Held by TD-243. The PDF text-layer modules added by main (OCR S-visible) are unpinned too: TD-685.
- The IPTS names the verdict engine reads through `offer_private` are a known gap, not pinned. Tracked as TD-677.
- Outside the guard's walk (`_KNOWN_GAPS_OUTSIDE_THE_WALK`): the settings `OFFER_RETRY_MODEL`, `SGD_TO_MYR_RATE`, `SAMPLE_CHECK_ENABLED`; `genuineness/__init__.assess` and `vision/authenticity.py`; the logs are append-only by convention plus two checks; the `*VERSION` census sees only `apps/scholarship`; the glob `income_engine/*.py` also reads untracked local files; a pinned name changed inside a called function, by `global`, an alias or `setattr`. Tracked as one row, TD-684.
- The guard has run on Python 3.13 only. Its first run on 3.11 is Cloud Build after the push; it fails closed.
- `model_registry.py` is at 599 of 600 lines: split before the next model. Tracked as TD-676 (with `applications.ts`, now exactly 600).

---

## Sprint LL4 — Record what fed each decision — DONE (2026-11-19; LIVE 21 Nov)

Built: `apps/scholarship/verdict_context.py` builds a PII-free record `{schema, documents, models, fingerprint, key_check}`, stored in `ScholarshipApplication.ai_verdict_context` in the same save as `ai_verdict_snapshot`. The fingerprint is an HMAC over the live documents, the declared fields, the profile fields, the intake rules and the stage facts the engine reads (key derived from `SECRET_KEY`, no new env var). A record that cannot be built never blocks a decision (`{schema, error}`). No serializer lists the column. Old rows keep `{}` (no back-fill). Migration `0218_application_verdict_context` (additive, hand-written SQL in its docstring): THE OWNER APPLIES IT BEFORE THE PUBLISH, otherwise every application load fails. Detail: `CHANGELOG.md` (LL4 entry), the model's `help_text` and the migration docstring (there is no separate schema document).

Open known gaps:
- The fingerprint covers this application's documents only; some helpers read the student's OTHER applications. Tracked as TD-679.
- The clock is not in the fingerprint (salary-slip age and date checks). LL5 sets today to `verdict_decided_at`. Tracked as TD-679.
- The live programme catalogue (when no `requirements_snapshot`) and the course catalogue (the IPTS rule) are not in the fingerprint. Tracked as TD-678.
- Settings that switch model behaviour (LL3's gaps) and `SGD_TO_MYR_RATE` are not in the fingerprint. Tracked as TD-678 and TD-679.
- The stage facts move at QC accept or reject (in review to decided). LL5 must hash under the stage as at the decision (`evidence_fingerprint` takes the stage), or report those cases apart.
- A `SECRET_KEY` rotation makes older fingerprints impossible to compare (`key_check` tells it apart). LL5 must run where the production key is.
- The `_CODE` mask lets a single word of up to 40 characters through; the real protection is the fixed choice lists. Backstop only.

---

## Sprint LL5 — Replay: score each version against human answers — DONE and LIVE (25 Nov 2026, 16:00 batch; main `a2036dd51`, ll5 `e3343b325`)

Built: one PII-free report that scores each engine version against human answers, as a lens on the A5 replay harness (`halatuju_api/apps/scholarship/eval/replay/`). It has an exam lens (today's engine over frozen decided cases, against the QC-checked answer), a coach grade (each version against the gradeable version before it), a monthly score line per version, a points score, a noise margin and a count of malformed records. The lens is OFF unless asked (`--human-lens`). Reading guide: `docs/replay-human-lens.md`. Retrospective: `docs/retrospectives/retrospective-2026-11-24-ll5-replay-human-lens.md`. Decisions: `docs/decisions.md` (LL5 entries).

The lens has NOT run on real data yet. It runs only after LL6, the owner's derived key, the owner's yes and a time agreed with the release lead (never on an R3 run day or in a release slot).

Scope growth: planned as one lens, about 10 files. It took three phases (A, B, C); phase C took 8 parts plus a fix round. The exam-file home moved out into LL6.

### Open items carried forward (from LL5; later sprints need these)

- **Exam-file home** is now LL6 (owner decision 2 = B, a Cloud Storage bucket). Owner steps: `2026-11-13-a5-replay-owner-steps.md`.
- **Derived key.** The replay holds a one-way DERIVED key (`REPLAY_FINGERPRINT_KEY`, 64 hex characters), never `SECRET_KEY`; the job refuses to start with a non-empty `SECRET_KEY`. The owner makes the derived key by hand, once (owner decision 3). No helper tool is built.
- **Noise and floors (owner rulings R1, R3).** Guard level 1 in 20; score margin 2 standard errors; a floor of 5 facts in a monthly cell (a small-number guard, not a privacy rule); a version needs 40 facts to be graded (final).
- **Interview Fails stay in** the grade and both guards (owner ruling R2). The extra line is "score without interview Fails".
- **Exam file** holds plain application ids and one decision time per id (allowed by the release lead, 24 Nov), plus the exam's own fields. Freezing happens only on request (`--human-lens-freeze`); a lost exam file is never replaced without a person asking.
- **Records and stage.** A record with fewer than 4 fields counts as malformed (`too_short`). The stage is not stored at the decision, so recovery is by an in-review twin only; past-award and decided-group twins are counted by reason, not scored.
- **Result files** `human_lens.json` and `coach_grade.json` skip the scrubber; allow-lists guard them in the child (before writing) and in the parent (when reading).
- **One answer of truth** for the exam score: the QC-checked answer (a Fail the QC overturned counts as a Pass; count in `qc_turned_to_pass`). The plan said two scores. The coach grade keeps the reviewer's stored answer. The owner's "second answer" tap idea (decision 1) is PARKED (25 Nov: "We park it for now. Let AI anticipate Evaluator assessments.").
- **No QC activity count** in the report (the plan's `qc_decision` meta count was not built). LL2b's screen numbers still undercount sent-back cases (TD-681).
- **`read_wrong` is an old code.** No longer offered; a request that still sends it is saved as Other (removal: TD-704, now a small change, about 3 files, no money, auth or PII).
- **Nothing runs the lens on a timetable.** It runs only when the owner starts the job.
- **Acceptance "the owner runs the job once"** is NOT done; it needs the owner's yes and now sits after LL6 (the proof run).
- Model files: any change needs a version bump (LL3 guard).

---

## Sprint LL6 — Exam-file home in a Cloud Storage bucket (added 25 Nov 2026; owner decision 2 = B) — LIVE 26 Nov 2026 (main ee2d58f7b); NOT yet run against a real bucket

**State.** Built and reviewed on 25 Nov 2026. NOT yet run against a real bucket. The bucket does not exist yet. Landing it is the release lead's step.

**Goal.** The frozen exam file lives in one private Cloud Storage bucket, not on a home machine, so the lens can run on real data from the replay job and a lost file is never silently replaced. Why: the lens scores the AI on a frozen exam file, and a local folder dies with the Cloud Run job's container, so a frozen exam could not survive between runs (owner decision, 24-25 Nov 2026).

**What was built (a "store child").**
- The replay parent and the replay child keep their network guard and their settings unchanged. A separate small child, `python -m replay.exam_store fetch|put` (`eval/replay/exam_store.py`), is the ONLY part that talks to Cloud Storage (the replay itself still talks to the database). It holds no database url, no key and no salt, and answers with one fixed code. `exam_home.py` is the parent glue.
- New flag: `--human-lens-exam-bucket NAME`. A command-line argument, never an environment variable; its value is never printed. Argument errors never echo a typed value.
- Two new refusal codes with words: `frozen_elsewhere` and `not_kept`.
- Safety rules: nothing is uploaded without `--human-lens-freeze`; only a NEW exam is uploaded; a kept exam is never replaced (create-only upload plus a default hold on the bucket); a failed fetch stops the run (exit 3) and is never read as "no exam yet"; an upload that failed or could not be verified is `not_kept` (exit 4); a lost race is `frozen_elsewhere` (that score is withheld, exit 0); the temp folder is always removed.
- Reading guide: `docs/replay-human-lens.md` ("The bucket (LL6)", "Exit codes"). Accepted limits: the same note, "Accepted limits of the bucket (LL6)".

**Phases.**
- P1: the store child and its tests. BUILT. Adversarial review: 2 rounds. Round 1 FAIL (a missing bucket was read as "no exam yet"); fixed; round 2 PASS.
- P2: `exam_home.py`, the flag in the parent, the two refusal codes and their words. BUILT. Adversarial review: 2 rounds. Round 1 FAIL (a typo in the new flag let the argument parser echo the bucket name); fixed; round 2 PASS.
- P3: docs. The owner steps (2b the by-hand key, 4b the bucket and its access, 4c the proof-first run), the lens reading guide, this roadmap, the Next Sprint block, the changelog and the decisions log.

**Needs the owner, in order** (all in `docs/plans/2026-11-13-a5-replay-owner-steps.md`):
1. Step 2b: make the derived key once, by hand. No helper tool exists and none will be built (owner decision).
2. Step 4b: make the bucket and give the replay service account its two bucket-level roles.
3. Step 4c: the proof-first run on the EMPTY bucket, with a dummy object. First, the job's image is built again with LL6 in it (step 4c, first box). It needs the owner's direct yes and a time agreed with the release lead; never on a release slot and never on an R3 run day.
4. The proof-first run (4c) is itself a full lens run on production data, with no freeze. It needs the owner's yes, never on a release slot (11:00, 16:00, 21:00 MYT) or an R3 run day. After step 4c has passed (the job run and the by-hand checks), the first FREEZE run follows on a fresh yes from the owner.

**Not in this sprint.** The proof-first run and the first freeze run.

**Done when.** P1 to P3 are reviewed, and landed by the release lead; the owner steps doc is ready for the owner. The proof-first run and the first freeze run come after this sprint (items 3 and 4 above).

---

## Sprint LRN-08 [LL7] — Close the gap (added 25 Nov 2026; a standing cycle)

**Goal.** Shrink the biggest error groups, one at a time, with evidence.

**Steps (each round).**
1. After each score run, the session lists the 3 largest error groups.
2. The owner picks one.
3. Find the cause first: read-only, counts only.
4. Only if a rule change pays, a small rule sprint with a hostile review. Anything touching eligibility, money or identity is its own sprint: adversarial review, then the owner's phone check.

**Round 1 (25 Nov).** Group "AI said Certain, reviewer failed" (9 facts, all in one programme). Six scattered causes, no single cause. The candidate rule "an open item on a fact caps it at Probable" was tested on all decided cases and does NOT pay: 71 correct Certains lowered to catch 8 wrong ones, minus 15 points under the owner's points rules. No rule change from round 1.

**Round 2 (25 Nov 2026).** Group 2 = the 9 facts where the AI said "Rule not met" and the reviewer passed. Result: NO rule change. The causes found overlap:
- (a) Until 19 Nov 2026 the Pass and Fail buttons sat under the title "Rate AI Prediction" with no stated meaning. The meaning "Pass = this fact is true for the student" first appears on 19 Nov. In all 7 declined cases among the 9, the decline reason names the same fact that the reviewer passed. (The wording is proven. That it caused the passes is likely.)
- (b) 8 of the 9 come from 4 reviewers who had never pressed Fail. (Proven.)
- (c) Reviewers never SAW "Rule not met" when they decided: that band reached the web on 18 Nov and the server on 22 Nov, and the score applies today's band to old snapshots. (Proven.)
- (d) Staff waived the offer request before deciding (2 of the 9). (Proven.)
- (e) Policy became firm after the decision (1 of the 9). (Proven.)
- Per rule: the income rule was right in 4 of 5; the "offer not official" rule was right in 3 of 4. A candidate change (household size confirm to Unsure) was worth only +6 points: rejected.
- Lesson: reviewer answers from before 19 Nov 2026 are a weak teacher.

**Owner decision (25 Nov 2026): WAIT for clean cases.** Round 3 runs only when 50 decided cases from 19 Nov 2026 onward exist (32 on 25 Nov). No scorecard split is built. Until then every report marks the old score as "weak". Round 3 does not start early.

**Round 3 (27 Nov 2026). Hand counts, no rule change.** The replay job does not exist yet (none of the replay owner steps is done), so the owner chose hand counts. The hand method matched the live AI prediction card exactly on all 223 decided cases. On the 50 clean cases (decided from 19 Nov 2026): 200 facts, 248 of 400 points, 62%; the group sizes add up. Groups by points lost: "Probable, reviewer passed" 31 facts, 31 lost (Academic 17, Income 14; top doubt codes `str_not_current` 10, `income_declared_probable` 5, `academic_grade_uncertain` 5); "Certain, reviewer failed" 7 facts, 84 lost (too small); "Unsure, reviewer passed" 8 facts, 16 lost (too small). Round 2's group ("Rule not met, reviewer passed") has no clean facts: it came only from the old answers. Owner decision (27 Nov 2026): stop round 3 here, with no cause hunt, because much other work runs at the same time. Result: no rule change.

**Gate for round 4 (owner and review, 17 Dec 2026).** Round 4 runs once, together with INC-15's LL7 part, when there are 40+ decided cases whose stored context carries ONE verdict-engine version: the one live after INC-09/10 and the CK2 band change. Count by version (the LRN-04 register, `verdict_context.py`), not by date. "Clean" used to mean only "decided after the 19 Nov wording fix"; since then the Income band moved (request #90, engine 2026-12-13.1, live 14 Dec; Check 1 is now "minimum, one earner clears"), and INC-09/10 and CK2 will move it again, so 40 cases mixed across versions are not one test. Never score old snapshots with today's band (round 2, cause c, is the same trap). A reviewer reason must not become an income route.

**Next step.** Round 4 when the gate above is met. Hand counts until the replay job exists (LRN-00 is parked).

**Routine (approved by the owner on 26 Nov 2026).** Two parts:
- The workflow `Settings/_workflows/halatuju-close-the-gap.md` (in the workspace repo, not in this repo). It fixes the method of a round: count the clean cases, the score run, the 3 largest error groups, the owner's pick, one reader for the cause, a second reader for the sums, the "does it pay" test, the close.
- A gap table inside the lens result (`eval/replay/lens_gap.py`; reading guide `docs/replay-human-lens.md`). The real scoring code counts the error groups by band, by fact, by doubt code and by programme, and names the 3 largest. No new script. Until a lens run has given a gap table, a round uses hand counts and says so.

**Done when.** It is a standing cycle. Each round ends with a short list to the owner and either "no rule change" or a rule sprint. The routine was proposed after two rounds and approved on 26 Nov 2026.

---

## Models for the build (house standard: `Settings/_workflows/credit-discipline.md`)

Every agent call names its model. The lead stays thin. One phase for each build agent. At most 2 builders at once in the project.

| Job | Model |
|---|---|
| Explore the code, run the gates and the test queue | Haiku |
| Build LL1 and LL2 (routine: display, words, one tap) | Sonnet |
| Build LL2b, LL3, LL4, LL5, LL6 (decision flow, identity scoring files, replay safety, exam-file store) | Opus |
| Read the diff of LL1 and LL2 (a fresh agent, not the builder) | Sonnet |
| Read the diff of LL2b, LL3, LL4, LL5 (fresh agent, adversarial review before the push) | Opus |
| Look at a picture or a PDF (Stitch screen, screenshot) | A short-lived agent |

## Owner steps (the only work for the owner)

1. Approve this roadmap.
2. LL1: approve the Stitch picture. Say yes to the publish.
3. LL2: approve the new words (en, ms, ta). Phone check. Say yes to the publish.
4. LL2b: the second person is the QC (settled 2026-11-18). Phone check. Say yes to the publish.
5. LL3: say yes to the publish.
6. LL4: apply one migration by hand. Say yes to the publish.
7. LL5: DONE and live (25 Nov). Its first run on real data waits for the LL6 owner steps (LL6 is live since 26 Nov; not yet run against a real bucket).
8. LL6: make the derived key by hand once (step 2b); make the bucket and the access grant (step 4b); say yes to the proof run at an agreed time (step 4c).
9. LL7: rounds 1 to 3 are done (round 3 on 27 Nov, hand counts, no rule change). The routine is approved (26 Nov 2026). Round 4 waits for 40+ decided cases on one engine version (see the gate above); then pick one of the 3 error groups.
10. Still owed (17 Dec 2026): ONE phone check, LL2b (the QC "Facts in doubt" block). Closed without a check: LL1 and the withdraw card (in daily use for four weeks; used in the 13-14 Dec phone checks), LL2 (superseded by F3), LL4 (a data check: the column exists and writes).
11. LRN-00 (key, bucket, proof run) is parked until 40+ cases; the runbook is `2026-11-13-a5-replay-owner-steps.md`.

## Not in this plan

- Audit step 4 (weekly list of new document shapes) and step 5 (proven green facts skip the human tick).
- Any change to a rule that decides eligibility or money.
- Any paid AI call. Any re-read of stored documents.
- Back-fill of old rows.

## Verification (end to end)

- While building: targeted tests only (`pytest apps/scholarship/tests/test_verdict_audit.py`, the new guard test, the jest file).
- Once before each push, through the queue:
  `python Settings/_tools/test_queue.py -- <full pytest command>` and `python Settings/_tools/test_queue.py -- npm run gates`.
- After each publish: read the Cloud Build status. Then compare the card with one read-only count query (counts only, no names).
- LL3: prove the guard by hand once (edit a logic line, see the test fail, undo).
- LL5: compare the replay counts with the LL1 card for the same versions.

## After approval

- Add LL1–LL7 (and LL2b) to the HalaTuju queue. The owner sets the dates.
- Start LL1 with `Settings/_workflows/sprint-start.md`.
