# Data Safety S1 — Sign-in sync: fill, don't replace

Status: REDESIGNED and APPROVED by the owner 10 Dec 2026 (second decision, typed in the Wipe Guard session):
the combined plan in "S1 v2" at the end of this file supersedes option A where they differ. First approval
(option A) built at 1f502cdc3. Branch `s1-sync-guard` (laptop, local only), cut from main 3a8f3465e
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

## S1 v2 — combined plan (owner approved 10 Dec 2026, supersedes option A where they differ)

### Why it changed

The owner's main issue: a student who returns to edit results (Action Centre link, dashboard Edit Profile,
My Profile Merit Score) sees an EMPTY page for STPM and Matric/Asasi/Diploma, and the SPM block's stream
subjects are blank. The owner wants the saved results shown, editable and saveable, after Submit too.
Option A would silently refuse those edits after Submit, so S1 moves to option B.

### Diagnosis (read-only trace, 10 Dec; paths under `halatuju-web/src` unless noted)

- **Pages read too early.** `onboarding/stpm-grades/page.tsx:36-53`, `onboarding/higher-grades/page.tsx`
  (~70-80) and `components/SpmResultsBlock.tsx:42-67` read localStorage once in a mount-only effect. The server
  profile reaches localStorage only after `lib/auth-context.tsx:236-338` runs (after async getSession and
  getProfile). On a hard load (link, refresh, new tab) the page mounts first and never re-reads.
- **`pendingUp` early return** (`auth-context.tsx` ~268 / ~303) skips the STPM, MUET, koko, exam_type and
  higher_* copies and nulls the SPM prereq, elective and stream copies.
- **STPM stream never stored.** `KEY_STPM_STREAM` is written only by the page's own save (L148); the server has
  no column. Stream null hides section 2 and blocks Save. Derivable from saved subject keys via
  `lib/stpmResultsSubjects.ts` (science-only MATH_T, PHYSICS, CHEMISTRY, BIOLOGY, FURTHER_MATH; ICT and
  MATH_M both; PA compulsory; the rest arts).
- **SPM stream subjects blank.** `SpmResultsBlock.tsx:62-66` rebuilds the aliran slots from `KEY_SPM_PREREQ`;
  empty at mount means blank slots, while the 4 compulsory grades prefill from `KEY_GRADES`.
- **Deletion path (confirmed in code).** Save is allowed with blank stream slots (`spm.complete` needs only
  the 4 compulsory grades); the 4-key `spm_prereq_grades` goes through `POST /profile/sync/`
  (`onboarding/profile/page.tsx:172-175`); the serializer has no keep rule for it, so 4 replace the stored 8.
  A live test profile holds 4 today (cause not proven).
- **Entry routes.** Action Centre (`lib/actionCentre.ts:445-451`) sends STPM asks to `stpm-grades`; dashboard
  Edit Profile is hard-coded per view (`app/dashboard/page.tsx:420` SPM, `:691` STPM) with NO third-route
  entry; My Profile uses `resultsEditPath` (`lib/qualification.ts:62-67`).

### What gets built (v2)

1. **Pages show saved results.** Each results page (SPM grades, STPM, higher-grades, the SPM block) re-reads
   when the server profile arrives (keyed on the auth profile), so a hard load fills in. No overwriting of
   what the student has already typed on the open page.
2. **STPM stream derived** from the saved STPM subject keys when not stored locally.
3. **SPM stream subjects refilled** from the saved grades.
4. ~~Third route gets a dashboard Edit Profile entry~~ DROPPED in build: the third route already has one
   (`components/HigherRouteDegrees.tsx:63`); the diagnosis was wrong on this point.
5. **A save never drops a stored grade it did not show.** A blank section cannot wipe saved grades, on the
   web (Save refuses or keeps the stored subjects) and on the server (backstop), while a deliberate subject
   swap still works.
6. **S1 rule moves to option B.** The sign-in resend marks itself and is ALWAYS fill-only (submitted or not).
   A deliberate page save marks itself and goes through as typed, after Submit too, with every existing lock.
   An UNMARKED sync (an old cached web bundle) keeps the option A rule as the safe default.
7. **After the build:** a read-only count of live students who may already have lost SPM grades this way.
   Counts only; no record repair without the owner's yes.

### Proof

Opus builds; a fresh Opus reviewer tries to break it (at most 3 rounds). Targeted API tests and jest while
building; API full suite (Python 3.11) and `npm run gates`, bundle budget and `npm run mobile-check` once
before landing. Services: both. Migration: none.

**Owner phone check:** for an SPM, an STPM and a Matric test student, open each results page from the Action
Centre, from dashboard Edit Profile and from My Profile Merit Score: the saved results show; change one grade,
save, and every other grade is still there. Plus the second-browser sign-in check above.

Trailers: `Phone-check: results pages show saved results from all three entry points and a save keeps every
other grade` / `Migration: none` / `Services: both` / `TD: TD-NEW-results-edit-shows-saved`.

### Review outcome and follow-ups (10 Dec 2026)

Adversarial review (fresh Opus): round 1 not ready (move-up sign-in lost; SPM-block stream change resurrected
old grades), round 2 not ready (stale sign-in after a switch to SPM; legacy row promoted; legacy blank-section
wipe on the SPM-only page, 703 live rows), round 3 SHIP-READY. All proved findings fixed with failing-first
tests. Follow-ups (TD numbers from the lead at landing):

- **Legacy row with electives:** stream_subjects empty, elective_subjects filled; a core-plus-elective save
  on the SPM-only page drops the hidden stream grades, and removing the only elective brings it back. Live
  read-only count 10 Dec: 1 row, 0 submitted. Fix idea: on a legacy row, keep stored non-core keys that are
  not in the stored elective_subjects.
- **A stored 0.0 stpm_koko / stpm_cgpa blocks a genuine move up** (`profile_sync_rule.py` ~241). No loss: the
  web keeps its copy and the next STPM page save writes it.
- **results_completed_at is browser-supplied:** only a clock set ahead or a deliberate fake on one's own
  account passes the switch-stamp check. Low.
- **Unmarked page saves after Submit are refused silently** (old cached bundles only; transition risk).
- **In-page sign-in** on a results page does not refill the form; **dashboard `useCachedResults`** has the old
  timing gap; **onboarding/grades** still hides stream slots when its stored stream is missing (left alone:
  the owner reports the SPM-only page works).
- **Nit:** `_completed_after_stamp` imports inside the function.
- **Owed after landing:** read-only count of live students who may already have lost SPM grades (plan item 7).

### Gates and state at build end (11 Dec 2026, code head adf9c27dc)

- API full suite (Python 3.11, laptop): 33,166 passed, 1 failed, 3 skipped. The one failure
  (`test_replay_exam_store.py::test_as_a_module_an_unproved_put_is_not_verified_with_no_network`) fails the
  same on base 422181475: macOS injects `__CF_USER_TEXT_ENCODING` into every child env, which
  `exam_store.environment_ok` refuses. Mac-only, not this branch; passes on Linux/Windows. Follow-up TD.
- `manage.py check` and `makemigrations --check`: pass. `npm run gates`: pass (10,146 jest).
- Bundle budget: failed at first (median 156.152 kB; the two onboarding pages pulled the whole AuthProvider);
  fixed in adf9c27dc (`lib/authContextCore.ts`), median back to 155.532 kB, gate ok. No budget raised.
- `npm run mobile-check`: NOT CLEAN on the laptop (126 of 756 cells timed out waiting for the page language,
  mostly on pages this branch does not touch; warm-up took about an hour; no `.env.local` in the worktree).
  Owed: run it on the station before landing.
- Live read-only count (plan item 7), 11 Dec: 70 profiles hold only the 4 compulsory SPM grades in
  `spm_prereq_grades` while an SPM stream is set (68 on the STPM or third route), 0 of them submitted. This is
  an UPPER bound: it cannot tell a wiped set from a student who only ever entered the compulsory four. No
  record is touched; with the fix, those students see the page and can fill the rest.
