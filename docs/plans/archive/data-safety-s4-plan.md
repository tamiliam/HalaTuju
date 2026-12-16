# Data Safety S4 (trimmed) - trace the writer, make three commands safe

Status: BUILT 11 Dec 2026 on branch `s4-trace` (local only), stacked on S3 head 62e6c3aa4. No migration. Services: api (a one-line web change to the staff timeline).
Owner ruling 11 Dec: no Submit copy, no daily check, no restore, no migration, no Scheduler job. Roadmap: `docs/plans/data-safety-roadmap.md` (F11, F12, F13, F17).

## What was built (paths under `halatuju_api/apps`)

### F17 - one trace row per write
- Store reused: `scholarship/models/activity.py` `StudentActivity` (table `student_activity`), written through `activity.log_event`. New event code `EVENT_RECORD_WRITTEN = 'record_written'` (L39, added to `EVENTS`). The `event` column has no choices, so no migration.
- `scholarship/write_trace.py` (new): `Trace.watch` snapshots columns before a save, `Trace.flush` compares after and writes ONE row, or none when nothing changed. Meta holds `fields` (names), `door`, `source`; body is the same in words. Values never enter. `for_profile` watches every profile column (derived columns too). `log_backfill` serves F11. A failed log write is logged by class and dropped, so a save is never undone by its trace. Reached by `courses` through `scholarship.public.write_trace`.
- Doors: PUT /profile/ (`courses/views/profile.py` L343 start, L385 application copy watch, flush before the response), POST /profile/sync/ (L475 start, L487 flush; source is the sync's own `signin` / `page` / `unmarked`), the story/details save and the application PATCH (`scholarship/services/details.py` L83-L91 watch, L134 flush; both reach `save_application_details`). Field names are `profile.<column>`, `application.<column>` (the roster copy) or `funding_need.<column>`.
- Row is on the student's LATEST application, internal (staff only). A profile with no application has no file and gets no row.
- Admin edit of a student profile: none exists (`PartnerStudentDetailView` is GET and DELETE only; `AdminProfileView.put` edits the admin's own profile), so no `admin` door or source is defined.
- Setup is guarded (review r1): `for_profile`, `Trace.watch` and the details setup (`details._start_trace`, including the FundingNeed lookup) catch any failure, log the exception class and leave an inert trace (`_dead`; `flush` returns None), so a save is never 500ed or cut short by its trace. A row that does not exist yet (first FundingNeed save) is compared against empty values, and blank values (None, empty text, list or dict) count as equal, so only keys with a real value are named.
- Web: `halatuju-web/src/lib/scholarActivity.ts` shows a `record_written` row's own body (server-built from names only). Test in `src/lib/__tests__/scholarActivityMentoring.test.ts`.

### F12 / F13 - preview first, decided cases skipped
- F12 uses `scholarship/family.DECIDED_STATUSES` (recommended, awarded, active, maintenance, closed, rejected, withdrawn, expired), the codebase's existing settled-case set (also what freezes the family copy). Reopened rejections are not special-cased.
- F13 (lead ruling, review r1) skips only the SETTLED statuses: awarded, active, maintenance, closed, rejected, withdrawn, expired (`review_sla.TERMINAL` minus `recommended`, defined in the command with a comment). `recommended` stays targeted because it is still pre-award and the live cron job must keep re-reading its offers.
- `align_institution_to_catalogue`: `--apply` writes; no flag or `--dry-run` previews (alias; wins if both are given). Decided applications are skipped and counted.
- `reextract_offers`: `--apply` runs the paid reads; no flag or `--dry-run` lists targets. Offers on settled applications (not recommended ones) are excluded from the targets. The TD-407 pre-flight only runs with `--apply` (a preview reads nothing). `views/cron.py` passes `--apply` for the `reextract-offers` job so the scheduled behaviour is unchanged except that the live cron job now skips settled cases only (awarded and later), never recommended ones.

### F11
- `backfill_stpm_cgpa` was already preview-by-default. `--apply` now writes one `record_written` row per changed profile on its latest application, meta `changes: {column: {old, new}}` as text (scores, no identifiers). Owner principle 'no history of old values' applies to student edits; the one-off backfill_stpm_cgpa audit keeps old/new scores because there is no restore; one-line change in log_backfill to drop them. Profiles without an application are counted in the output.

## Tests
`scholarship/tests/test_data_safety_s4_trace.py` (events per door, no values, no-op, no application, log failure, setup failure per door, first-save false positives, align command), `test_reextract_offers.py` (preview, settled skipped, recommended kept, apply), `test_backfill_stpm_cgpa.py` (audit row), existing tests updated for `--apply` (`test_reextract_offers_output.py`, `test_td407_reread_guard.py`) and the event pin (`test_student_activity.py`).

## Follow-ups
- A student with no application yet leaves no trace; if wanted, a table-less log line could cover it.
- Writes outside these doors (document-driven name alignment, family roster copy from the application side beyond details) are not traced here.
- Consider moving the reextract cron job to an explicit owner trigger now that preview is the default.
- Trace the apply-submit door (`services/profile_sync.py`, reached via `intake.py`) and the "only SPM" refile (`results_route.py` ~L455).
- Other low-risk doors the reviewer listed: `views/applications.py` pathway copy, identity name align, `profile_claim` nric, confirmation, `referral_links`, quiz `student_signals`, whatsapp, `staff_photo`.
