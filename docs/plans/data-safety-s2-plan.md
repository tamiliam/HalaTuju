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
- Local runs need the Python 3.11 venv; the repo's 3.12 `.venv` is refused.
