# HalaTuju — Data Safety Roadmap (no silent overwrites)

Status: APPROVED by the owner 28 Nov 2026 ("approve, all A"): D1 = A, D2 = A, D3 = A, D4 = A.
Owner of the roadmap: HalaTuju lead. Builder: the laptop session "Wipe Guard" (owner, 10 Dec 2026), on `side/laptop`.
Base: origin/main at the time each sprint starts. The builder commits this file to docs/plans/ in S0.

## Why

Two silent wipes reached live data, each fixed one field at a time:
- School name (26 Nov): a blank from the apply payload overwrote the stored school.
- Interest quiz (#81, 27 Nov): the sign-in sync sent a stale `{}` from the browser and the server stored
  it. Case 513 lost its quiz for good and got stuck at the QC hand-off.

A read-only audit on 28 Nov (origin/main f5fc303fc) found the same class in more places. Nothing in the
live DB proves another wipe yet, but stale (non-blank) overwrites cannot be seen in the DB at all.

## The rule we are building (one sentence)

**A save that the student or staff did not mean to make must never replace or delete saved data; a
save they did mean to make must still work.**

Three mechanisms, used everywhere:
1. **Fill, don't replace (sync).** The sign-in sync may FILL an empty server field. It never replaces a
   saved value.
2. **Blank never overwrites.** A blank / empty / null value in a normal save never replaces a saved
   non-blank value (the school-guard pattern, made one shared helper). Clearing a field on purpose needs
   its own explicit action, where clearing is allowed at all.
3. **Detect and keep a copy.** At Submit, keep a copy of the inputs that were checked. A daily read-only
   check flags any submitted case where a part that passed at Submit now reads empty.

## Audit findings this roadmap covers

| # | Finding | Severity | Sprint |
|---|---|---|---|
| F1 | Sign-in sync (`AuthGateModal.tsx` syncLocalStorageToBackend ~L138-195 -> `POST /profile/sync/` -> `ProfileUpdateSerializer`, `apps/courses/serializers.py` L310+) resends the browser's grades, STPM grades/CGPA/koko, MUET, CoQ, streams, electives, SPM prereq/electives/stream, gender, nationality, bumiputera, state, colourblind, disability, name, referral source. The server stores them with no after-submit guard. A stale browser can replace grades after Submit (eligibility, merit). | High | S1 |
| F2 | Story/details PATCH (`serializers/application.py` L136+, `services/details.py` L31-80, `views/applications.py` L180) writes blanks over saved story, family roster, income fields and address. | Medium | S2 |
| F3 | Profile PUT copies the profile's family roster (`family.py` copy_family_roster L131) and pathway fields (pathway_certainty, uncertainty_note, pathways_considered, uncertainty_reasons) into the open application, blanks included, up to and including interviewing/interviewed. Reverse copy in `details.py` L66-72 has the same gap. | Medium | S2 |
| F4 | Funding need: `FundingNeed.objects.update_or_create(defaults=...)` (`details.py` L73-74) can blank categories / programme_months. | Medium | S2 |
| F5 | Contact email/phone resend resets the verified flags (`views/profile.py` L275-281) even when the value is the same. Household income/size, address and name (IC lock off) have no blank guard on `PUT /profile/`. | Medium | S2 (blank guard) + S3 (verified flags) |
| F6 | Super-admin student delete (`views_admin.py` L483) orphans submitted applications (`profile` is SET_NULL). No check for a submitted / awarded case. | High (rare, deliberate) | S3 |
| F7 | Document Remove (`views/documents.py` L371) hard-deletes the version chain; after Submit a student can remove a compulsory IC / parent IC. | Medium | S3 |
| F8 | #1031 (found 28 Nov by Temporary work; owner put it here 28 Nov): the STPM -> Matric switch is not locked. A Matric save wipes the saved STPM results, even when an application rests on them. | High (eligibility) | S3 |
| F9 | #1031 part 2: the STPM stream is kept only in the browser, so the STPM page opens half empty after sign-in. The server must store the stream. | Medium | S2 |
| — | Not yet audited (28 Nov): `/profile` page PUT payload; consent withdrawal; live-writing commands; other deletes; case 458 activity trail. Closed by S0 (10 Dec), below. | — | S0 |

## S0 results (10 Dec, read-only, code at main 3a8f3465e; recheck changed files at the freeze sha)

Recheck of F1-F9 (paths under `halatuju_api/apps` unless web):

| # | Status at 3a8f3465e | Where now |
|---|---|---|
| F1 | Still open | web `AuthGateModal.tsx` L140-199 sends grades, streams/electives, SPM prereq, STPM grades/CGPA/koko, MUET, demographics, CoQ, signals. `courses/views/profile.py` ProfileSyncView (~L365) guards only quiz signals, held results, school, name-if-saved, family lists. Web guards results fields only (`resultsSync.ts` L68). |
| F2 | Still open | `scholarship/services/details.py` L34-89 sets every sent field, no blank guard; view `views/applications.py` L176-199. |
| F3 | Partly fixed | `family.py` copy_family_roster L136 / copy_pathway L219 still copy blanks field by field. Since 7 Dec `family_emptied_error` (L444) refuses only when the WHOLE filled roster is emptied on a submitted case. |
| F4 | Still open | `details.py` L66-72 reverse copy; FundingNeed update_or_create L84. |
| F5 | Partly fixed | Verified flags now reset only on a real change (value compare, since 10 Nov). Blank guard for contact / household / address still open. Name guarded by the IC lock. |
| F6 | Still open | `courses/views_admin.py` L479 bare `student.delete()`; application.profile SET_NULL (`scholarship/models/applications.py` L68). |
| F7 | Partly fixed | `views/documents.py` L371 hard delete. New locks: slip_locked, documents_locked_refusal once the interview is concluded. Submit -> interview-concluded window still open (compulsory IC removable). |
| F8 | Partly fixed | SPM switch locked (`results_switch.py` L62). Third-route form `courses/serializers_profile.py` L166-179 (_one_higher_qualification) still clears stpm_grades / CGPA / koko with no application lock. |
| F9 | Still open | No stream field on the server; web keeps it in localStorage only (`lib/storage.ts` L73). |

New findings:

| # | Finding | Severity | Sprint |
|---|---|---|---|
| F10 | `PUT /profile/` (`courses/views/profile.py` ~L274-351) copies roster + pathway into the latest undecided application (profile_complete, interviewing, interviewed included) and never calls `revert_if_profile_incomplete`. One blank field among filled ones passes `family_emptied_error`, so a "complete" case keeps a hole. Fits case 458. | High | S2 |
| F16 | The `/profile` page (web `useProfileEditor.ts` ~L100-160) sends the FULL payload on every section save, from page-load state: identity, contact, household, address, school, full roster, all pathway fields. A stale tab resends old or blank values and F10 copies them on. | High | S2 |
| F11 | `backfill_stpm_cgpa --apply` rewrites koko/CGPA on all STPM profiles via `.update()`, no audit row. Preview by default, no cron. | High (if run) | S4 |
| F12 | `align_institution_to_catalogue` WRITES by default (`--dry-run` to preview) and rewrites chosen institution on all applications, decided ones included. No cron. | High (if run) | S4 |
| F13 | `reextract_offers` writes by default, no decided-case guard, billable. | Medium | S4 |
| F14 | `align_profile_names_to_ic` overwrites name with IC name. Preview default, audited. | Medium | S4 |
| F15 | `refresh_sponsor_profiles` regenerates sponsor text for decided students (keeps edited text). | Medium | S4 |
| F17 | No field-level audit trail: `student_activity` (keyed by application) has no event for profile edits, details saves, roster copies or document removals. A wiped field cannot be traced to its writer. | Medium | S4 |
| — | Consent withdrawal: only promotional consent can be withdrawn (sets inactive; no data deleted, no status change). | Low | — |
| — | Deletes in `outcomes.py` L139, `saved_courses.py` L97, `views_staff.py` L192: own rows / team accounts only. Still to read closely: `views_admin/applications.py` L595, `requests_delivery.py` L429. | Low | S3 (read) |

Case 458 (live, read-only, ids/timestamps only): Submit 25 Nov 03:51 UTC; profile last written 27 Nov 03:26 UTC (after Submit); mother's job blank, father's filled; no student_activity rows at all; staff_activity shows only assign / interview / verdict / QC (1-8 Dec). The 27 Nov writer cannot be named (F17). Case is now decided (rejected).

Scope changes: S2 adds F10 (revert or refuse on a hole for profile_complete cases), F16 (send only the changed section) and the per-field blank guard in copy_family_roster / copy_pathway. S3 adds the F8 lock in _one_higher_qualification and the remaining F7 window. S4 adds F17 (one student_activity event with field names per profile/details write) and makes F12/F13 preview-first and skip decided cases; F11 gets an audit row.

## Sprints

### S0 — Finish the audit (read-only). Complexity: low. Model: Sonnet.
- Goal: close the "not yet audited" list, so S1-S4 scopes are final.
- Scope: read only. No code change, no live writes. Live DB: SELECT counts/IDs only, no personal data.
  Case 458: read the admin activity log for writes after its Submit (25 Nov).
- Done when: a findings table in the same shape as above for every item on the list; S2-S4 scopes updated;
  any new High finding raised to the lead at once.

### S1 — Sign-in sync: fill, don't replace. Complexity: high. Model: Opus build + Opus adversarial review.
- Goal: the sign-in sync can no longer change saved data. It can only fill fields the server has empty.
- Scope (about 8-12 files):
  - Server: `POST /profile/sync/` gets its own write rule (one small module, e.g. `apps/courses/profile_sync_rule.py`):
    for every synced field, keep the saved value when one exists; fill only when the server field is empty.
    `PUT /profile/` (a deliberate save from a form) keeps today's behaviour. Keep the existing guards
    (`quiz_signals.keep_saved`, school, `signInResultsFields`, `_never_demote_held_results`).
  - Count refused writes in one log line per sync (field names only, no values) so we can see how often it fires.
  - Web: no change needed for safety (the server decides). Optional: stop sending fields the browser did not
    change on this device (decision D1).
- Tests: every synced field — saved value kept against a different value, a blank, a stale copy; empty
  server field filled; PUT unchanged; a guard test that lists every field the web sync sends and fails if a
  new one is added without a rule.
- Proof of no harm: a read-only dry run on live counts — how many profiles would be filled vs refused on a
  typical sign-in is NOT measurable offline, so the proof is the test matrix + the log line after release.
- Phone check: sign in on a second browser that holds an older grade; the saved grades on the profile stay.
- Trailers: Migration: none. Services: api (web too if D1 = A).

### S2 — Blank never overwrites, for application and profile saves. Complexity: medium-high. Model: Opus build (income and family feed eligibility) + adversarial review.
- **Owner decision 10 Dec 2026, 21:15 MYT ("F10 A", typed in the lead's session):** F10 and F16 are NOT a
  freeze-time fix. They go FIRST in S2, after the monthly audit. S2 order: F10, then F16, then the per-field
  blank guard and the rest below. No build work on F10 / F16 before the freeze ends.
- Goal: one shared helper `keep_unless_blank(saved, incoming)` used by every normal save the audit found.
- Scope (about 10-15 files): story/details save (F2), address, funding need (F4), family roster copy in both
  directions (F3), pathway copy fields (F3), profile PUT household/contact/name fields (F5), and the STPM
  stream stored on the server (F9). The school guard
  moves onto the same helper (no behaviour change).
- Deliberate clearing: only where the form really lets the student clear an optional field, via an explicit
  "clear" flag in the payload (decision D2). Required fields after Submit cannot be cleared.
- Tests: per field, blank over saved is refused; a real new value wins; explicit clear works only where allowed;
  regression test for the school guard; one test per copy direction.
- Proof of no harm: read-only replay over all submitted cases: completeness and verdict inputs unchanged
  (the helper only refuses writes, so today's stored data must read the same).
- Phone check: on a test account, open the story page in two tabs, save an empty field in the old tab; the
  saved answer stays.

### S3 — Submitted cases are protected from deletes. Complexity: medium. Model: Opus build + adversarial review (identity).
- Goal: no delete or reset can silently break a submitted case.
- Scope (about 6-10 files):
  - Super-admin student delete refuses while the student has a submitted (or later) application; message tells
    the admin to close/withdraw the case first (decision D3).
  - Document Remove after Submit: a compulsory document can be REPLACED, not removed (the replace flow already
    exists); optional documents unchanged.
  - Contact email/phone: the verified flag resets only when the normalised value really changes (F5).
  - Pathway switch (F8): a Matric save may not wipe STPM results that an application rests on. Refuse or keep them.
  - Plus any High/Medium delete or cron finding from S0.
- Tests: each refusal; replace still works; same-value resend keeps "verified"; a different value still resets it.
- Phone check: as super admin, try to delete a test student with a submitted case; it is refused with the message.

### S4 — Detect and keep a copy. Complexity: medium. Model: Sonnet build + Sonnet review (no eligibility logic changes).
- Goal: if a wipe ever happens again, we see it within a day and can restore it.
- Scope (about 6-10 files):
  - At Submit (`services/confirmation.confirm_profile`), save a copy of the checked inputs (quiz signals, story,
    address, funding, family roster, grades) in a new JSON field on the application. **Needs a migration (owner yes).**
    Decision D4.
  - A daily read-only management command (+ Cloud Scheduler job) that lists submitted cases where a part that
    passed at Submit now reads empty, or a grade differs from the Submit copy. It reports IDs only to the lead /
    admin email. It never writes.
  - A super-admin "restore from Submit copy" action for one field of one case, audited (decision D4).
- Tests: copy written once at Submit; the check finds a planted blank; restore writes one field and an audit row.
- Phone check: the daily report arrives; on a test case, restore one field from the copy.

## Order and why

S0 -> S1 -> S2 -> S3 -> S4.
- S1 first after S0: highest severity, and it can change eligibility with no trace.
- S2 next: same class, more fields, medium.
- S3: rare but serious deletes.
- S4 last: the safety net, and the only sprint with a migration.

Total: 5 sprints (1 read-only + 4 build). Each build sprint: about 6-15 files, one coherent change, adversarial
review (S1-S3 touch eligibility or identity), owner phone check, release train, at most 2 deploys.

## Decisions for the owner

- **D1 (S1) — the web sync.** A = server rule only (my pick: the server is the one place that decides; smallest
  change). B = also change the web to send only fields changed on this device.
- **D2 (S2) — clearing a field on purpose.** A = only optional fields can be cleared, with an explicit clear
  action (my pick). B = no clearing at all after Submit.
- **D3 (S3) — deleting a student with a submitted case.** A = refuse; close or withdraw the case first (my pick).
  B = allow, but archive the application with its data instead of orphaning it.
- **D4 (S4) — the Submit copy.** A = keep a copy + daily check + one-field restore (my pick; needs one migration).
  B = daily check only, no copy (no migration, but a wipe still cannot be undone).

## Rules for every sprint

Never `git add -A`; commit with `-F`; no backticks; Co-Authored-By line; trailers (Phone-check / Migration /
Services) on the last commit; TD numbers from `release_queue.py next-td` at landing; no live writes, no
migrations, no paid calls without the owner's yes; never open or print `.env` files; files over 600 lines split;
heavy tests through `test_queue.py`; builder briefs end with "Stop at 120k. Commit your work. Send back a split plan."
The lead lands and asks the owner for the publish yes.

(Lead note, 10 Dec: the file and line references are from 28 Nov, origin/main f5fc303fc. Re-check them against the current main. Much has landed since.)
