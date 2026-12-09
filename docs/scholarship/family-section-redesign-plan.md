# "About your family" section redesign — build plan

**Status:** Design approved (owner, 2026-06-08). Stitch mockup approved — "About Your Family - Form Card",
node-id `dd948b9b4fe14e14920f94984683fc0c` (project `10844973747787673276`). **Decision: PHASE IT** — build the
structured family roster + sibling merge now; leave the income "who works" wizard as-is but design the roster so it
can feed income earners later (Phase 2).

## Problem (root cause of the downstream issues)
Family data is captured in **four overlapping fields across two tabs** that can contradict each other:
`first_in_family` (toggle, Story) · `siblings_studying_count` (legacy combined, Story) · `siblings_in_school` +
`siblings_in_tertiary` (steppers, **Income** tab) · `parents_occupation` (free text, Story). Consequences in code:
anomaly_engine `first_in_family_with_siblings_studying` (a contradiction that only exists because they're separate
inputs), check2_queries `sibling_level_unknown` email, profile_engine has to gate/hedge unverifiable claims.

## Target (one structured source of truth; derive the rest)
Single "About your family" card in the **Story tab**:
1. **Parents/guardians** — Father (Name as in IC + Profession ▾ + if-Other text), Mother (same). Plus an
   elective-subjects-style **pool**: stacked member rows `[Relationship ▾ Brother/Sister/Guardian][Profession ▾][×]`
   with a dashed **"+ Add a family member"** button below the rows.
2. **Brothers & sisters** — two steppers: "In primary or secondary school", "In college or university (now or
   before)". A **derived** read-only green note "✓ You'd be the first in your family to go to university" when the
   uni count is 0. **No toggle** — first-in-family is computed, can't contradict.
3. **Anything else…** — `family_context` free text (kept) + "Need ideas?".

## Data model (migration `0048`, additive — no data loss)
New on `ScholarshipApplication`:
- `father_name` CharField(200, blank) · `father_occupation` CharField(40, blank) · `father_occupation_other` CharField(120, blank)
- `mother_name` CharField(200, blank) · `mother_occupation` CharField(40, blank) · `mother_occupation_other` CharField(120, blank)
- `other_family_members` JSONField(default=list) — `[{role, occupation, occupation_other}]`, role ∈ brother/sister/guardian

Kept / repurposed:
- `siblings_in_school`, `siblings_in_tertiary` (already exist, 0040) — UI **moves to Story**; tertiary relabelled "now or before".
- `first_in_family` (KEEP column) — **derived on save**: `(siblings_in_tertiary or 0) == 0`. Downstream readers unchanged.
- `parents_occupation` (KEEP column) — **derived on save** as a summary string from the roster (e.g. "Father: Own
  business; Mother: Homemaker; Brother: Odd jobs"), so profile_engine keeps working until it's updated to read structured.
- `siblings_studying_count` — retired from the UI; column kept for back-compat (stop writing it).

**Family list P1 (2026-12, scholarship `0221`, courses `0104`, schema only).** New on BOTH
`ScholarshipApplication` and `StudentProfile` (copied both ways with the roster, `PROFILE_FAMILY_FIELDS`):
- `siblings_finished_tertiary` PositiveSmallIntegerField(null) — siblings who finished college or university.
- `siblings_finished_away` PositiveSmallIntegerField(null) — how many of those no longer live at home (0 to finished).
- `family_roster_version` PositiveSmallIntegerField(null) — empty or 1: the old meaning (`siblings_in_tertiary` is
  "now or before", all at home); 2: set by a save that carries the finished count (`siblings_in_tertiary` is "now").
  Never sent by the client. Old rows are not rewritten.
- `first_in_family` is now derived as `family.tertiary_ever(...) == 0` (now + finished, moved out or not); the
  household count uses `family.siblings_at_home(...)` (version 2 leaves out the finished siblings who moved out).
- `other_family_members` entries may carry `name` (kept by the cleaner, at most 200 characters). Both doors require a
  name on an ADDED entry; entries saved before names were asked may stay nameless. The `household_member` labels of
  `ApplicantDocument` drop "Elder" ("Brother", "Sister").

**Family list P2, "Family ruling A" (2026-12, scholarship `0222`, schema only).** New on `ScholarshipApplication` only:
- `earners_frozen_at` DateTimeField(null) — set once by the freeze (`family_earners.freeze_earners_on_save`) when a
  worked-out case enters a decided status, beside `income_working_members`. A stamped row counts only the papers of
  people on its frozen list, never counts an archived paper again, and never falls back to tagged papers when the list
  is empty. Empty on every older row (no backfill); those read as before. Not served in any payload.

**Family list P2, review round 3 (2026-12, scholarship `0223`, schema only).** New on `ScholarshipApplication` only:
- `family_catch_up_at` DateTimeField(null) — set once by the day-7 catch-up (`family_quiet_sync --catch-up --apply`,
  rule in `family_catch_up.py`) when it clears an old case's notify stamp so the hourly sweep sends the normal email.
  A stamped row is never caught up again. Empty on every older row (no backfill). Not served in any payload.

**First submit date decides "old" (2026-12, scholarship `0225`, schema only).** New on `ScholarshipApplication` only:
- `first_submitted_at` DateTimeField(null) — the FIRST submit, kept for ever. `confirm_profile` stamps it on the first
  submit only; the send-back to the wizard (`revert_if_profile_incomplete`) copies `profile_completed_at` into it before
  clearing, when it is empty. Nothing clears it (one home: `family_earners.keep_first_submit`). Owner ruling "old b"
  reads `first_submitted_at or profile_completed_at` (`family_earners.submitted_before_cut_off`), so an old case sent
  back and re-submitted after the cut-off stays old. Empty on every older row (no backfill); those read as before. Not
  served in any payload.

**PROFESSION_CHOICES** (code → label): `gov` Government / public sector · `private` Private company employee ·
`self_employed` Own business / self-employed · `odd_jobs` Odd jobs / daily wage / gig · `farmer` Farmer / fisherman /
smallholder · `homemaker` Homemaker · `retired` Retired / pensioner · `unemployed` Unemployed · `deceased` Passed away ·
`no_contact` Not in contact · `other` Other (specify). Single source in `lib/familyRoster.ts` + a Python mirror.

## Backend changes
1. `models.py` — 7 new fields + `PROFESSION_CHOICES`; pure helpers `derived_first_in_family(app)` and
   `parents_occupation_summary(app)`.
2. Migration `0048` (additive ALTER, migrate-first via MCP).
3. `serializers.py` — `ApplicationDetailsUpdateSerializer`: accept new fields (validate occupation ∈ choices;
   `other_family_members` shape/length cap, ≤6). `ApplicationReadSerializer`: expose them.
4. `services.save_application_details` — write new fields, THEN derive `first_in_family` + `parents_occupation`
   (single source; the toggle/free-text columns become outputs, not inputs).
5. `anomaly_engine.py` — **retire** `_detect_first_in_family_with_siblings_studying` (impossible by construction).
6. `check2_queries.py` — **retire** `sibling_level_unknown` (the split is always captured now).
7. `profile_engine.py` — prefer structured occupations (father/mother + roster); **fall back** to raw
   `parents_occupation` when structured empty (grandfathered apps). first-in-family stays gated (now reliably derived).
8. `submission_review.py` — ledger emits structured father/mother occupation + sibling split; `first_in_family`
   verified by construction (tertiary == 0).
9. `serializers_admin.py` — expose the structured fields for the cockpit Family card.

## Frontend changes
1. `lib/familyRoster.ts` (NEW) — `PROFESSION_OPTIONS`, member roles, `derivedFirstInFamily(tertiary)`, node-tested.
2. `ScholarshipNextSteps.tsx` Story "About your family" card — rebuild per mockup (parents + pool + steppers +
   derived note + family_context).
3. `ScholarshipDocuments.tsx` income wizard — **remove** the `siblings_in_school`/`tertiary` steppers (they move to
   Story). Income wizard otherwise unchanged (phased).
4. Admin cockpit Family card — show structured occupations + roster + sibling split (replaces free-text line).
5. i18n en/ms/ta — profession options + section copy + member-pool copy + derived-note copy.

## Compulsory (owner, 2026-06-08)
The family section is now **required** (a new `family_done` completeness part; same
pattern as when address became required in S14 — grandfathered apps must fill it to
reach "complete"):
- **Father & Mother profession** — required (both). **Name** required EXCEPT when the
  profession is `deceased` or `no_contact` (an absent parent can't always be named; this
  is also how a single-parent / guardian-raised student answers — they'd add a Guardian
  in the pool).
- **Sibling steppers** — both required. They **start blank ("—"), not 0**, so the student
  must actively set each; "0 in school" becomes a deliberate answer, not a skipped
  default. Completeness requires `siblings_in_school is not None AND siblings_in_tertiary
  is not None`.
- `family_done` = father_occupation set · mother_occupation set · father_name set (or
  father deceased/no_contact) · mother_name set (or mother deceased/no_contact) · both
  sibling counts set. Folded into the Story-tab tick + `application_completeness`.
- The optional member **pool** stays optional. `family_context` (free text) stays optional.

## Migration of existing data
Additive; the ~12 in-flight apps keep their `parents_occupation` free text (structured fields null). profile_engine
falls back to it. No backfill (free text isn't reliably parseable); students re-enter structured on next edit.
Grandfathering keyed on structured-empty.

## Tests
Backend: derive logic (first_in_family from tertiary; occupation summary) · serializer accept/validate ·
anomaly contradiction retired · check2 `sibling_level_unknown` retired · profile_engine structured + fallback ·
ledger structured. Frontend: `familyRoster` helpers (jest) + `next build`. Gate: full scholarship pytest + jest + i18n parity.

## Phase 2 (noted, NOT in scope)
The roster (father/mother + `other_family_members` professions) is the future single source for income earners:
an earning profession auto-flags an earner; the income wizard would then collect only IC/salary **proof**, dropping
its own "who works" multi-select. Larger change to a recently-shipped flow — deferred.

## Who earns (owner ruling 8 Dec 2026)
- **Rule:** a retired or unable member is an earner like any other. On a worked-out case they are on the earner
  list with the same card, slots and rules as anyone else (a pension statement in the payslip slot, an EPF
  statement, or a typed amount plus a read letter counts). The `kind` label (`pension` / `work`) is for display only.
- **EDGE A:** the family answers decide who earns (owner rule 8 Dec). The saved ticks are not read on a
  worked-out case; a homemaker, unemployed, deceased or no-contact member is never on the list. A family with no
  earner and no STR still cannot submit.
- **Dropped:** the separate pension track (pension-only rules, a pension card or slot) was dropped by the owner.
- **Old b (owner ruling 8 Dec 2026):** a case submitted before go-live keeps its stored ticks for a retired or unable member. On such a case he is on the list only when the old reading names him: the stored ticks, or, when they are empty, live's own fall-back (`family_earners.kept_as_live`). The new rule applies to new cases and drafts only. None of the 26 cases moves; no new email.
- **The cut-off:** `family_asks.FAMILY_TICKS_KEPT_BEFORE`, set at deploy step 0 to the moment the release is cut (never the end of the day, never later than `FAMILY_EARNERS_LIVE_AT`). A case whose `profile_completed_at` is before it is old. Production refuses to start while it is the placeholder.
- **Legacy rows:** a case with no `profile_completed_at` whose status is past the drafts (not in `str_route._PRE_SUBMIT_STATUSES`) is old too. A draft (`submitted` or `shortlisted`, no stamp) is new.
- **Papers as live:** on an old case a kept member's tagged papers are not archived, and `paper_roles` lets his role through, before and after the decision. A stamped row off the salary route still reads nobody. Workers are unchanged.

## Sizing
~15-18 files, one additive migration, FE + backend. One focused sprint (or split: S1 backend model+migration+engines+
serializers; S2 form rebuild + cockpit display). UI already Stitch-approved.
