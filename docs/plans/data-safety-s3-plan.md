# Data Safety S3 — Submitted cases are protected from deletes

Status: BUILT 11 Dec 2026 on branch `s3-delete-guard` (local only), stacked on S2 head b8a86e28a. Owner rulings of
11 Dec built the same day (section "Owner rulings 11 Dec"). Not merged, not live.
Roadmap: `docs/plans/data-safety-roadmap.md` (S3 section; findings F5, F6, F7, F8; owner ruling D3).
No migration. Services: both (review round 1 added the web's recovery from a refused results save; see the end).

## The rule, in one line

Once a case is submitted, no delete or reset may silently take away what it rests on: the student, a compulsory
document, the "verified" mark on her contact details, or the results she applied with.

"Submitted" is S1's test (`profile_sync_rule.applies`): `first_submitted_at` or `profile_completed_at` set, or a
status in `SUBMITTED_STATUSES`.

## Findings and what changed (paths under `halatuju_api/apps`, lines as built)

### F6 — super-admin student delete orphaned submitted cases (High, D3 = refuse)

- **Diagnosis.** `courses/views_admin.py` `PartnerStudentDetailView.delete` called a bare `student.delete()`.
  `ScholarshipApplication.profile` is SET_NULL, so every case lost its student.
- **Change.** A new module, `courses/student_delete_guard.py`:
  - `live_submitted_cases` (L30) finds the student's submitted cases that are still live. A case stops being
    live when it is closed, withdrawn or expired, or rejected and not reopened (`decision_reopened_at` unset).
  - `delete_refusal` (L39) returns `{'error': <message>, 'code': 'student_has_submitted_case'}`.
- `views_admin.py` L480 answers 409 with that refusal before the delete. The message reads: "This student has
  a submitted scholarship case. Close or withdraw the case first, then delete the student."
- The super-only gate (403) is unchanged. No new endpoint was added.
- `views_admin.py` is ledgered at 765 lines. It is now 768, within the +20 allowance.

### F7 — after Submit a compulsory document could be removed (Medium)

- **Diagnosis.** `scholarship/views/documents.py` `DocumentDetailView.delete` hard-deleted the version chain.
  - Two locks already existed: `slip_locked`, and `documents_locked_refusal`, which applies once the interview
    is concluded.
  - The window from Submit to the interview stayed open. A student could remove her IC, and the case was
    quietly un-submitted (`revert_if_profile_incomplete`).
- **Change.** `scholarship/views/document_lock.py`:
  - `COMPULSORY_AFTER_SUBMIT` (L72) holds `ic`, `parent_ic`, `results_slip` and `higher_results`. This is the
    document part of the bar a submitted case is held to.
  - `submitted_case` (L75) reads `SUBMITTED_STATUSES` through the courses facade (`apps.courses.public`
    now has a `profile_sync_rule` module door), so the scholarship -> courses import rule holds.
  - `compulsory_remove_refusal` (L83) answers 409 `compulsory_document_kept` with a message saying the document
    can be replaced but not removed.
- `documents.py` L350 asks it after the existing lock (L347). The existing lock stays the more specific answer.
- Replacing still works: a re-upload soft-supersedes the old row, exactly as before.
- Optional documents can still be removed. Before Submit, everything can be removed as before.
- Offer letters are left out on purpose: the TD-079 tests pin that removing one after Submit re-asks for it
  through a ticket.

### F5 — the "verified" marks reset on a resend of the same value (Medium)

- **Diagnosis.**
  - `courses/views/profile.py`, the `PUT` reset, compared the raw strings. `Ali@Mail.com ` or `012-345 6789`
    against the stored copy counted as a change.
  - The apply write-back (`scholarship/services/profile_sync.py`) reset the phone mark on any write of the
    field.
- **Change.** A new module, `scholarship/contact_change.py` (reached through `scholarship.public`):
  - `email_changed` (L27) compares trimmed, lower-cased addresses.
  - `phone_changed` (L32) compares `normalise_msisdn`, or the digits when the number is unreadable.
- `views/profile.py` L338-345 and `profile_sync.py` L109 / L136 now reset only on a real change.

### F8 — a Matric save wiped STPM results a case rests on (High, eligibility)

- **Diagnosis.** `courses/serializers_profile.py` `_one_higher_qualification` (owner rulings D11/D13) cleared
  the other route's results whenever one higher-qualification form was completed. It had no application lock;
  only the warned switch to SPM had one (`results_switch.apply_spm_switch`, `held_results_locked`).
- **Change.**
  - `_one_higher_qualification` (`serializers_profile.py` L172) now asks
    `results_switch.keep_locked_results` (L156) before either clear.
  - The lock acts only when STORED results of the other route are on file (`_stored`, L148) AND an
    application rests on them (`held_results_locked`, the same test as the SPM switch).
  - A deliberate save (a page save with `sync_source='page'`, or `PUT /profile/`) is refused: 400
    `held_results_locked` on `results_exam_type`, with the SPM switch's message.
  - The sign-in resend and an unmarked old bundle are never 400'd. Instead the write's results completion is
    dropped (`_drop_tertiary_completion`, L140, factored out of `_drop_stale_completion`), so the stored
    results stand and the rest of the sync lands.
  - `LOCKED_CODE` / `LOCKED_MESSAGE` now have one home in `results_switch.py`.
- **Owner rule (11 Dec) kept.** A student who tried STPM or Matric and deliberately switches back still has the
  results cleared, as long as no application rests on them.
  - The warned switch to SPM (`clear_held_results`) works as before. So do the unlocked STPM and third-route
    clears.
  - An ended case (withdrawn, expired, rejected and not reopened) unlocks both.

### The Low "read" sites (S0)

- `scholarship/views_admin/applications.py` L587-597, `AdminRefereeDetailView.delete`: removes a referee row
  behind `_require_app_write`. It does not touch documents, results or status. No change.
- `scholarship/views_admin/requests_delivery.py` L407-440: the org-request attachment delete is locked by
  `org_requests.can_attach` once a quote is accepted. It is not a student case. No change.

## Owner rulings 11 Dec

Built on 11 Dec 2026, after the first S3 build, in two commits. No migration.

### Ruling 1 — the route switch down is open until Submit

- **The rule.** A student may switch down (STPM or Matric to SPM, and the STPM <-> third-route clear), with the
  warning, until Submit. The switch is refused only while a SUBMITTED case is still open.
  - Submitted is S1's test, now with ONE home: `courses/profile_sync_rule.py` `submitted_q` (L140). `applies`
    (L147), the student delete guard and the lock all read it.
  - Withdrawn, expired, and rejected-not-reopened cases never lock. A reopened rejection locks. A closed case
    locks only when it was ever awarded (review round 1, the lead's decision; see below).
  - Moving UP (SPM to STPM or the third route) is not a clear and stays allowed after Submit.
- **Change.** `courses/results_switch.py` `held_results_locked` (L84) filters on `submitted_q()` before the
  ended-status excludes. The same function serves the warned switch (`apply_spm_switch`), the F8 clear
  (`keep_locked_results`, L162) and the `held_results_locked` flag on GET /profile/. The module note says so.
- The web is unchanged in behaviour: it only reads the served flag. One comment in
  `halatuju-web/src/components/onboarding/SpmSwitchDialog.tsx` was brought in line with the rule.
- **Tests.** `courses/tests/test_data_safety_s3_results_lock.py` `TestOwnerRuling11Dec` (L142): a draft (at
  `submitted` and at `shortlisted`) switches, the results clear and the stamp is set; submitted open cases
  (`profile_complete`, `interviewing`, `recommended`) and a sent-back case refuse; withdrawn, expired and rejected
  allow; a reopened rejection refuses; closed refuses when it was ever awarded and switches when it was not (review round 1); the F8 Matric page
  save follows the same rule; moving up after Submit saves. Each test checks the GET /profile/ flag as well.
- **Tests that pinned "a draft locks", now re-pinned:**
  - `scholarship/tests/test_preu_school.py` `TestTheSwitchToSpm`: the five lock tests built their case at
    `submitted` (a draft). They now use `profile_complete`; the assertions are unchanged.
  - `courses/tests/test_data_safety_s3_results_lock.py`: the `_locked` fixture and the ended-case test move from
    `submitted` to `profile_complete`.
  - `courses/tests/test_a35_views_split_pinning.py`
    `test_a_populated_profile_with_a_matching_card_and_an_open_application`: a `submitted` application (a draft)
    now reads `held_results_locked: False`.

### Ruling 2 — a case ever awarded blocks the student delete

- **The rule.** A case that was EVER AWARDED blocks the delete, even when closed. Withdrawn, expired, rejected
  and closed-without-award cases do not. Open submitted cases still block, as built.
- **The award marker.** The code has two signs of an award, and they disagree:
  - `scholarship/closure.py` `ever_awarded_q` (L60): the ONE answer to "how many were awarded" on the gift cards
    and the awards chart. It counts awarded, active or maintenance now, or closed with `active_at`. It leaves out
    an award that fell through before funding (sponsor withdrew, student declined), on purpose.
  - `ScholarshipApplication.awarded_at`: stamped once when a funder commits (`sponsorship/offers.py`,
    `stamp_first`) and never cleared, so it outlives a fallen-through award (`award_revert.revert_to_pool` keeps
    it). `staff_lifecycle._ended_past_the_award` reads it for exactly that reason.
  - As briefed, the guard blocks on EITHER. `active_at` (funded once, never cleared) is read beside them, so a
    funded case that ended any other way (withdrawn) blocks too.
- **Change.** `courses/student_delete_guard.py`:
  - `awarded_cases` (L54) filters on `scholarship/closure.py` `award_ever_made_q` (L74):
    `ever_awarded_q() | awarded_at set | active_at set`. It lives in `closure.py` beside the count's answer,
    because `test_awarded_one_definition.py` allows an `awarded_at__isnull` filter only there; its docstring says
    it is NOT a count. It comes through `apps.scholarship.public` (a new name door; the facade pin lists it),
    imported inside the function, so the courses -> scholarship import rule holds.
  - `delete_refusal` (L61) asks the award first and answers 409 `student_has_awarded_case` with its own message
    (L41): "This student has a scholarship case that was awarded. The case must keep its student, so the
    student cannot be deleted." The old message ("Close or withdraw the case first") would be wrong advice for a
    closed award. A live submitted case still answers `student_has_submitted_case`, unchanged.
- **Tests.** `courses/tests/test_data_safety_s3_delete.py` `TestAnAwardedCaseBlocks` (L82): closed after funding
  blocks; closed straight from `awarded` (never active, so outside `ever_awarded_q`) blocks on `awarded_at`;
  awarded or funded then withdrawn blocks; a fallen-through award later rejected blocks; a live award answers
  with the award message; a closed case without an award (closed at Submitted or Recommended, TD-488) is deleted.
  The older "closed lets it through" test now uses a pre-award close, and adds expired.

## Tests (all new tests use the factory)

| File | Tests | What it pins |
|---|---|---|
| `courses/tests/test_data_safety_s3_delete.py` | 7 | Delete refused (409, message) and the case keeps its student. Later stages, sent-back and reopened-rejected cases refuse too. Closed, withdrawn and rejected cases let it through; a never-submitted student is deleted; a non-super admin gets 403. |
| `scholarship/tests/test_data_safety_s3_documents.py` | 7 | IC, parent IC, results slip and higher results refused after Submit. Optional photo removed. IC removable before Submit. Sent-back case protected. The awarded-stage lock answers first. Replace after Submit gives 201 and supersedes. |
| `courses/tests/test_data_safety_s3_contact.py` | 10 | Unit compare. PUT with the same email or phone (spelt differently) keeps "verified"; a different value resets it. Same for the apply write-back. |
| `courses/tests/test_data_safety_s3_results_lock.py` | 11 | A locked Matric page save or PUT gives 400 and keeps the STPM results. An unmarked or sign-in resend keeps them quietly. The same holds the other way (STPM over third route). Saving her own route again is not refused. An unlocked switch clears both ways, and so does a withdrawn case. The warned switch to SPM still clears when unlocked and is still refused when locked. |

- Two older tests pinned the old un-submit-on-remove behaviour and now pin the refusal:
  - `test_phase_c.py`: `test_deleting_compulsory_doc_after_submit_is_refused_via_api`.
  - `test_td079_resolution_reads_and_deletes.py`: `test_an_ic_cannot_be_removed_after_submit`.
- `test_documents_stage_lock.py`: the two "delete allowed" tests (interviewing; reopened decision) now remove an
  optional photo, since an IC is kept after Submit. The stage lock they pin is unchanged.
- Facade pins: `contact_change` added to `test_scholarship_public_facade.py`; `profile_sync_rule` and S2's
  `blank_guard` added to the module doors in `test_courses_public_facade.py`. The `blank_guard` pin was missing
  on the S2 head, so that test failed there too.
- Five of the F8 tests fail with the serializer change reverted. The sign-in case was already kept by S1's
  fill-only filter; the unmarked case was not.

## Follow-ups (not built)

1. **Web.** The new refusals reach the student as the existing translated generic errors
   (`scholarship.docs.deleteError`; the page's save error). A served per-document `removable` flag, a hidden
   Remove button with a translated "replace instead" note, and a third-route page that states the lock up front
   would be clearer. Each needs ms/ta words.
2. **Admin message.** The admin delete page shows the server's English `error`, as it does for every other
   error there. It is not translated.
3. **Income documents** (STR, salary slip, EPF, income support) are not in the compulsory set. Which of them a
   case rests on is the route engine's per-member answer, so the owner should rule before they are added.
4. **The third route has no warning dialog.** Only the switch to SPM has one (`SpmSwitchDialog`). The
   STPM <-> Matric clear runs silently when unlocked, as before.

## Doubts for the owner

- **Settled 11 Dec 2026** (see "Owner rulings 11 Dec"): the switch down works until Submit, and a closed case
  blocks the delete only when it was awarded.
- **A draft whose verdict is already computed.** An application at `submitted` or `shortlisted` has been scored by
  the engine on the results it carried, but it is not "submitted" by S1's test, so it no longer locks the switch.
  This follows the ruling. Review round 1 (finding 5): the switch now leaves the reviewer a
  `results_change_notes` entry on that application. (An earlier line here said "the application keeps its own
  intake copy of the results"; that was wrong: the verdict reads the profile, so the note is the record.)
- **A reopened rejection that was never submitted** (rejected at intake, before Submit) does not lock: the lock
  asks for a submitted case first. A reopened rejection after Submit locks, as ruled.
- **A fallen-through award blocks the delete for good.** Its `awarded_at` stays, so even after it is rejected or
  closed the student cannot be deleted. This is the "block on either sign" choice; it fails closed.

## Review round 1 (11 Dec 2026)

Fixes for the adversarial reviewer's findings. Paths under `halatuju_api/apps` unless named. No migration.
Services: both (the web recovers a refused results save).

1. **HIGH: a blank cleared locked results.** Verified: `{'stpm_grades': {}, 'stpm_cgpa': None}` on PUT or a
   page sync wiped the STPM results of a submitted case (`keep_locked_results` ran only from the
   one-higher-qualification clear). Fix: `courses/results_switch.py` `keep_locked_on_blank` (L214), called in
   `serializers_profile.py` `validate` right after the switch. While `held_results_locked` holds, a blank for a
   stored `stpm_grades`, `stpm_cgpa`, `stpm_koko`, `higher_cgpa`, `higher_koko` or `higher_institution_type` is
   dropped quietly, on every source. A non-empty map passes, so removing one wrong subject (S2's per-subject
   marker) still saves; the deliberate switch is still refused with 400 `held_results_locked`. The query runs
   only when such a blank is sent. (The unmarked sync was already kept by S1/S2's rules; PUT and the page sync
   were not.)
2. **HIGH: the spm-only door went round the lock.** Verified. Fix: `scholarship/views_results.py`
   `_refuse_after_submit` (L35) asks `results_switch.held_results_locked(app.profile)` (person level, through
   the courses door) for spm-only and both refiles; a case with no profile falls back to
   `results_route.submitted`. The answer stays 409 `application_submitted` (the body the web already gets).
3. **MEDIUM: Django admin could delete a protected student.** Verified. Fix:
   `courses/student_delete_guard.py` `StudentDeleteRefused` (L83, a `ProtectedError`), a `pre_delete` receiver
   (L92) hooked in `CoursesConfig.ready` (`connect`, L98). It raises inside the delete's own transaction, so the
   check and the delete are one unit. `courses/admin.py` `get_deleted_objects` (L77) lists a protected student as
   PROTECTED, so the delete page and the bulk action refuse with the guard's message. The API view still answers
   its 409 body first. The full suite found no legitimate path that deletes a protected student (test teardown
   rolls back; there is no student self-erasure path).
4. **MEDIUM: the web dropped the F8 400 and the whole save.** Verified. Fix: `halatuju-web/src/lib/resultsSync.ts`
   `syncProfileSafely` (L141-145): a 400 on `results_exam_type` strips the save's completion and both higher
   routes' results (`HELD_ROUTE_FIELDS`, L124) and resends the rest. `onboarding/profile/page.tsx` (L227, L236)
   reads the marker gone, puts the browser back on the held results and shows `onboarding.switchSpmLocked`.
   Jest: `src/lib/preuSprint.test.ts`.
5. **MEDIUM: a switch with no record for the reviewer.** Verified. Fix: the serializer keeps a
   `results_switch_note` (`results_switch.switch_note` L127, `route_clear_note` L134); the PUT and sync views
   (`courses/views/profile.py` `_note_results_switch`, L25) hand it after the save to the scholarship door
   `note_profile_switch` (`scholarship/results_route.py` L472, through `scholarship.public`). It writes the
   spm-only door's note on every application at `submitted` / `shortlisted` that is not Submitted: kind
   `only_spm` for the switch to SPM, `switched_route` for the STPM <-> third-route clear. No new
   courses -> scholarship import (the view's existing door).
6. **LOW: closed cases.** The lead's decision: a closed case locks only when it was ever awarded.
   `results_switch.locking_q` (L86) = `profile_sync_rule.open_submitted_q` (L154: submitted, less closed,
   withdrawn, expired and rejected-not-reopened) OR (closed AND `student_delete_guard.awarded_q`, L59). The
   "closed is in SUBMITTED_STATUSES" contradiction is gone: a closed case is decided by the award alone.
   `test_a_closed_case_refuses` now pins closed-and-awarded refuses, closed-without-award switches.
7. **LOW: one home for "submitted".** `results_route.submitted` (L273) and `document_lock.submitted_case` (L75)
   no longer keep their own copies: the first filters on `submitted_q`, the second asks
   `results_switch.case_locked` (L94). The delete guard reads `open_submitted_q`.
8. **LOW: compulsory documents on ended cases.** Fixed through 7: an ended, unawarded case (withdrawn, expired,
   rejected not reopened, closed without award) releases its compulsory documents.
9. **Docs.** This section, the CHANGELOG S3 entry and `docs/decisions.md`.

Tests: `courses/tests/test_data_safety_s3_review1.py` (18 tests): blanks on PUT, page and unmarked sync for STPM
and Matric holders, a one-subject removal, the four spm-only cases and the refiles, the model and admin delete
paths, the reviewer notes, the document release. Re-pinned: `test_data_safety_s3_results_lock.py`
(`test_a_closed_case_refuses`, the F8 page-save subtests), `test_preu_school.py`
(`test_a_closed_application_still_locks`), the two facade pins, and `scholarship/tests/test_parent_call.py`
`test_the_trail_survives_the_students_account_deletion` (its case was awarded, which the guard now refuses; it
now deletes a student whose case was rejected). `results_route.py` is one of the verdict engine's files, so its
new digest is recorded as `also_ok` under 2026-12-10.1 in `model_versions/verdict_engine.json`: neither change is
on the verdict path (the engine reads only `refiled_higher` notes).

### Follow-ups added in review round 1

5. **A fallen-through award blocks the delete permanently.** Its `awarded_at` stays, and there is no in-app
   release, so a PDPA erasure request for such a student would need a manual route. For the owner.
6. **Awards before migration 0094 (July 2026) carry no `awarded_at` / `active_at` stamps.** A closed award that
   old is seen only through `ever_awarded_q`'s status arms, so it may neither block the delete nor lock the
   switch. To check read-only on live before landing (counts only).
7. **The wrong-member IC tag** (an IC filed under the wrong family member) cannot be removed after Submit, and
   **the replace limit** may leave a student with no way to swap a compulsory document. Both stay open.
8. **The cockpit draws no line for a `switched_route` note** (`resultsChangeKey` returns null). It needs a
   line and ms/ta words.

### Pending before landing

- The read-only live check in follow-up 6.
- The owner's phone check (see the last commit's trailer).

