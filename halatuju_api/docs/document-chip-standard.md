# Document chip standard

Status: Sprint 0 built on 2026-11-27 (branch `chip-std-s0`). Sprint 1 phase 1a (server only) built on 2026-11-28 (branch `chip-std-s1`). Both are display only, with no visible change and no verdict change.
Approved look: `docs/document-chip-mockup-approved-2026-11-26.html`.

**What a chip costs a card** (weights, points, bands, what blocks) lives in `docs/card-points-system.html`, the Card Points System. It is a versioned KEY document (owner, 9 Dec 2026). Every chip colour or weight change, or new chip, amends it and raises its version. This file says how chips are drawn; that file says what they cost.

**Arc closed 4 Dec 2026: every document family below is on the standard (server and both screens).** The officer profile ticks (name, NRIC, school, grades, CGPA, address, STR) now read the served officer chips (`lib/fieldVerification.ts`); the `parentName` tick keeps the old rule, and the four offer ticks are unchanged. Live read-only count on 3 Dec: 1241 applications, 0 ticks change. Where a row below says "the web moves in Phase C" or "server only", that is history: those families were drawn from the served chips in Sprint 5 Phases C and D.

## What Sprint 0 adds

One server module, `apps/scholarship/doc_chips.py`, builds every document's chips. It reproduces **today's** officer-drawer colours exactly.

- `chips_for(payload)` works on the serialized document dict and makes no database queries. Each chip is a dict:
  - `key`: the chip's field
  - `status`: verified / partial / not / unknown
  - `state`: green / amber / red / grey
  - `student_action`: always `none` in Sprint 0. The allowed values are none / reupload / fix_entry / add_doc / we_check.
  - `reason`: the raw check word
  - `kind`: fact / year
  - `value`: year chips only
- `pill_for(chips)` skips year chips and grey chips. It returns `unread` when no chips are left, `verified` when all are green, and `check` otherwise.
- `ApplicantDocumentSerializer` now serves `chips`, `chip_pill` and `read_at`. `read_at` is the later of `vision_run_at` and `vision_fields_run_at`, or null. The officer serializer (`sgd_conversion.AdminApplicantDocumentSerializer`) inherits all three.
- Nothing reads the served chips yet. Sprint 1 and later move the screens onto them.

### Guards

- **Parity fixture**: `apps/scholarship/tests/fixtures/doc_chip_parity.json` holds 100 synthetic cases.
  - `tests/test_doc_chips.py` checks the server against it.
  - `halatuju-web/src/lib/__tests__/doc-chip-parity.test.ts` checks today's web against the same file. That means the officer drawer's drawing (`ChipLine`, `drawerChips`, `drawerPill`) fed the served chips, and `relationshipChips` (the old reference; no profile tick reads birth-certificate or guardianship facts). A second test (`doc-chip-parity-ticks.test.ts`) checks that the `documentFacts` that feed a profile tick agree with the served chips.
  - So the two sides can only agree or both go red.
  - The server follows JavaScript's idea of "empty": an empty `{}` check is still a check, an empty list is "true", and only text is trimmed. The fixture has cases for each.
  - Where today's web would crash (for example `.trim()` on a number), the server gives a quiet answer instead. Those cases are tested on the server side only, because the web half cannot run them.
- **Never breaks a read**: if working out the chips raises, the serializer logs the document id and the error type only (never a value), and serves `chips = []`, `chip_pill = 'unread'`. The same goes for `read_at`, which falls back to null. Without this, one bad value would turn a document list into an error page, and after an upload it would re-run the paid read.
- **The student screens draw only served chips (chip S9 B2)**: the student document cards draw exactly `chips` as served. The old web student fallback rules (`utilityBillChips`, `strChips`, `incomeProofChips`, `offerStudentChips`, the IC kind paths and their action helpers) are deleted. A document with no served chips (a failed chip run, an old payload, or a type that has none, including the checklist types) draws no checks block and no pill: the student card never drew a pill. The IC card's amber genuineness note comes only from the served note chip (key `genuineness`, kind `note`, its own label), never from the raw `authenticity` field. Kept on purpose (owner pick s9a): `documentFacts`, `relationshipChips` and the profile tick lines, which the officer screens and the profile still read. The student rules are covered by the Python student chip tests and the shared parity fixture `student_cases` (the web half, `student-chip-parity.test.tsx`, hands the real student cards each served list).
- **Display only**: `tests/test_doc_chips_import_fence.py` enforces it in four ways:
  - No engine file names `doc_chips`.
  - Only the document serializer and the dry run import it. This is checked across the whole api: every app and the `halatuju` project package.
  - A fresh interpreter that imports every engine never loads it.
  - No engine reads `['chips']` / `.get('chips')` off a payload, or names `chip_pill` at all.

  "Engine" here also covers the modules next to the verdict: `resolution*`, `genuineness`, `link_display`, `higher_results`, `income_str_ownership`, and the eligibility and gift modules. The test's docstring explains why a static transitive walk was not used: the package `__init__` files pull in the whole app.
- **Dry run**: `apps/scholarship/eval/chip_dry_run.py` runs `run_dry(old, new)` inside one read-only transaction that is always rolled back (`offer_s4_dry_run.read_only_rollback`).
  - It counts, per document type: documents, chips, chips whose state would change, pills that would change, and student/officer differences.
  - It also checks that every application's verdict bands are identical. While it re-reads the bands, the chip functions are rigged to raise. The serializer calls them through the module, so the rig catches a verdict path that serializes a document too. This proves it for the data the run reads, not for code paths that data never reaches.
  - It runs one documents query per application, plus the serializers' reads, over every application. So it is hand-run only, on the owner's word, never at a busy time.
  - It outputs counts only. It is unit-tested on the test database only. Never point it at a live database from a checkout.

### Kept on purpose: student and officer can differ on one chip

`figure_refused` is served only on the officer payload. So on a salary slip or EPF statement the officer sees the **Amount / Contribution** chip in amber (same key as the plain value, reason `figure_refused`, "Amount looks misread."), and the plain value is dropped. Since Sprint 3 the old `amount_unusable` / `contribution_unusable` keys are gone. The student payload never shows a refused figure: the student sees the plain value, as before.

## What Sprint 1 phase 1a adds (server only)

**Audience split.** The two payloads now serve different chips under the same three keys (`chips`, `chip_pill`, `read_at`):

- the student's `ApplicantDocumentSerializer` (`chip_audience = 'student'`) serves `doc_chips_student`;
- the officer's `sgd_conversion.AdminApplicantDocumentSerializer` (`chip_audience = 'officer'`) serves `doc_chips`.

**The student module.** `apps/scholarship/doc_chips_student.py` ports the badges today's student checklists draw under an upload card (`checklists.tsx`, `checklistsPathway.tsx`, and the dispatch in `cards.tsx`), rule for rule. Its chip is the officer shape plus one key:

- `kind` is fact (a status badge) / plain (a grey "from the document" tag) / note (the amber genuineness note);
- `label` is today's badge word as its full i18n key. The student's word cannot be worked out from the colour, so it travels with the chip. `label` is **student-only**: officer chips (`doc_chips`) never carry it, so the web chip type must mark it optional (`label?: string`);
- `student_action` is `none` everywhere;
- The officer `pill_for` skips only year chips (and grey ones) and serves `problem` for any red one. The student `pill_for` counts `fact` chips only. The student draws no pill today.

**Parity.** The shared fixture gains 60 synthetic `student_cases`. `tests/test_doc_chips_student.py` checks the server; `halatuju-web/src/components/ScholarshipDocuments/__tests__/student-chip-parity.test.tsx` renders today's student checklists on the same cases (with a stub `t`) and reads every badge off the screen: colour, word and row. No component was changed.

**Student vs officer today** (copied as they are; nothing fixed):

| Where | Student | Officer |
|---|---|---|
| Utility address not found | amber (Sprint 2: same as the officer) | amber |
| IC genuineness note | Doc 7: a Type chip, hidden when genuine or likely genuine (the same rule as the officer). A read IC (own or parent) has no genuineness note when genuine or likely genuine, and none beside a Type chip; the sample-copy note (`genuineness.sampleDoc`) is kept. The old note is kept only on a second read IC and an unread IC (parked, TD-856), and on a parent IC not read yet | per the officer rules |
| Birth certificate | Chip S6: the same chips as the officer (Type, Child, Mother, Father); no single `unreadable` chip on either screen | the same |
| Offer letter | Chip S7: the same chips as the officer (Type, Name, IC No, Course, Reporting date) with an action line on amber / red; programme, institution, issuer, date and address are plain values (no "from your letter" tag) | the same chips (Pathway for Course); the copied values show in the Checks panel only; `intakeYear` stays, officer only |
| STR stale / future | Sprint 4: the same on both (Status grey, Year amber) | Sprint 4: the same on both |
| Results slip not SPM / not compared | Sprint 5 (server): a grey chip on both | a grey chip on both |
| Year chips | none | `exam_year` / `intake_year` |
| Pill | none drawn | served and drawn |
| Unread IC | no checklist until read (`[]`) | two grey chips |

**Known gaps (for Phase 1b).** The server works from ONE document at a time, so it cannot see what a screen decides from the whole card or from another code path. Each of these must be closed (or the screen kept on its own drawing for that case) before Phase 1b moves the student screen onto the served chips:

1. **Higher results (server side closed in Sprint 5 Phase A).** The student module now serves full chips for a higher result on the SPM slot and for the higher results. The web still draws them from lazy components outside the two files until Phase C moves them onto the served chips.
2. **A second read IC on one card.** `cards.tsx` (`visionDoc = existing.find((d) => d.vision_run_at)`) gives `ICChecklist` only to the FIRST read IC on a card; a second read IC there gets `SupportingDocChip` + `GenuinenessNote`. The server (`doc_chips_student.chips_for`) gives every read IC the IC checklist.
3. **The no-app income fallback.** `IncomeProofCard` (used from `ScholarshipDocuments.tsx` when there is no application, rendered in `cards.tsx`) draws only `SupportingDocChip` for `str` / `salary_slip` / `epf`, never their checklists. The server serves those types' checklists.
4. **The jest dispatch is a copy.** `student-chip-parity.test.tsx` (`checks`) copies the `cards.tsx` dispatch rather than rendering `cards.tsx`, so a change to the dispatch in `cards.tsx` would not fail it. Phase 1b should render the real card, or pin the dispatch.
5. **Officer chips spoken twice (open, for the family sprints).** Some officer fact chips still carry a state word in their text, and the drawer adds the hidden state word too, so a screen reader hears it twice or hears two messages: `unreadable` ("Could not read" + "not checked"), `stale` ("Outdated"), `wrong_card`, `genuine`. (Sprint 3 retired `ic_no_mismatch`, `amount_unusable` and `contribution_unusable` for the income documents.) Each family sprint retires that text to the field name only (owner rule, 2026-11-26), which closes this for its chips.
6. **Bill Name green with nothing to compare (owner item, Sprint 2).** The bill `name` chip reads `utility_check.name` / `name_note` only. The engine serves `name_note` '' both when the holder matches a family member AND when there was no reference name at all to compare against (rare: a student profile with no name, no family list, no parent IC). The chip cannot tell the two apart, so it shows green. Fixing it needs an engine signal (out of scope for a display sprint). Pinned by `tests/test_doc_chips_bills.py::OfficerBillChipTests::test_known_gap_name_is_green_with_nothing_to_compare`, so a later fix shows up.
7. **Bills show Type only as red (wrong type).** The server serves only `not_*` for a bill's type (`AUTH_WRONG_TYPE_ONLY`), so an amber Type needs a genuineness scorer for bills (owner item).
8. **EPF date is not checked by the engine; shown plain.** (Owner, Sprint 3.) The EPF statement has no Date chip and no ladder: `statementDate` is a plain value, never green. The old green "Current" chip is gone.
9. **The student support document is unchanged (Sprint 3).** Only the officer `income_support_doc` chips moved (Evidence unread = amber, the amount plain). The student screen keeps today's `SupportingDocChip` (Finish 5: now drawn from the served chip, `ServedSoftChips`).
10. **CLOSED in round 1:** an income IC No served `check` / `check_near` / `check_one` / `check_both` is amber and now has the officer reason line `docsDrawer.reason.incomeIcNear` ("IC No is a near match. Check it by eye.").

**Harder fence (N1, N2, N3, N7).** The import fence now covers both modules and flags a `doc_chips` / `chips_for` / `pill_for` Name or Attribute in an engine (N1), any engine import from inside the api of a module path with a part starting `serializers` (so `serializers_admin` and `serializers_org_requests` too), or of `sgd_conversion` / `upload_read` (N2, allowlist with a reason each; empty today; DRF's `rest_framework.serializers` is not flagged), the bare string `'chips'` or anything naming `chip_pill` (N3), and skips docstrings when scanning strings (N7). Only the document serializer and the dry run may name a chip module; the importer scan skips the chip files themselves by full path (`apps/scholarship/doc_chips*.py`), so a same-named file elsewhere is still scanned.

**Year chip (N5).** A year counts only when it is a str or an int (never a bool, float, dict or list). The web would draw such junk as text ("true"); the serializer only ever serves a str or an int, so the fixture is unaffected and no colour changes.

Checked (round 1 review): no served year can be a float. Every served year is a **string** today. `stpm_parse` holds the STPM year as an int inside the parser (`_cert_year`, `stpm_columns`), but stores it as `str(year)`; the served `higher_check.exam_year` then goes through `higher_results._stpm_exam_year` (a `20dd` string or `''`) or `exam_years.stored_transcript_year` (a string). `academic_check.exam_year` (`academic_engine`, a regex group or `''`), `pathway_check.intake_year` (`pathway_engine`, the same) and `wrong_slip` (`''`) are strings too. The rule is not widened to floats: JavaScript draws `2025.0` as "2025" while Python's `str(2025.0)` is "2025.0", so a float would not draw the same.

**Loud fallback (N6).** When working out the chips raises, the serializer still serves `chips = []`, `chip_pill = 'unread'`. It now logs at ERROR, once per process per exception type, with the document id and the exception type name only, and bumps `serializers.documents.CHIP_FALLBACKS['count']` on every fallback.

**Dry run.** `chip_dry_run` counts both audiences: `chips`, `state_changed`, `pill_changed` (officer, `old` / `new`), `problem_pills` and `check_to_problem` (officer documents that read Problem, and that moved from Check under a frozen pre-Problem rule) and `student_chips`, `student_state_changed`, `student_pill_changed` (student, `student_old` / `student_new`). Sprint 0's `student_differs` is gone: the audiences now differ on purpose. While it re-reads the bands, EVERY public function of both modules (`chips_for`, `pill_for`, `fact_chips`, `fact_status`, `year_chip`, `genuineness_note_key`) is rigged to raise. It also reports `chip_fallbacks`, how far `CHIP_FALLBACKS['count']` moved during the run (N6), so a clean run proves 0 fallbacks as well as 0 changes.

## What Sprint 5 Phase A adds (Academic, server only)

Owner brief 2026-11-29. Presenting only: the chips draw the engine words of `academic_engine.student_slip_check`, `wrong_slip.slip_check` and `higher_results.student_higher_check`; no engine, ladder, verdict, band, award or MODEL_VERSION change. No web change: the web fallbacks still draw today's rules (Phase C).

**One module, one rule.** `apps/scholarship/doc_chips_academic.py` holds the rule for both audiences (`slip_rows` / `higher_rows`, a row = role, status, reason, capped). `doc_chips.fact_chips` and `doc_chips_student.chips_for` call it; it is in the import fence. It reads the serializer output only (no DB query).

**Results slip, today → target (officer and student get the same states):**

| Chip | Today (officer / student) | Target |
|---|---|---|
| `type` | officer `genuine` / `wrongType` chip; student amber note | the genuineness chip (key `type`): hidden on genuine / likely_genuine, amber on suspect, red on `not_*`, amber on final_owed (reason `final_owed`, student add_doc; review r2, was grey). Shown first. |
| `name`, `subjects`, `results` | pending amber (officer); student unreadable grey, not_compared row dropped, not_spm no badge | match green; partial / uncertain / unreadable amber; mismatch red; not_compared / not_spm grey; pending: Subjects / Results amber (reason `pending`) when `slip_count` is a number above 0 (a short read or an entered subject with no readable grade, "check by eye"), else grey; Name pending always grey (review r1) |
| cap | name / subjects / results red | the same (`SLIP_CAPPED`); the student's exam tag is dropped under the cap |
| higher kind on the SPM slot | `name` + red `type` | ONE red `type` (reason `higher_kind`) + `name`; no second genuineness chip; Name capped only by a `not_*` word |
| `examYear` | year chip | unchanged (officer only) |

**Higher results, today → target:**

| Chip | Today | Target |
|---|---|---|
| `type` | genuineness chip, no cap; student: note only | the genuineness chip as for the slip; a red Type caps Name, Kind, CGPA, Results (`HIGHER_CAPPED`; Kind added in review r1) |
| `name` | as engine word | as for the slip |
| `kind` (was `type`) | red on any word but match | match green; different / spm red; blank after a read with a kind held and none detected amber `kind_unknown` (cannot tell; review r2); blank after a read with a kind held and a kind detected (an undeclared upload) amber `kind_undeclared` (TD-814, owner 1 Dec); blank on an unreadable upload (`readable` False) with a kind held amber `unreadable` (TD-815); anything else grey |
| `cgpa` | | match green; mismatch red; unreadable amber; pending: grey when not read (`readable` None) or nothing entered (`cgpa_entered` None), amber `unknown_label` when read with a figure on the page and one entered |
| `results` | only when `grades_status` set | the same; match green, mismatch red, not_compared grey; pending amber (it is only made after a read; review r1): we_check when a row is named in `unrecognised` / `uncertain` / `unchecked`, else reason `unreadable` (no result row was read; review r2) |
| student | genuineness note only | the same chips, label `scholarship.docs.slipCheck.<key>` |

**Student actions** (green / grey / plain: `none`): Type and any capped chip reupload, except a `final_owed` Type add_doc (review r2) (a deferred read: amber Type we_check, review r4); Name red fix_entry, partial we_check, unreadable reupload; Subjects / Results red fix_entry, uncertain we_check, unreadable reupload; Kind different fix_entry, spm reupload, `kind_unknown` we_check (review r2), `kind_undeclared` we_check (TD-814), `unreadable` reupload (TD-815); CGPA mismatch fix_entry, unreadable reupload, `unknown_label` we_check (review r1, was reupload); any `pending` amber (Subjects / Results / higher Results) we_check, except higher Results with no row read (reason `unreadable`) reupload (review r2). Officer amber / red chips carry the engine word (or the cap word, `higher_kind`, `unknown_label`, `kind_unknown`, `kind_undeclared`, `final_owed`, `unreadable`) as the reason.

**Genuineness note (open owner question; built on the brief's pick).** On a read results slip or higher results the plain note (`genuineness.note`) is dropped when a Type chip really shows (review r1: a likely-genuine document has no Type chip, so it keeps today's note, as before Sprint 5); the special notes stay (sample copy, ask for the final, not a results paper). Switch: `doc_chips_student.ACADEMIC_NOTE_SPECIAL_ONLY` (False brings every note back). With no check yet the old path is kept.

**Owed to Phase C (web):** the officer fallback (`drawerChips`) and the student `DocChecks` follow the fixture (61 jest cases failed at Phase A, from 0 before Sprint 5; the running total is in the review sections below); i18n keys `scholarship.docs.slipCheck.type / kind / cgpa`, `admin.scholarship.docsDrawer.fact.kind`, the officer reason lines and the student action lines.

## What Sprint 5 Phase B adds (semester result and school-leaving certificate, server only)

Owner brief 2026-11-29. Presenting only: the chips draw the engine words of `academic_engine.semester_check` and `academic_engine.student_school_leaving_check`; no engine, ladder, verdict, band, award or MODEL_VERSION change, no DB query. The old `doc_chips._semester` / `_school_leaving` are removed; both types now go through `doc_chips_academic` (`semester_rows` / `leaving_rows`) for both audiences. No web change (Phase C).

**The no_ref split.** The engine's `no_ref` means either side was blank (the document's value or the profile's). The served check carries the document's value beside the word (`name`, `nric`, `school`), so: a value read (the reference is missing, nothing to compare) is grey, reason `no_ref`; nothing read is amber, reason `unreadable`. A value is read only when it has at least one letter or digit (any script; review r1): blank, '-', '.' and other punctuation-only values count as nothing read, on School, Name and IC No alike. A school made only of stop words (for example "SMK") counts as a value read, so grey.

**Semester result, today → target (officer and student get the same states):**

| Chip | Today | Target |
|---|---|---|
| `name`, `ic_no` (student `icNo`) | match / partial green; anything else red (not_found and no_ref included) | match green; partial amber; mismatch red; no_ref grey with a value read, amber (`unreadable`) without; anything unlisted grey |
| `cgpa` | green when read, else grey | a plain value (never coloured), only when the trimmed value is not blank |
| `type` | none | none (no genuineness check on the semester result; the student keeps today's note, sample copy included) |
| student | no chips (note only) | the same chips, label `scholarship.docs.semesterCheck.<key>` |

**School-leaving certificate, today → target:**

| Chip | Today | Target |
|---|---|---|
| `type` | none | red ONLY on a wrong type (`not_school_leaving_cert`; any `not_*` word, but the serializer serves only that one, AUTH_WRONG_TYPE_ONLY), shown first; otherwise hidden. Behind `doc_chips_academic.SCHOOL_LEAVING_TYPE_CHIP` (True; False = no Type chip, no cap, the student note comes back) |
| `school`, `name`, `ic_no` | as the engine word | match green; partial amber; mismatch red; no_ref split as above; capped red under a red Type (`LEAVING_CAPPED`) |
| `behaviour` | good green / concern amber / bad red | the same with no cap (owner rule 2026-07-15); capped red under a red Type (review r1: the rating was read off a document that is not a school-leaving certificate); `unknown` on a rating read amber `unclassified` (review r2), on a blank rating grey |
| student | no chips (note only) | the same chips, label `scholarship.docs.schoolLeavingCheck.<key>`; the plain genuineness note is dropped when the Type chip shows (special notes stay) |

**Student actions** (green / grey / plain: `none`): Name and School red fix_entry, partial we_check, blank on the document reupload; IC No red fix_entry, any amber reupload; Type and any capped chip reupload (Behaviour too, under the cap); Behaviour concern / bad we_check with no cap. Officer amber / red chips carry the engine word, `unreadable`, or the cap word as the reason.

**Not read yet** (no check object, a check that is not an object, or a deferred read: review r2): today's path, unchanged (no officer chips; the student genuineness note only).

**Owed to Phase C (web):** the officer fallback and the student `DocChecks` follow the fixture (25 more jest cases fail until then: 13 officer, 12 student). i18n keys: `scholarship.docs.semesterCheck.name / icNo / cgpa`; `scholarship.docs.schoolLeavingCheck.type / school / name / icNo / behaviour`; `admin.scholarship.docsDrawer.fact.type` on the school-leaving drawer if missing; the officer reason lines for `unreadable`, `no_ref` (grey: no line) and the `not_school_leaving_cert` cap; the student action lines for these chips.

## Sprint 5 review round 1 (server only)

Six fixes, presenting only (no engine word changed; meanings checked in `academic_engine.student_slip_check`, `academic_compare.spm_slip_compare` and `higher_results.student_higher_check`):

1. Results slip Subjects / Results `pending` with `slip_count` a number above 0 is amber (reason `pending`, student we_check); `slip_count` 0, missing or not a number stays grey. Higher results `grades_status` `pending` is always amber (we_check). Name `pending` stays grey.
   #807 (owner 1 Dec 2026, chip colour only): on the tertiary route a short read keeps the engine word Subjects `match` (the verdict, the doc match and the promotion read that word, and they do not move). The slip check also serves `subjects_short` (the read is short AND a typed subject went unchecked). When it is exactly `true`, the read found rows and the word is `match`, the Subjects chip is amber with reason `pending`, the same as the SPM route's short read. Only `doc_chips_academic` reads it.
2. Higher results Kind is capped under a red Type (student reupload).
3. School-leaving Behaviour is capped under a red Type (cap reason, student reupload); no cap keeps the owner colours.
4. no_ref "value read" needs a letter or digit, on School, Name and IC No (the engine's own blank test is a plain trim, so '-' reaches no_ref only when the other side is blank; counting it as nothing read gives the same amber as a blank value).
5. CGPA amber `unknown_label`: student we_check (was reupload).
6. The generic academic note is hidden only when a Type chip really appears (`ACADEMIC_NOTE_SPECIAL_ONLY` still switches it).

Fixture: 4 officer and 7 student academic cases changed, 8 officer and 8 student cases added (S5R). Jest parity: 100 of 280 fail until Phase C (was 86 of 264).

## Sprint 5 review round 2 (server only)

Five fixes, presenting only (no engine word changed; meanings checked in `read_errors.deferred_by_us`, `academic_engine.semester_check` / `student_school_leaving_check` / `student_slip_check` and `higher_results.student_higher_check` / `academic_fact`):

1. **A deferred read is not read.** A read our AI service put off (`vision_fields.student_verdict` 'review_manually' with no fields, as `read_errors.deferred_by_us`) still gets a check from the engines, with every value blank; on the semester result and the school-leaving certificate that was an amber "upload again". `doc_chips_academic.read_check` now treats it as not read on all four academic types: no officer chips (pill unread), the student keeps today's path (the grey "being checked" chip on the semester result and the school-leaving certificate, the genuineness note only on the slip and higher results). A read that holds fields, or one marked 'unreadable', is judged as before. Web form of "no fields": `!f || (typeof f === 'object' && Object.keys(f).length === 0)`.
2. **Higher results Kind "cannot tell".** Kind '' with `readable` True, a `kind_held` and no `kind_detected` is amber, reason `kind_unknown`, student we_check (the Academic card is not clean then either). It stays grey with no kind held or when nothing was read. When the kind was detected (an undeclared upload) it is amber `kind_undeclared`, student we_check (TD-814, owner 1 Dec). TD-815: after a read that found nothing usable (`readable` False) with a kind held, Kind is amber `unreadable` like the other chips on that upload, student reupload.
3. **Not the final result.** `final_owed` on the results slip and higher results is an amber Type, reason `final_owed`, student add_doc; it caps nothing and the "ask for the final" note stays. `doc_chips._genuineness_chip` is unchanged (grey `finalOwed`) for every other type; the academic module wraps it.
4. **Higher Results pending with no row read.** `grades_status` 'pending' with nothing in `unrecognised`, `uncertain` or `unchecked` (missing or not a list counts as nothing) means the results could not be read: reason `unreadable`, student reupload. A named row keeps reason `pending`, we_check.
5. **School-leaving Behaviour unclassified.** `kelakuan_status` 'unknown' on a rating read (a letter or digit, as for no_ref) is amber, reason `unclassified`, student we_check. A blank or punctuation-only rating stays grey; good / concern / bad keep the owner colours; the cap still wins.

**Known gaps (unchanged from before Sprint 5).** A semester result flagged as a sample copy shows no genuineness chip to the officer (there is no semester genuineness check; the student keeps the sample note). (The deferred-read Type chip gap is closed by review round 4.)

Fixture: 1 officer case changed (renamed 'S5 slip final owed is an amber type') and 4 student cases changed (higher results pending, higher final owed, leaving no_ref split, higher CGPA unknown label with grades pending); 15 officer and 15 student cases added (S5R2). Jest parity: 126 of 310 fail until Phase C (was 100 of 280).

## Sprint 5 review round 4 (owner Q3 a, server only)

The genuineness score of a deferred read comes from the page text, not the AI read, so review r2 hid a red or suspect Type chip the officer saw before Sprint 5. Now a deferred read keeps **only its Type row** (`doc_chips_academic.type_rows`, the same rule as a read document) and no other chip; nothing is capped, as nothing else is served.

- Results slip and higher results: red on `not_*`, amber on suspect, amber `final_owed`. School-leaving certificate: red on a wrong type only (Q1 a). Semester result: no Type chip, unchanged.
- Officer: the Type chip keeps its reason key; the pill follows `pill_for` (red problem, amber check).
- Student (`doc_chips_academic.serves_chips`): with a Type row the academic chips are served, not the deferred path. Red Type reupload; amber suspect **we_check** on a deferred read (a read document still says reupload); `final_owed` add_doc. The generic note gives way to the Type chip (Q2 a); the special notes stay. No exam tag and no plain value. With no Type row: today's deferred path, unchanged (never "upload again").
- A deferred read with no check object stays not read.

Tests: `tests/test_doc_chips_academic_r4.py`. One r2 test changed (the suspect half of the deferred slip / higher test: it now pins the amber Type, not the note). Fixture: 9 officer (ids 7640-7648) and 9 student (ids 9640-9648) cases added (S5R4); no case changed.

## The standard (target, from the approved mock-up)

| State | Symbol | Meaning |
|-------|--------|---------|
| green | ✓ | Checked. It agrees. |
| amber | ! | A person must look: near match, couldn't read, missing, older date, date not shown. |
| red | ✕ | Checked. It is wrong. |
| grey | (no symbol) | Not checked yet, or nothing to compare. |
| plain | (none) | A value copied from the document, shown as the value only. Never green. |

- **Pill**:
  - **Problem**: any red chip.
  - **Check**: any amber chip and no red.
  - **Verified**: all checked chips green.
  - **Unread**: nothing checked yet.

  The officer pill serves `problem` since Phase 1b (a red year chip alone is not one). The student `pill_for` is a separate rule: it counts fact chips only (plain tags and notes left out), while the officer rule skips only year chips. Any red counted chip is `problem` in both. Nothing draws the student pill yet.
- **Chip text** is the field name only. The genuineness chip's text is **Type**. (The student screen still draws today's words, for example "Matches"; moving them to the field name only waits for the student action lines in a later sprint.) Every officer chip (drawer and Checks panel, year chips included) carries one hidden state word for screen readers (matches, needs a look, does not match, not checked), in English, Malay and Tamil. Student chips whose text is already a result word ("Match", "Doesn't match…") skip it; the student offer IC chip for a no-IC issuer (text "IC number" only) keeps it. Some officer chips still hold a state word in their text, so they say the state twice (see Known gaps, item 5).
- **Officer drawer**: one short line per amber or red chip, in fixed words (English, Malay, Tamil). Grey and green chips get no line. Names, IC numbers and addresses appear only in the opened document. AI notes that belong to no chip show as a grey speech bubble with a count.
- **Read time**: short in the drawer, after the file name and a '·' ("read 25 Nov, 09:12"), in the active language, with the year added only when it is not this year. The file name is still cut to 30 characters; the read time shows even when there is no file name. Nothing is shown for an old payload with no `read_at`; "not read yet" only when `read_at` is null. The opened document always shows the full date and the upload time.
- **Student screen**: under each amber or red chip, an action line saying who acts and what to do. That is the `student_action` field, which is `none` until a later sprint fills it.

## Per type: today → target

"Today" is what `doc_chips` serves now, which is what the drawer draws. Chip keys are in `code`. "Target" is the standard above, applied to each type. It is a **proposal** drawn from the mock-up: each family's sprint confirms it with the owner before any colour changes, one family per sprint. The dry run counts each family's change first.

| Doc type | Today | Target |
|----------|-------|--------|
| ic | **Doc 7 (owner answers, both screens, `doc_chips_identity`):** `type` first (hidden when genuine or likely genuine; suspect amber, student action we_check; `not_ic` red, and then Name and IC No are red too, student action reupload), `name` (match green; partial amber; mismatch red, student fix_entry; unreadable AMBER, student reupload; nothing served grey), `ic_no` (match green; mismatch red, fix_entry; unreadable amber, reupload; nothing served grey). `address` is a plain value, student screen only. Officer reason line per amber / red chip (`docsDrawer.reason.ic*`). **Checks panel (officer only, `lib/identityChecks.ts`):** the name and IC No on the card beside the application's; a red Type drops the card's reads. The profile ticks do not move. | Done (server and web). |
| parent_ic | **Doc 7 (owner answers, both screens):** `name` and `ic_no` are compared with the household's income proof (`display_proof_name_status` / `display_proof_nric_status`): match green, mismatch red (reason: does not match their income document; not seen today: `income_ic_display` sends only match / no_ref, and mismatch only with a wrong card, which is amber, so a real disagreement is grey here and red on the income document), nothing to compare grey, card not readable amber. A wrong card (another family member's card, or a misread number) makes Name and IC No both amber, reason `wrong_card`, student we_check; the old "wrong card" chip label is retired. `type` as for the own IC (`not_parent_ic` red caps Name and IC No). `relationship` (patronymic member, officer only) is unchanged. The chip layer does not read `guardian_ic_name_match`; the parentName profile tick keeps its old rule. **Checks panel (officer only):** the name and IC No on the card, each compared with 'their income document' in words (the income document's reads are not in the payload). | Done (server and web). |
| results_slip | **Sprint 5 Phase A (server only, both audiences; see "What Sprint 5 Phase A adds"):** `type` (genuineness chip), `name`, `subjects`, `results` (Subjects / Results `pending` amber after a read, grey before; review r1); a higher result on the SPM slot is ONE red `type` (reason `higher_kind`) + `name`. Year chip `examYear` unchanged. | Done (server and web). |
| higher_results | **Sprint 5 Phase A (server only, both audiences):** `type` (genuineness chip), `name`, `kind` (was `type`), `cgpa`, `results` (only when `grades_status` is set; `pending` amber). A wrong type caps Name, Kind, CGPA and Results red (new; Kind since review r1). Year chip `stpmExamYear` unchanged. | Done (server and web). |
| offer_letter | **Chip S7, both screens (`doc_chips_offer`):** `type` first (genuineness chip; hidden when genuine or likely genuine, suspect amber, `not_offer_letter` red), `name` (match green; partial / uncertain / unreadable amber; mismatch red; pending grey), `ic_no` (match green; unreadable amber; mismatch red; pending amber on a read letter (owner s7a); `not_printed` grey, no reason), `pathway` (student label Course; match / set by offer green; mismatch or switched amber, never red; else grey), `reportingDate` (green when official, the date as the student chip's value; a printed date that is not official is a plain value; blank amber `not_shown`; grey under a red Type). Name and IC red only on mismatch. Unread letter = all grey, pill Unread; an empty check (no name, no IC key) = no status chips (the student's plain copied values stay), pill Unread. Year chip `intakeYear` unchanged. `official` and `switched` retired. | Done on the server and the web (Phase B). |
| str | **Sprint 4 Phase A (owner 2026-11-29), both screens, presenting only (the engine word `str_check.current_status` decides):** `type` first (the genuineness chip; `likely_genuine` / `genuine` hidden; `not_*` red, `final_owed` grey, anything else amber), then Name (`recipient`), IC No (officer `ic_no`, student `icNo`; only when a number was read), Status (`status`) and Year (officer `current`, student `year`); the text is the field name only. Status: current / unconfirmed green; rejected / not_approved / wrong_type red; unreadable amber; stale / future / unknown grey (another year's page claims no approval). Year: current green; unconfirmed / stale / future / unreadable amber (never red); wrong_type / not_approved / rejected / unknown grey. A wrong type (`not_str`) caps Name, IC No and Status red; the Year keeps its own colour; the student sees no values. A real MySTR page with no approval (`wrong_type`, page genuine) gets no Type chip; Name and IC No stay as matched. Officer reason lines `docsDrawer.reason.str*` (one per amber / red chip; under the cap only the Type line). Student actions: Status red add_doc (a payslip or EPF instead), unreadable reupload; Year unreadable reupload, else add_doc (this year's dated page); Name / IC No red fix_entry, amber we_check; Type and capped chips reupload. The student genuineness note on a read STR is replaced by the Type chip. **Checks panel (Sprint 4 Phase B, officer only):** the Name and IC No on the page beside the live family IC cards, the Status word, the Year read and the rule (this year's approval is required); lazy chunk `lib/strPanel.ts`; a red Type chip drops the page reads. TD-809: when the IC No chip is green but the checked member's card does not carry the page's number (the name and the number matched different members, or the panel cannot tell whose number it is), the other members' safe cards are listed after it in both IC rows (only the one carrying the number when exactly one does); a wrong or half-read card is never listed, and with no checked member card it stays Not shown. Dry run (test DB, 12 synthetic STR pages): bands identical, 1 officer pill moves (approved with no date: Verified to Check), 3 student pills move. | Done. |
| salary_slip | **Sprint 3 (owner 2026-11-28), both screens:** `type` (genuineness chip; `likely_genuine` and `genuine` hidden), `name` (match green; check / check_near / check_name / check_one / check_both / close amber; mismatch red; no_ref / not_read grey), ONE `ic_no` (mismatch red, unreadable amber), `date` (within the engine's `_INCOME_DOC_CURRENT_MONTHS` (3) green; older amber "Older than 3 months."; not shown or unreadable amber "Date not shown"; TD-806: a pay period more than one month after the upload month amber, reason `future`, "Pay period is more than a month after the upload date." (no upload stamp: age alone; the engine still counts it current); never red), then `amount` as a plain value (officer: amber under `figure_refused`). A wrong type drops the plain values; Name, IC No and the Date keep their own colour (request #88 Part 1, 2026-12-07: the Type chip alone carries the problem, so a matching Name or IC No stays green). Student actions: Type reupload (on the salary route a `not_salary_slip` Type also points to the "Paid in cash or works informally?" card, request #88); Name red fix_entry, amber we_check; IC No red fix_entry, amber reupload; Date older add_doc, not shown reupload, future we_check (TD-806); Amount amber we_check. **Checks panel (Sprint 3 Phase B, officer only):** the slip's name and IC No beside the name and IC No on the ONE parent IC the engine compared (`_cluster_docs`; 'Not shown' when that card is unknown, unreadable, a wrong card or half read), the pay period with the date rule ('Must be within the last {n} months', n from the engine limit) and the amount; a misread amount shows beside an officer line. A wrong type shows no values. None of these are in the drawer. | Done. |
| epf | **Sprint 3:** `type`, `name`, `ic_no` as for the salary slip; NO Date chip. `contribution` and `statementDate` are plain values (officer: `contribution` amber under `figure_refused`). Known gap 8. **Checks panel (Sprint 3 Phase B, officer only):** the statement's name and IC No beside the name and IC No on the ONE parent IC the engine compared (as for the slip), then the contribution, months averaged, balance, statement date and address as plain values; no date rule (nothing checks the EPF date); a misread contribution shows beside an officer line. A wrong type shows no values. None of these are in the drawer. | Done. |
| birth_certificate | **Chip S6, both screens (`doc_chips_relationship`):** `type` first (genuineness chip; wrong type red, suspect amber), `child`, `mother` (display word first), `father` (grey `no_father` when none is named). Unreadable = every name chip amber; a wrong type caps the three red. Student actions: mismatch fix_entry; check words we_check; unreadable and capped reupload. | Done. |
| guardianship_letter | **Chip S6, both screens:** `guardian`, `ward`, no Type chip (no scorer). Unreadable = both amber. | Done. |
| semester_result | **Sprint 5 Phase B (server only, both audiences; see "What Sprint 5 Phase B adds"):** `name`, `ic_no` (match green, partial amber, mismatch red, no_ref grey with a value read / amber without), `cgpa` as a plain value when not blank. No Type chip. | Done (server and web). |
| school_leaving_cert | **Sprint 5 Phase B (server only, both audiences):** `type` (red only on a wrong type, behind `SCHOOL_LEAVING_TYPE_CHIP`), `school`, `name`, `ic_no` (as for the semester; capped red under a red Type), `behaviour` (good / concern / bad; capped red under a red Type since review r1). | Done (server and web). |
| income_support_doc | **Sprint 3 (officer only):** `evidence` (green when read, amber when unread), `amount` as a plain value. The student screen is unchanged (Known gap 9). **Checks panel (Sprint 3 Phase B, officer only):** the name on the document and the amount only; no IC numbers (the engine compares none), no date rule, no misread line. None of these are in the drawer. | Done (officer; the student screen draws the served soft chips, Finish 5). |
| water_bill / electricity_bill | **Sprint 2 (owner 2026-11-28), both screens:** `type` (the genuineness chip), `name` (green = the holder is family, grey = no name on the bill; grey = `unrelated`, "In another person's name", information only, no student action, never a Problem; owner ruling 17 Dec 2026, request #1219, TD-1458), `address` (found green, mismatch red, unconfirmed / unreadable / not_found amber), ONE `date` (current green, ageing amber, stale red, unknown amber), then `amount` as a plain value (`monthly_bill`). A wrong type caps name / address / date red and drops the amount. Reasonable and Outstanding are no longer chips; their values show in the opened document's Checks panel only. Student actions: Type and capped chips reupload; Name none (grey, information only; red only when capped by a wrong type, then reupload); Address red fix_entry, amber we_check; Date red / ageing add_doc, unknown reupload. | Type, Name, Address, Date; the amount as a plain value. |
| photo and other types | The genuineness chip only, if there is a signal. | Type only. |

## What chip S6 adds (Relationship, birth certificate and guardianship letter, both screens)

Part 1 (server): one rule in `apps/scholarship/doc_chips_relationship.py` serves both audiences. Part 2 (web): the fallback `lib/relationshipChips.ts` mirrors it (the parity fixture checks both), the student checklists draw the chips with an action line, the officer gets reason words (`reason.rel*`, shared `acad*` for unreadable, capped and suspect) and a Checks panel block (`lib/relationshipChecks.ts`: each name read off the document with what it was compared with: Mother and Guardian with the IC uploaded for them, Child with the student's name and IC number, Ward with the student's name, Father with the student's name; the document row and the compared-with row always draw, "Not shown" when blank; a red Type drops the document reads). Names show in the panel only, never in the drawer row. Known costs: the student now sees Father (grey when none is named); a wrong type that also read nothing is all red; the student keeps the value (name and IC number) beside the chip, but the old status words are gone for the chip plus one action line.

## What chip S7 adds (offer letter, both screens; Phase A server)

One rule in `apps/scholarship/doc_chips_offer.py` serves both audiences; `doc_chips._offer_letter` and the student offer checklist hand off to it. It reads the serializer output only (`pathway_check`, `authenticity`) and imports no engine. Owner answers (all (a), 1 Dec 2026), each in its own named rule with its own tests:

- **Q1** (`Q1_TYPE_RED_GREYS` / `Q1_TYPE_RED_CAPS`): under a red Type, Name and IC No keep their own colours and Pathway goes grey.
- **Q2** (`Q2_SWITCHED_AS_PATHWAY`): a course switch folds into an amber Pathway chip, reason `switched`; no separate Switched chip. A mismatch keeps its own reason. The Checks panel shows from -> to (web Phase B).
- **Q3** (`Q3_GREEN_WHEN_OFFICIAL`): Reporting date green only when `reporting_official` is exactly true, else the plain date. A blank date on a read letter is amber, reason `not_shown` (never `not_printed`).

Name and IC No are red only on `mismatch` (`NAME_IC_RED`, a fixed copy of `verdict_ladder._OFFER_CHIP_RED`; a test compares the two). Student actions: Type red reupload, amber add_doc; Name red fix_entry, partial / uncertain we_check, unreadable reupload; IC red fix_entry, unreadable or pending (owner s7a) we_check; Course mismatch / switched we_check; Reporting date not shown we_check. Officer reason keys: `type.not_offer_letter`, `type.suspect`, `name.mismatch`, `name.partial`, `name.uncertain`, `name.unreadable`, `ic_no.mismatch`, `ic_no.unreadable`, `ic_no.pending` (owner s7a; web word `offerIcNoProfile`), `pathway.mismatch`, `pathway.switched`, `reportingDate.not_shown`. The student's offerSuspect / offerNotOffer note gives way to a Type chip that shows; the sample-copy note stays. Student labels move to `scholarship.docs.offerCheck.*` (type, name, icNo, course, reportingDate, programme, institution, issuer, date, address; switched only under Q2 (b)).

Review round 1 (server): under a red Type the Reporting date status chip goes grey too (`reportingDate` joins `Q1_TYPE_RED_GREYS`; a blank date no longer asks the student for a date beside the Type chip's reupload; a plain date stays a plain value). A check with no `name` key and no `ic` key (an empty `{}`) has read nothing: no STATUS chips (only a Type chip that has spoken), pill Unread, on both screens; the student screen still shows the plain values copied off the letter (review r2 nit 3). The green (official) Reporting date carries the date read as the student chip's `value` (the officer's fact chip keeps the standard shape, no value); under a red Type the greyed student date chip keeps that value too (review r2 nit 1).

**Owner decision s7a (review r1 finding 1): owner chose (a), 2 Dec.** On a read letter (Name not `pending`) an IC `pending` (the profile has no IC to compare) is amber, reason `pending` (officer word `offerIcNoProfile`), student action we_check, so the pill reads Check on both screens; it keeps its amber under a red Type. Unchanged: `not_printed` grey with no reason; Name and IC both `pending` (unread) all grey, pill Unread; IC `unreadable` amber; Name `pending` alone grey. Pinned by `OfferOwnerS7aPendingTests`. Owner phone check: an offer letter on a profile with no IC on file shows an amber IC No and the pill Check.

Known costs: likely genuine no longer shows an amber Official chip (the officer pill can move Check -> Verified); an unread letter now reads Unread (it read Check); `pathway_set_by_offer` and `reporting_official` count only when exactly true. Owed: web Phase B (fallback, student chips, reason words, Checks panel, words in en / ms / ta, Guide and FAQ); the parity fixture already carries the new offer cases, so the web parity tests fail on them until Phase B lands.

## Odd findings in today's code (copied as they are; not fixed in Sprint 0)

1. **CLOSED in Sprint 4:** STR Status 'unreadable' was amber but STR Current 'unreadable' grey. Both are amber now (Status and Year).
2. **CLOSED in Sprint 5 Phase B (server):** semester 'partial' was green and 'not_found' / no_ref red (owner rule of 2026-07-05). Now partial is amber, mismatch red, and no_ref grey (a value read) or amber (nothing read).
3. **CLOSED in Doc 7:** parent IC Name and IC No came only from `readable` (green when read, red when not) and never compared anything. They now compare the card with the income proof (match green, mismatch red, nothing to compare grey, not readable amber). The red is not seen today: `income_ic_display` sends only match / no_ref (mismatch only with a wrong card, which is amber), so a real disagreement is grey on the IC and red on the income document.
4. **CLOSED in Sprint 5 (server):** officer higher-results Type was red on any word but 'match'. The chip is now `kind`: match green, different / spm red, anything else grey (nothing the engine can tell).
5. **CLOSED in Sprint 5 (server):** the higher-results chips are now capped by a wrong type (Name, Kind, CGPA, Results; `doc_chips_academic.HIGHER_CAPPED`, Kind added in review r1).
6. **The pill has no Problem state**: red and amber both give `check`.
7. **Salary slip / EPF Amount on the student payload ignores `figure_refused`** (see above). Kept on purpose in Sprint 3: the officer sees it amber; the student sees the plain value.

## Case 1048 (chip side only; TD-778 still open)

`close` is not served today (`SHOW_CLOSE` is False); the name-matching fix is TD-778, owned by the reading track, not chip work.

`declaration_name.SHOW_CLOSE` stays `False`, and the chip modules never import `soften` / `near_miss` / `SHOW_CLOSE` (`test_declaration_name_close`, NoDecisionCallerTests fence). Sprint 3 only draws a served `close` name status amber ("Name is a near match. Check it by eye."), on both screens and in the web fallback (`factStatus`, `documentPill`). Whether `close` is ever served stays the engine's call.

**TD-802 (2026-12-01):** `close` is a reviewer-only hint. The student serializer (`ApplicantDocumentSerializer.get_income_proof_check`) maps a shown `close` to the plain `mismatch` through `link_display.for_student`, so the student payload (and the student chips built from it) never carries `close`, even with `SHOW_CLOSE` on. The officer serializer keeps it. `test_doc_chips_td802_student_close` pins both.

## Closed in Sprint 1: officer words on the student payload

Sprint 0 noted that the student payload carried the officer's chip words (`wrongType`, `genuine`, `relationship`, `wrong_card`). Closed by the audience split: the student payload now serves only the student's chips, which carry exactly the words today's student screen already shows. `test_the_student_payload_carries_no_officer_chip_word` pins it.

Closed in the round 1 fixes: the officer's Re-run response (`views_admin/profiles.py`) now answers with `AdminApplicantDocumentSerializer`, so it serves officer chips (and the two officer-only fields, at no extra query). The web discards that body and refetches the case, so nothing on screen changes. Still open: the sponsor and upload-read payloads take the student audience; phase 1b should decide.

## Chip-words catalog (Sprint 9 Phase A)

`apps/scholarship/tests/fixtures/chip_words.json` lists every chip key, state, reason word, student action, pill and student label the server can emit, grouped per document family (identity card, parent IC, offer letter, STR, income proof, supporting document, utility bill, relationship, academic, genuineness, year). It is GENERATED by `apps/scholarship/eval/chip_words_catalog.py` from the real tables in `doc_chips*.py` (plus a few literals listed in the generator with the rule they come from); never hand-edit it. It exists so a new server word cannot reach a screen without a translation once the web drops its fallback rules.

- Regenerate (from `halatuju_api`): `python -m apps.scholarship.eval.chip_words_catalog`, then review the diff: each new word needs a web translation.
- What the guard covers (`tests/test_chip_words_catalog.py`), three layers:
  1. Tables: `CatalogDriftTests` fails with the regenerate command when the code's tables (the tone tables, `STATES`, `STUDENT_ACTIONS`, `PILLS`, the key maps) and the file disagree.
  2. AST literals: `EveryLiteralChipWordIsInTheCatalogTests` parses `doc_chips.py`, `doc_chips_student.py`, `doc_chips_academic.py`, `doc_chips_relationship.py` (and `doc_chips_offer.py` when it exists) and checks, by role, every string literal handed to the chip builders (key, status, reason, kind, state, student action, label tail, the check words of the tone tables, the `*_ACTION` tables) is in the catalog. A new literal reason inside any chip function turns it red even if no fixture produces it. A short commented allowlist (`NOT_CHIP_WORDS`) holds literals that are not chip words, and a test fails if an allowlist entry goes dead.
  3. Parity membership: `ParityChipsAreInTheCatalogTests` runs both chip modules over the parity fixture and checks every key, state, status, kind, student action, reason, label and pill is in the catalog (a fixture document type with no catalog family fails). `EverySerializerAlwaysServesChipsTests` pins `chips` + `chip_pill` on both serializers, including the fallback.
- Known gaps (not covered by the AST layer, so a new word of these kinds is only caught if the generator's tables or the parity fixture reach it): words BUILT at run time, namely the `not_<doc type>` reasons, the `assist.<verdict>`, `icCheck.<word>` label tails (the web keys `pathwayCheck.status.*` and their test `pathwayStatusLabels.test.ts` were removed in Finish 5: nothing drew them), a reason that is `str(some value)`, and any word an engine serves (`authenticity.status`, the check words, the student verdicts). For those the generator reads the real tables where they exist and lists the rest by hand with the rule they come from. So the guard is strong for literals and tables, not a proof against every run-time word.
- Regenerate after any change that adds a chip word (chip-fu, the offer letter work, TD-814).

## Next step

Phase 1b: move the student screen onto the served chips (drawn from `label` / `state` / `kind`), with no visible change, then move the officer drawer onto `doc_chips`.

## Sprint 9 B1: officer fallback removed

The officer drawer draws only the served `chips` and `chip_pill`; the old client-side rules (`documentPill`, `incomePlainChips`, the drawer's year and amount fallback) are deleted. A document with no served chips shows a grey Unread pill and no chips (owner pick s9b = a; `NO_CHIPS_PILL` in `docChipRow.tsx`). `documentFacts` and `relationshipChips` remain only for the profile ticks (owner pick s9a = a; `lib/fieldVerification.ts`, `cards.tsx`). **Update 4 Dec 2026 (tick switch a):** the profile ticks now read the served officer chips; only the `parentName` tick still uses the old rule helper in `cockpitDocFacts.ts`.

## Request #90 P2b2: the card points read the chips (10 Dec 2026)

Key document `docs/card-points-system.html` (v1.2); lead ruling Q7 a (one source of truth).
- **The v1.1 chips now set the Identity, Academic and Pathway bands.** The verdict (`verdict_ladder`) reads them through ONE adapter, `card_chips`, which calls the v1.1 functions of `doc_chips_identity`, `doc_chips_academic` and `doc_chips_offer` and the serializer's read words; it never builds a storage URL. The chips are therefore no longer display only for these three cards.
- **Served too.** The document serializer adds `card_chips` for the officer audience only: `{track, rows: [{key, status, reason}], missing, waiting}` from the same adapter (`card_chips.served_card_chips`), `null` for a type no card reads. A failure serves `null` and is counted like the other chip fallbacks (document id and error type only). The served rows leave out the card-level Academic Rule not met (judged on the whole card, not one document) and the Pathway course rules (read from the verdict's rule codes); the screens get those from the verdict. The existing `chips` / `chip_pill` are unchanged. **Update 12 Dec 2026:** the next section replaces both points for the results documents.
- **Import fence, lock 6** (`tests/test_doc_chips_import_fence.py`, `AdapterRoadTests`): the only engine file that may import `card_chips` is `verdict_ladder.py`, and only inside a function, so lock 3 (importing an engine never loads a chip module) still holds. `card_chips` itself is an allowed importer of the chip modules; `model_table.py` is allowed to NAME them as strings (so the verdict digest moves when a chip rule that sets a band moves), never to import them.

## Request #90: the Documents panel takes the Academic card's colours (12 Dec 2026)

Results slip and higher results, officer only. The panel's chips take their COLOUR from the served `card_chips` rows (`doc_chips.in_card_colours`, called by the document serializer), so the panel and the Academic card cannot disagree. No colour rule is repeated.
- **Cannot be read** (Results, CGPA): red (was amber). **Typed value differs, the document still meets the rule:** amber (was red). **The document breaks the gift's results rule:** red; `card_chips.scored_rule_broken` reads the verdict's own band and only the documents the card scored. **STPM CGPA we could not work out from her typed grades:** amber (was grey).
- **Not changed:** every other chip, the reason words, the document pill (`chip_pill` is still worked out from the old colours), the student's chips, and the card's IC No row, which has no panel chip.
- The student's chips and the pill keep `slip_rows` / `higher_rows`.

## Request #90 P2f2e: the income documents serve the v1.2 chips (12 Dec 2026)

Key document `docs/card-points-system.html` (v1.2), section "Income".
- **Served.** `card_chips` on the officer payload now also covers the STR, payslip, EPF statement, support document, parent IC, birth certificate and guardianship letter, from the row functions the Income routes read (`card_chips.income_card_input`). The student payload is unchanged.
- **Two more fields per income row.** `note` is true on a green chip that is not a clean match (Probable shows green with a note). `earner` ('mother' / 'father') is on a birth certificate's Relationship row.
- **Unreadable must-have values are red**; a document not read yet is grey, reason `pending` (Waiting).
- **Within limit** is one household line for officers only. It sits on the Income note (`ai_card_notes`, track `within_limit`), never on a document and never on the student's consent page. While the only unread amounts belong to documents still being read, the line waits (grey).
- **Relationship on the earner's IC (P2f2e-3).** A father linked by name only, a brother or a sister shows the Relationship chip on their own IC, when the card scores the link there. Display only: the link is scored once, on its own card entry.
- **Type is shown when genuine (P2f2e-3).** Green, reason `genuine`, or `likely_genuine` with `note`. No genuineness verdict: no Type chip. `pill` (on `card_chips`, income only) follows `pill_for` and ignores that green Type.
- **The officer drawer and its Checks panel draw `card_chips` for these seven types (P2f2e-3)**, plus the plain copied figures (amount, contribution, statement date) from `chips`. The older `chips` stay served: the profile ticks, the chip dry run, the band-shift report and the student rules still read them or their helpers.
