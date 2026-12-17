# Semester results: method build (sprint plan)

## Sprint IDs (standard of 17 Dec 2026)

Plan code `SEM` (see `docs/plans/plan-codes.md`). IDs are permanent; the old names below stay in the body in brackets.

| ID | Goal | Status | Commit |
|---|---|---|---|
| SEM-01 | The semester results method build (phases 1 to 3) | done | fd4cb8631 (merged into main) |
| SEM-00 | Phase 4: the paid re-read of stored semester results (owner yes, count of decided cases) | done (ran 6 Dec 2026: release-decisions executions 2b2rt dry run, dz8k9, fbzjq; pass reextract_2026_12_semester; 17 undecided slips, about US$0.09; checked 17 Dec, nothing left to read; the 43 decided slips stay on the old read by choice 2a) | - |

Old name -> new ID: the sprint (phases 1 to 3) -> SEM-01; Phase 4 -> SEM-00.

**Date:** 2026-12-01
**Lane:** Misc (lane 3). **Branch:** `semester-results-build`. **Base:** `8ce233ca0` (the plan was written at `9c9d445f6`).
**Source of truth:** `docs/semester-results-study.md`, Part 3. The owner approved choices 1a to 5a on 2026-12-01.
**Status:** BUILT and reviewed in three rounds (fixes made after each). Head before the docs commit: `fd4cb8631`. Not pushed. The real re-read (Phase 4) has NOT been run; it needs the owner's yes. Debt: TD-846, TD-847, TD-848, TD-842.

## 1. What we build, in plain words

Today the reader reads a semester result from the text layer only. It cannot tell "the name is not printed" from
"I could not read the name". So good documents go amber for the wrong reason, and wrong documents pass.

After this sprint:

1. The reader looks at the page-1 **picture** at high detail, plus the text layer.
2. For each of name, IC, student number, institution and CGPA, the reader says **how** it got its answer:
   read, not legible, or not printed.
3. The reader says what **kind** of document it is (semester result, transcript, exam slip, offer letter, and so on).
4. The engine turns those words into honest statuses. The chips show honest words in English, Malay and Tamil.
5. A document of the wrong kind with no CGPA is stored as a wrong document. The student gets the
   "semester result missing" ask again (choice 5a).
6. The re-read job can take a list of ids and skips decided cases.

Old reads do not change. They keep `no_ref` until a re-read. The re-read of live documents is **not** in this
sprint. It needs the owner's yes, with a count and a cost.

## 2. Hard limits for every agent

- No paid calls. The AI is mocked in every test.
- No re-extraction from a local checkout. No live database read.
- No student names, ICs, emails or phone numbers anywhere. No images in a long-lived context.
- Never open or print `.env` or `.env.local`.
- No `git add -A`. Commit with a message file and `-F`. No backticks in a commit message.
- Heavy tests go through `C:/Users/tamil/Python/Settings/_tools/test_queue.py`.
- Never raise a budget, a floor or a ledger. Split the file first. No `eslint-disable`.
- No push. No deploy.
- Every build brief ends with: "Stop at 120k. Commit your work. Send back a split plan."

## 3. Do not touch (version locks)

| Item | Why |
|---|---|
| `sanitize._sanitize_extracted_fields`, `sanitize._drop_expected_warnings` | Pinned by the offer reader |
| `judge._strip_name_label`, `gemini_read._WARNING_VOICE` | Pinned by the offer reader |
| `read_errors.EMPTY_ANSWER` | Pinned by `results_doc` and the offer reader |
| `field_extraction._read_higher_results` | Pinned by `results_doc` |
| `offer_exact.ISSUER_PRINTS_NO_IC` | Pinned by the verdict engine. The semester no-IC list is a separate, new list |
| `academic_engine._group_rows` | Pinned by `stpm_parse` and `matric_parse` |
| `verdict_context.py` | An edit trips `VERDICT_ENGINE_VERSION`. Edit only if it cannot be avoided, and report it first |

If a builder finds that one of these must change, the builder stops and reports. The builder does not edit it.

## 4. Phases

### Phase 0: make room (Sonnet builder, moves only, its own commit)

- Measure test baselines on `9c9d445f6` for every test file in section 6. Do not inherit old counts.
- `apps/scholarship/model_registry.py` is at 600 lines, which is the limit. Split it (moves only) so a new
  `semester_reader` entry fits. Extend the guards to the new file (`test_model_versions.py`,
  `test_model_digest.py`, code standards).
- Confirm the four line references the pre-flight could not confirm: `get_semester_check`, `_academic_doc`,
  the row pick in `reextract_documents.py`, the decided-case skip in `reread_academic_ocr.py`.
- Bite check: break the guard on purpose once, see it fail, put it back.
- Targeted tests: `tests/test_model_versions.py`, `tests/test_model_digest.py`, code-standards tests.

### Phase 1: what is stored (Opus builder)

| File | Change |
|---|---|
| `vision/schemas.py` | Semester schema: `semester_name_state`, `semester_nric_state`, `semester_student_no_state`, `semester_institution_state`, `semester_cgpa_state`, `semester_cgpa_label`, `semester_cgpa_term`, `semester_doc_kind`, `semester_capture`, `semester_cut_off`, and the value `student_no`. Hints for the reader |
| `vision/semester_read.py` (NEW) | Two-call page read. Page 1 alone at high detail. Pages 2 to 4 in a second call, default detail, only when page 1 left CGPA, programme or semester blank. Page 1 always wins. The guards. The semester no-IC list (UMPSA, UMT). `SEMESTER_READER_VERSION = '1.0.0'` |
| `vision/field_extraction.py` | A semester branch in the dispatcher. Stamp key added to `_EX_KEPT`. `_empty_answer_failed` runs, except that a wrong-kind read keeps its kind |
| `vision/judge.py` | All `semester_*` keys join `BOOKKEEPING_FIELDS`. A semester branch in `doc_student_verdict` gives `wrong_doc` for wrong kind AND no CGPA (choice 5a) |
| `resolution_doc_match.py` | `_academic_doc` holds `unreadable` for `semester_result` only. `school_leaving_cert` does not move |
| `model_registry.py` (or its new split file) | `MODELS['semester_reader']` entry |
| `model_versions/semester_reader.json` (NEW) | `1.0.0` with digest and note |
| `genuineness/results_doc.py` + `model_versions/results_doc.json` | `MODEL_VERSION` 1.38.0 to 1.39.0, new entry at the END |

Guards in the new helper (not in the sanitize functions):

- State `read` with a blank value becomes `not_legible`.
- A value with state `not_printed` becomes `read`.
- An IC that is not 12 digits becomes blank and `not_legible`.
- A `semester_*` key can never make a blank read look filled.

Then: **fresh Opus adversarial review of phases 0 and 1** (round 1 of 3 at most).

### Phase 2a: engine and chips (Opus builder)

| File | Change |
|---|---|
| NEW module for semester statuses | `not_legible`, `not_on_page`, `not_printed` (IC only: reader word AND the semester no-IC list). Rule 1 and Rule 2 from study 3.4 |
| `academic_engine.py` | One call from `semester_check` only. The file has 3 lines of room under its budget |
| `doc_chips_academic.py` | `_id_row`, `semester_rows`, `_plain_rows`, `type_rows`, `student_action`. New chip key `institution` (officer only). Red Type row `not_semester_result`. Name and IC capped "Not checked: wrong document." |
| `doc_chips_student.py`, `serializers/documents.py` | Carry the new statuses and reasons |
| Doors (section 5) | Read each one. Change only where the new shape breaks it. `reread_academic_ocr._NOT_READ` treats `wrong_doc` as not read: decide and test |

### Phase 2b: web and words (Sonnet builder, after 2a fixes the API shape)

| File | Change |
|---|---|
| `lib/cockpitDocFacts.ts` | Amber and grey mapping for the new statuses |
| `lib/academicChecks.ts` | The wrong-document cap |
| `components/.../docChipRow.tsx`, `checklists.tsx`, `lib/admin-api/documents.ts` | New reason words through `reasonWordsFor`; types |
| `messages/en.json`, `ms.json`, `ta.json` | Words from study 3.5: `not_on_page`, `not_printed`, `institution.not_shown`, `institution.untied`, `not_semester_result`. Narrowest namespace (`admin.*` where the word is officer only). Tamil follows the style guide; review goes to Sol |
| `faq-reviewer.tsx`, `basics-four-checks.tsx` | Reviewer Guide and FAQ in the same change (29 lines of room in `faq-reviewer.tsx`; split first if it does not fit) |

Bundle: measure in a real `npm ci` tree. A pass by a few bytes is not a pass.

### Phase 3: the re-read job (Sonnet builder, in parallel with 2a)

| File | Change |
|---|---|
| `management/commands/reextract_documents.py` | A list-of-ids option. Skip decided cases (`decided_record`), with an opt-in to include. Leave out superseded rows and `request_code = 'in_programme'` slips. New `REEXTRACT_PASS` |

Tests use mocks only. The job is not run against live data in this sprint.

Then: **fresh Opus adversarial review of phases 2a, 2b and 3**. Three review rounds at most for the whole item;
after that I stop and ask.

### Gates (Haiku agent, once, through the queue)

- API: full `pytest -n auto`, `manage.py check`, `makemigrations --check`.
- Web: `npm run gates`, `npm run bundle-budget -- --gate`, `npm run mobile-check`.
- Golden masters must not move: SPM 5,319 and STPM 2,025.

### Phase 4 [SEM-00]: NOT in this sprint (live, owner's yes needed)

1. Dry run to measure real tokens.
2. Pilot re-read: the 27 less the decided cases. Estimate about US$0.004 per document, before output and thinking.
3. Score against study 2.3. Owner phone check.
4. The rest of the 55 (estimate about US$0.25 in all).

## 5. Doors (every reader and writer of the changed shape)

**Writers of a semester read:** `field_extraction._build_read_result`; `views/documents.py` (rate limit gives
`review_manually`); the new semester branch in `judge.doc_student_verdict`.

**Readers of the read or its statuses:** `academic_engine.semester_check`, `doc_chips_academic.semester_rows` and
`type_rows`, `doc_chips.py`, `doc_chips_student.py`, `serializers/documents.py`, `promotion.py`,
`check2_queries.py`, `income_engine/epf_evidence.py`, `genuineness/stpm_doc.py`, `eval/replay/adapters.py`,
`engine_map.py`, `read_errors.py`, `results_review.py`; web `cockpitDocFacts.ts`, `academicChecks.ts`,
`cockpitVerdict.ts`, `docCategory.ts`, `actionCentre.ts`, `docChipRow.tsx`, `DocumentsDrawer.tsx`,
`DocChecksPanel.tsx`.

**Readers of `wrong_doc`:** `academic_engine.py`, `help_verdict.py`, `help_engine.py`, `higher_results.py`,
`income_engine/evidence.py`, `reread_academic_ocr.py`, `resolution_doc_match.py`; web `incomeChecks.ts`,
`documentHelp.ts`, `checklistsPathway.tsx`, `api/documents.ts`.

**Readers of `doc_match_verdict`:** `promotion.py`, `backfill_untagged_income_docs.py`, `eval_doc_recognition.py`.

**Fingerprint:** a new reader stamp in `vision_fields` can change a decided-case fingerprint (LL5 B1). Phase 1
checks this and reports. New uploads only get the stamp; old reads are not rewritten.

## 6. Tests

API: `tests/test_gemini_response_schemas.py`, `tests/test_model_versions.py`, `tests/test_model_digest.py`,
`test_doc_chips.py`, `test_doc_chips_academic*.py`, `tests/test_documents.py`, `tests/test_academic_engine.py`,
`tests/test_reread_academic_ocr.py`, `tests/test_reextract.py`, `tests/test_resolution.py`, plus new files for
`semester_read` and the semester statuses.

Web: `src/lib/__tests__/officerCockpit.test.ts`, `academicChips.test.tsx`, `docChips.test.tsx`,
`academicChecksPanel.test.tsx`, `aiNotesPanel.test.tsx`, `placeholder-parity.test.ts`, `doc-chip-parity.test.ts`,
`codeStandards.test.ts`, `scripts/check-i18n.js`.

New tests must cover the neighbouring states, not only the happy path:

- Page 1 blank. A PDF with no text layer. A field that is printed but blank.
- Each guard, one test each.
- IC `not_printed` for UMPSA and UMT is grey; the same word for another issuer is amber.
- Wrong kind with a CGPA read is NOT a wrong document. Wrong kind with no CGPA is.
- `school_leaving_cert` does not move.
- An old read (no `semester_*` keys) gives the same answer as today.
- One document's fault never paints another (TD-742).
- No test that waits on one thing and asserts on another.

## 7. Versions and migration

| Item | Change |
|---|---|
| `SEMESTER_READER_VERSION` | NEW, `1.0.0`, registered, stamped on each read |
| `results_doc` `MODEL_VERSION` | 1.38.0 to 1.39.0 |
| `OFFER_READER_VERSION` | No change (its pinned items are not touched) |
| `VERDICT_ENGINE_VERSION` | No change expected. If a verdict-engine file must change, the builder reports first |
| Migration | **None.** Reads live in `ApplicantDocument.vision_fields` (JSON) |

## 8. Agents and models

| Work | Model | At once |
|---|---|---|
| Phase 0 split | Sonnet | 1 |
| Phase 1 reader | Opus | 1 |
| Review of 0 + 1 | Opus, fresh, adversarial | |
| Phase 2a engine and chips | Opus | with phase 3 (2 builders) |
| Phase 3 job | Sonnet | with phase 2a |
| Phase 2b web and words | Sonnet | 1, after 2a |
| Review of 2a + 2b + 3 | Opus, fresh, adversarial | |
| Gates | Haiku | |

Never more than 2 builders at once. About 40 to 45 files (cap for an agent team: 60).

## 9. Risks

1. **Offer-reader lock.** A shared helper edit trips another model's digest. Guard: section 3, and the digest
   tests run in every phase.
2. **`academic_engine.py` has 3 lines of room.** Guard: the new statuses live in a new module.
3. **`spm-slip-guard-2` is not merged.** It edits the same dispatcher. One of the two must rebase.
4. **Bundle.** A student word in `scholarship.*` loads on 17 routes. Guard: officer words go in `admin.*`;
   measure the tightest routes (`/scholarship/application` 210, `/profile` 200.8).
5. **New uploads cost a little more.** Same call count as today (1 call; 2 when page 1 leaves CGPA blank), but
   the high-detail picture adds input tokens. Estimate about US$0.004 per upload.
6. **Decided-case fingerprints.** See section 5.

## 10. Hand-back

Head sha, commit list, trailers (`Migration: none`, `Services: api + web`, `Phone-check:` listed), test counts
before and after, review verdicts, found-not-fixed list, and the owner phone checks: one good semester result
goes green; one with no IC printed (UMPSA or UMT) shows grey "not printed"; one wrong document shows the red
Type row and the student gets the ask again.

Docs in the same sprint: `CHANGELOG.md`, `docs/decisions.md` (1a to 5a), this plan, the study.
