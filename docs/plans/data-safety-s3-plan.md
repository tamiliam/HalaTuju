# Data Safety S3 — Submitted cases are protected from deletes

Status: BUILT 11 Dec 2026 on branch `s3-delete-guard` (local only), stacked on S2 head b8a86e28a. Not merged, not live.
Roadmap: `docs/plans/data-safety-roadmap.md` (S3 section; findings F5, F6, F7, F8; owner ruling D3).
No migration. Services: api (the web is unchanged; see Follow-ups).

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

- **The deliberate-switch rule.** The warned switch to SPM was already refused while an application rests on
  the results (pre-U sprint). S3 keeps that, and gives the STPM <-> Matric clear the same lock. If the owner's
  11 Dec rule means a warned switch must work even WITH an application in play, that conflicts with the pre-U
  lock and needs a ruling.
- **Rejected cases.** A rejected case that has not been reopened does not block the student delete (D3 says
  "close or withdraw"; a rejection is final). `held_results_locked` makes the same call for results. A closed
  case also lets the delete through, but `held_results_locked` treats a closed case as locked (it may have been
  awarded).
