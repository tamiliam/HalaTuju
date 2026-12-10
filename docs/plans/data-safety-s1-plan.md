# Data Safety S1 — Sign-in sync: fill, don't replace

Status: APPROVED by the owner 10 Dec 2026 (typed in the Wipe Guard session): option A, start building now. Branch `s1-sync-guard` (laptop, local only), cut from main 3a8f3465e
plus the S0 findings (3ac64e384). Merged into `side/laptop` after the restart; lands after the audit freeze.
Roadmap: `docs/plans/data-safety-roadmap.md` (S1 section, finding F1).

## The problem, in one line

When a student signs in, their browser resends what it remembers (grades, STPM, MUET, gender and more) to
`POST /profile/sync/`, and the server saves it over what is on file. A browser holding an old copy can quietly
change a submitted student's grades, and with them eligibility and merit.

## A finding that changes the roadmap's D1

The same `POST /profile/sync/` is ALSO the save button of the signed-in onboarding form
(`halatuju-web/src/app/onboarding/profile/page.tsx` ~L223). So "the sync may only fill empty fields, always"
would silently refuse a student's own deliberate edit there. The server cannot tell the two callers apart today.

Two ways out (owner picks; see "Decision S1-A" below):
- **A. Server only, after Submit (keeps D1 = A).** Once the student has ANY application with a first Submit on
  record (`first_submitted_at` set), the sync may only fill fields that are empty on the server. Before Submit,
  nothing changes (the onboarding form and sign-in sync work as today).
- **B. Server + a small web change (D1 becomes B).** The sign-in resend marks itself; a marked sync is fill-only
  at all times, Submit or not; the onboarding save stays as today. Protects course-guide users too, but touches
  the web and needs a web phone check.

My pick: **A**. The harm the audit found is to submitted cases; A protects every one of them with a server-only
change, and after Submit results are already meant to change only through the officer's checks. B can follow
later if we see course-guide users hurt (the log line below will show it).

## What gets built (option A)

1. **One small rule module** `halatuju_api/apps/courses/profile_sync_rule.py`:
   - A table with ONE entry for every field `ProfileUpdateSerializer` can write: `fill_only` (keep the saved
     value; fill only when the server holds none) or `own_guard` (a field that already has its own rule and
     keeps it: quiz signals `keep_saved`, name seed-only, school / pre-U institution `keep_stored_on_blank`,
     family lists `_family_list_errors`, `clear_held_results` and the results switch locks,
     `stpm_koko_confirmed`, referral source).
   - "Empty" is defined per field type: `None`, `''`, `{}`, `[]`. A boolean or number with a stored value
     counts as saved.
   - `applies(profile)`: true when any of the student's applications has `first_submitted_at` set.
   - `filter_sync(profile, data) -> (data, refused_field_names)`: drops each `fill_only` field whose saved
     value is not empty. Runs BEFORE the serializer, so every existing guard still runs on what is left.
2. **`ProfileSyncView.post`** (`apps/courses/views/profile.py` ~L375) calls it after the name rule and before
   the serializer. `PUT /profile/` is NOT touched.
3. **One log line per sync that refused anything:** the word `profile_sync_kept` and the field NAMES only. No
   values, no name, no NRIC, no ids beyond what existing log lines already carry.
4. **Results fields move together.** If any results field is refused (grades, STPM grades/CGPA/koko, higher
   CGPA/koko, exam markers, completed qualifications), all results fields in that payload are refused, so the
   server never ends up with a half-new, half-old set.

## Tests (new file `halatuju_api/apps/courses/tests/test_profile_sync_rule.py`)

- For every `fill_only` field, with a submitted application: saved value kept against (a) a different value,
  (b) a blank, (c) a stale copy; an empty server field IS filled.
- Same payloads with NO submitted application: today's behaviour (the value is written).
- A send-back case (`profile_completed_at` cleared, `first_submitted_at` kept) is still protected.
- Results fields refused as a set (no half-write).
- `PUT /profile/` unchanged (one test per field group).
- The log line carries field names only (assert no value appears in it).
- **Guard test:** every writable field of `ProfileUpdateSerializer` has an entry in the rule table; a new field
  added without a rule fails the test.
- Existing tests for the sync, the results switch and the quiz-signal guard stay green unchanged.

## Not in S1

- F10 / F16 (the `/profile` page's stale full-payload save) — the lead has asked the owner whether that is a
  freeze-time fix or the first item of S2. S1 does not touch `PUT /profile/`.
- Any web change (option A).

## Size, risk, proof

- About 4-6 files: the new module, the view, the new test file, CHANGELOG, the roadmap, maybe
  `docs/architecture.md`. No migration. Services: api.
- Golden masters (SPM 5,319 / STPM 2,025) cannot move: the course engine is not touched; the full suite proves it.
- Proof of no harm: the rule only REFUSES writes; it never writes anything itself. A read-only count on live
  (number of students with `first_submitted_at` set) tells us how many profiles become protected.
- Model: Opus builds; a fresh Opus reviewer then tries to break it (eligibility rule). At most 3 review rounds.
- Builder brief ends: "Stop at 120k. Commit your work. Send back a split plan."

## Owner phone check (after it goes live)

On a test student with a submitted case: open the site in a second browser that still holds older grades, sign
in, then check the saved grades on the profile and the case are unchanged.

## Trailers (last commit)

Phone-check: second-browser sign-in on a submitted test student leaves the saved grades unchanged.
Migration: none. Services: api. TD number: `TD-NEW-sync-fill-only` until the lead lands it.

## Decision S1-A (owner)

A (server only, after Submit) or B (server + web marker, always). Owner chose **A** on 10 Dec 2026.
