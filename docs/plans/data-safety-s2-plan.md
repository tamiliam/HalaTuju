# Data Safety S2 — A blank save never wipes a saved answer

Status: BUILT 11 Dec 2026 on branch `s2-blank-guard` (local only), stacked on S1 head ad5e52280. Not merged, not live.
Roadmap: `docs/plans/data-safety-roadmap.md` (S2 section; findings F2, F3, F4, F5, F9, F10, F16; owner ruling D2).

## The rule, in one line

A blank (None, empty text, an empty list or map) never overwrites a saved answer; a real new value always wins;
0 and False are answers, not blanks (S1's `is_empty`). Owner ruling D2: only an OPTIONAL field can be cleared,
and only when the save names it in `clear_fields`.

## One home for the rule

`halatuju_api/apps/courses/blank_guard.py` (new):

- `overwrites_with_blank` (L35) and `keep_unless_blank` (L40): the rule for one value.
- `requested_clears` (L45): reads the save's `clear_fields` list (key `CLEAR_KEY`, L28).
- `occupation_other_clears` (L59): when a parent's occupation moves away from "Other", its free-text
  "other" box may empty (that box is no longer shown, so its blank is deliberate).
- `drop_blank_overwrites` (L70): drops every blank overwrite of a guarded field from a write, except an
  optional field named in the clear set.

It only ever REFUSES a write: it never adds or changes a value, so it cannot put wrong data in. The scholarship
app reaches it through `apps.courses.public` (the cross-app import ceiling holds).

## Findings and what changed (file:line as built)

| Finding | Where it was | What changed |
|---|---|---|
| F5, F16 (server) | `PUT /profile/` saved every key it got, blank or not | `apps/courses/views/profile.py` L314: after the family-list rule (L309), `_drop_blank_overwrites` (L53) drops blank overwrites of identity, contact, household, roster and pathway fields |
| F10 | the PUT copy to an open application (`views/profile.py` L355-375) copied blanks and never re-checked completeness | the copies take the clear set (L367, L375); `revert_if_profile_incomplete` runs after the save (L380), as the details door already did |
| F2, F4 | the application PATCH (`apps/scholarship/services/details.py`) saved blank story, funding and address fields | `_guard_blanks` (L48) guards `_GUARDED_DEEPER` (L36) and `_GUARDED_FUNDING` (L44); clearable: `_CLEARABLE_DEEPER` (L42), `_CLEARABLE_FUNDING` (L45, `funding_note`); the address copy is guarded against the profile |
| F3 | `copy_family_roster` / `copy_pathway` copied blanks both ways | `apps/scholarship/family_copy.py` L42 and L132: guarded fields keep the saved value (L51-52, L156); optional ones (`ROSTER_CLEARABLE` L23, `PATHWAY_CLEARABLE` L32) clear only when named (L153) |
| school guard | `results_switch.keep_stored_on_blank` had its own copy of the rule | now calls `overwrites_with_blank` (`apps/courses/results_switch.py` L99); no change in behaviour |
| F16 (web) | `/profile` resent every field of a section, so an old tab's stale or blank values went over newer saves | `halatuju-web/src/app/profile/profilePayload.ts`: `buildProfilePayload` (L26) and `changedPayload` (L103): only changed keys go; the family roster (L81) and the pathway (L86) travel whole when any of their keys changed; a field emptied by the student is named in `clear_fields`. Wired in `useProfileEditor.ts` L116 |
| D2 (story page) | the story Save (`ScholarshipNextSteps.tsx`) resent every answer, and an optional answer the student emptied was kept by the new guard | `lib/scholarshipDetails.ts` `changedDetailsPayload`: only the changed keys against the saved copy (the roster whole), an emptied answer named in `clear_fields` (the funding note by its own key). The diff rule lives once in `lib/changedPayload.ts`, shared with `/profile` |
| D2 (a) | removing the last elective sends an empty elective set, which the S1 backstop then merged back | the backstop honours a named clear of a results map (`apps/courses/grade_map_backstop.py` L71, L81), never on the sign-in resend; `clear_fields` on the profile serializer (`serializers_profile.py` L48, L86) and in the sync rule's own-guard list (`profile_sync_rule.py` L103). Web: `lib/resultsClears.ts` remembers the removal (`onboarding/grades/page.tsx` L204, `components/SpmResultsBlock.tsx` L166), the next sync sends it once and forgets it (`onboarding/profile/page.tsx` L223, L231) |
| D2 (b) | switch back to SPM must still delete STPM results | unchanged code; a regression test pins it (results deleted, `held_results_cleared_at` stamped) |

The application PATCH serializer also takes `clear_fields` (`apps/scholarship/serializers/application.py` L156);
the a37 field-order pin was updated for it.

## Tests

- API: new `apps/scholarship/tests/test_blank_guard.py` (17 tests: the helper; each door, PUT required and
  optional, school, story, `funding_note`, the copy in both directions, an optional clear in the copy, the F10
  revert; the owner cases: last elective through PUT, page vs sign-in sync, switch to SPM). Updated:
  `test_family_not_emptied.py`, `test_details.py` (plus a categories test), `test_scholarship_public_facade.py`
  (4 new homes), `a37_pins.json`.
- Story page: `lib/__tests__/scholarshipDetails.changed.test.ts` (untouched sends nothing; an emptied field is
  named; the roster travels whole; the funding note) and the API test
  `test_story_page_diff_clears_the_emptied_field_and_leaves_the_rest`; the name-only `name_locked` case in
  `page.sections.test.tsx`.
- Web: new `profilePayload.test.ts`, `resultsClears.test.ts`, two D2 (a) tests in `page.sync.test.tsx`; the
  `/profile` section tests now expect the changed-keys payload (the roster and school mocks are interactive).
  `bumiputera.scope.test.ts` names `profilePayload.ts` (the payload code moved there from `useProfileEditor.ts`).

## Gates (local, 11 Dec 2026)

- API: full `pytest -n auto` 33182 passed; the only failure left is the known Mac-only `test_replay_exam_store`
  one (fails on main too). `manage.py check` clean; `makemigrations --check` no changes. No migration.
- Web: `npm run gates` passes in full after the story-page change (typecheck, lint with old warnings only,
  i18n, jest 653 suites, 10165 tests). The first run's one failure (the Bumiputera scope list) was fixed first. `npm run bundle-budget -- --gate` ok (median 155.418 kB, 0.6 kB
  under). `mobile-check` not run: no layout or visual change.

## Review round 1 fixes (11 Dec 2026)

1. HIGH. `POST /profile/sync/` now runs the same blank guard after `filter_sync` for every source (the PUT
   fields, the roster and the pathway, honouring `clear_fields`). The onboarding sync sends `preferred_state`
   only when it is not blank.
2. HIGH. A blank occupation no longer wipes the "other job" text: the occupation is worked out after the drop,
   so a blank incoming value counts as the stored one (`blank_guard.occupation_other_clears`).
3. MEDIUM. Derived pathway clears (`blank_guard.pathway_clears`): a new `chosen_pathway` lets blank
   `pre_u_track`, `pre_u_institution` and `chosen_programme` through; a move to `uncertain` lets blank
   `chosen_pathway` and `chosen_programme` through. These apply at the profile door only; the application-side
   offer guards are unchanged.
4. MEDIUM. `/profile` and the story page send only the changed keys inside the family list, the pathway and
   the roster too. The one pair is the sibling split (`siblings_finished_tertiary`, `siblings_finished_away`):
   `family.apply_split_marker` sets moved-out to 0 when finished comes alone, so they travel together.
5. MEDIUM. The results marker names each removed subject (`grades:phy`); the backstop lets only those subjects
   drop and merges the map's other stored subjects back (a whole-map name drops nothing). The marker is
   forgotten when results reload from the server (`auth-context` `cacheProfile`) and when the sync fails.
6. LOW. The PUT copy runs `revert_if_profile_incomplete` only when it changed a completeness input.
   The reload forget is inline in `auth-context` (`localStorage.removeItem`): importing `lib/resultsClears`
   there put `/scholarship/application` 0.09 kB over its first-load budget. Test: `resultsClearsReload.test.tsx`.
7. LOW. See the follow-ups (the catalogue-driven optional list, the refused-clear note, `contact_phone`).

Round 1 gates (11 Dec): API targeted runs (blank guard, backstop, sync and profile: 579 passed; courses plus
scholarship doors 2714; family and pathway 719), `manage.py check` clean, `makemigrations --check` no changes.
Web `npm run gates` passes (654 suites, 10169 tests); `bundle-budget --gate` ok (median 155.421 kB). No migration.

## Review round 2 fixes (11 Dec 2026)

1. HIGH. A version 2 family row read a changed-keys save as an old page's echo (the "finished" count no
   longer always travels) and dropped added members and counts. The web now sends a write-only marker,
   `family_split_client: true`: `/profile` on every save that carries a family field
   (`app/profile/profilePayload.ts:95-108`), the story page on every save (`lib/scholarshipDetails.ts:196`;
   a family-key test there put `/scholarship/application` over its 210 kB first-load line, and the server
   ignores the marker on a save with no family field). The server accepts it
   on both doors and never stores it (`apps/scholarship/family.py:273-282`,
   `apps/courses/serializers_profile.py:52,61-65`, `apps/scholarship/serializers/application.py:160`).
   The split pair is not echoed on every save.
2. MEDIUM. `pathway_clears` now only makes the old pathway's dependants CLEARABLE; a field clears only
   when the save also names it in `clear_fields` (`apps/courses/views/profile.py:62-66`). An old bundle's
   stale blank payload changes nothing; the new web names the dependants it empties, so a real pathway
   change still clears them.
3. MEDIUM. The PUT copy reverts only a case that was a complete submission before the save and is not
   after (`views/profile.py:315,387`; `services/offer_sync.py:561` `is_complete_submission`, exported
   through `scholarship/public.py`). An unrelated edit on a case that already had gaps no longer
   un-submits it.
4. MEDIUM. The apply-submit copy (`sync_profile_fields`) skips a blank over a saved profile value
   (`services/profile_sync.py:119`).
5. LOW. Onboarding forgets the results marker only on success or on a failure a retry cannot fix
   (`app/onboarding/profile/page.tsx:231,254`), so the retry still names the removed subject.
6. LOW. The derived "other job" clear now reaches the profile copy as well as the application
   (`services/details.py:48-56,80`).
7. LOW. `blank_guard.is_empty` treats a map whose every value is blank as empty (`blank_guard.py:37`);
   the web `isBlank` matches (`lib/changedPayload.ts:12`).

Tests: `test_blank_guard_round2.py` (14), two reworked tests in `test_blank_guard.py`, the marker and
`isBlank` cases in `profilePayload.test.ts` and `scholarshipDetails.changed.test.ts`, and two onboarding
retry tests in `page.sync.test.tsx` (the retryable one fails without the change).

Round 2 gates (11 Dec, laptop): API full `pytest -n auto` 33205 passed, 3 skipped; failures: the known
Mac-only `test_replay_exam_store` one, and the facade subtest `test_courses_public_facade` (name
`blank_guard`), which has failed since the first S2 commit put `blank_guard` on the courses facade; it is
now listed as a module door and the file passes (19). `manage.py check` clean; `makemigrations --check`
no changes. Web `npm run gates` passes (typecheck, lint, i18n, jest 654 suites, 10175 tests); `bundle-budget --gate` ok (median 155.421 kB;
`/scholarship/application` 209.982 kB, 0.018 kB under its line). No migration.

## Doubts for the owner (D2)

1. RESOLVED (coordinator, 11 Dec): after a `name_locked` refusal on `/profile`, when the name was the only
   change there is no empty retry and no "other changes saved": the page re-loads and says the name is held to
   the IC (`profile.nameLockedContact`), and the save does not report success (`useProfileEditor.ts`).
2. The STPM results page needs no clear wiring: it requires PA plus 3 or more subjects, so the backstop never
   fires for `stpm_grades` from it. The higher-results block is covered through `SpmResultsBlock`.

## Follow-ups (not built)

- F9: a server-stored STPM stream needs a new column (a migration), so it was not built; S1's web derivation
  still covers the page.
- The `income_*` fields and the SPM split keys on the application are not blank-guarded yet.
- The story page's optional list is hand-kept; making it follow the catalogue (`requirements.resolve`) is not
  small, so it is left for a later sprint.
- A note to the student when a named clear is refused (a required field) - today the saved answer just stays.
- `contact_phone` left as it is, for the owner.
- Local runs need the Python 3.11 venv; the repo's 3.12 `.venv` is refused.
