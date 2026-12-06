# Sprint S5 brief (ACCESS-BY-SWITCHES): mentors add activity notes on an assigned scholar

Branch `access-s5-mentor-notes`, cut from `side/laptop` `5503ff14e` (carries S4: View scholars / Manage scholar
files). Written 25 Nov 2026. Programme plan: `~/.claude/plans/tingly-snuggling-tiger.md`, "S5. Mentors" and owner
ruling Q4. Template: `docs/plans/2026-11-24-s4-scholars-split-brief.md`.

**Status: RULED 3 Dec 2026; build may start.** Branch re-cut on live `c8b16e764` (old tip kept as
`access-s5-mentor-notes-old-256d`). Verified facts below were checked on `5503ff14e`: re-check each on the new base.

**Owner rulings 3 Dec (direct, all as recommended):** Q1 = **B** (the note power comes with the current mentor
assignment; no switch, no data step; log `TD-NEW-S5a`). Q2 plain notes only. Q3 a mentor can neither mark nor see
"Staff only" notes. Q4 keep today's name rule (Mentoring tab sees the name; others see "A mentor"). Q5 a team
member with View scholars but not Manage scholar files who mentors that scholar may add notes on that scholar only.

**Services:** both (api + web). **Migration:** none (recommended option; option A in "Switch or assignment" needs
one). **Lands:** after S4 is built; may share S4's publish (plan: "Small and freeze-safe").

## Owner rulings that bind this sprint

- **Q4 (19 Nov):** the ONE new power for mentors is **add activity notes on an assigned scholar**; otherwise read
  only, beyond today's meeting and concern log. The thank-you `scan_result` / raw text stays as it is (not raised).
- **Canonical model (25 Nov):** Team members -> Roles (admin, reviewer, mentor, and org admin; 0..n each) ->
  Permissions. Membership comes first. A switch never places anyone in a role. The stored `PartnerAdmin.role` is
  a legacy label and decides nothing.
- **R6 (programme):** no implicit powers: every staff action is decided by something the org admin can see and
  change.
- **Roles first, switches second (24 Nov):** switches are powers inside a role, default on, any may be off
  without leaving the role.

## The one principle

After S5 one predicate answers "may this caller add a note to this scholar's activity log, and of what shape":
**Manage scholar files** (S4) gives every manual kind and the "Staff only" mark; failing that, **being the
mentor of that scholar now** (a team member in the Mentor role with a current assignment to that scholar) gives a
plain note, never "Staff only"; anyone else nothing. The POST asks it; the file serves it. No second path.

## Verified facts (branch `5503ff14e`). Re-check each before building on it

### Who is "the mentor of this scholar now"

- `mentor_desk.mentor_of` (`apps/scholarship/mentor_desk.py:43-49`) -> `PartnerAdmin.mentors_now`
  (`apps/courses/models_staff.py:291-300`): an active login, not a super, with a mentor record not deactivated.
  Covers both a mentor login and a team member who also mentors (S7d).
- `mentor_desk.current_assignments` (`mentor_desk.py:52-76`): OPEN `MentorAssignment` rows (`ended_at` null) of
  that mentor, on files of the mentor's OWN organisation that are IN MAINTENANCE (`maintenance_scope.
  in_maintenance_q`, `maintenance_scope.py:54-57`), never the mentor's own application (`mentoring.is_the_student`,
  aliases included). `assignment_for(login, pk)` (`:87-89`) picks one.
- **Current vs past.** An ended assignment is simply absent: a past mentor reads nothing (404). Closing a file ends
  its assignment (`mentoring.end_for_closure`, `mentoring.py:435`, called by `closure.py:275`), and a closed file
  is not "in maintenance", so a mentor never reaches a closed file at all (404, never 409).
- **Precedent for a mentor write:** the meeting log (`mentor_desk.log_own_session`, `:185`) re-checks the open
  assignment inside a transaction under a row lock, so a staff End that commits first refuses the log with the
  same 404.

### What a mentor reaches today (every opted-in view)

`get_admin` (`apps/courses/views_admin.py:95-100`): a mentor login reaches a view only on the methods its
`mentor_methods` lists; deny by default (`:93`). A team member who mentors passes `get_admin` as staff, and the
scholar views fence them in `_ScholarsBase._file_for`.

| Surface | Route | Mentor | File:line |
|---|---|---|---|
| My students (desk) list / page / module file | `admin/mentor/students/...` | GET, own current students only | `views_admin/mentor_students.py:48,64,108` |
| Log a meeting (+ "worried" concern) | `admin/mentor/students/<pk>/sessions/` | **POST** (today's only student write) | `mentor_students.py:80`; `mentor_desk.py:185` |
| Scholars list | `scholarship/scholars/` | GET, own current students | `views_admin/scholars.py:106`, `_fenced` `:66-71` |
| File, results, money, contract | `scholars/<pk>/`, `results/`, `money/`, `contract/` | GET; `mentor_view: true`, every control off | `scholars.py:161-176,182,200,215` |
| Activity log | `scholars/<pk>/activity/` | GET without "Staff only" rows; names only, no email | `scholars.py:275-307` |
| Letters, letter PDF | `scholars/<pk>/letters/...` | GET, nothing to issue | `views_admin/letters.py:59,154` |
| Thank-yous | `scholars/<pk>/graduation-messages/` | GET (`scan_result` as today, Q4) | `views_admin/scholar_thanks.py:48` |
| Surveys, Growth, Growth file | `scholars/<pk>/surveys/`, `development/...` | GET | `surveys.py:204`, `development.py:301,318` |
| Mentoring tab | `scholars/<pk>/mentoring/` | GET, `can_act` false | `views_admin/mentoring.py:65` |
| Programmes landing, pending cards | `my-programmes/`, `my-pending/` | GET, own mentees | `my_programmes.py:165`, `my_pending.py:25` |
| Own account | `me/`, `me/photo/`, `me/activity/`, `reviewer-profile/`, `role/`, passwords | own record only | `me.py:153,268,318,360`; `reviewers.py:530` |

Every scholar write is refused to a mentor twice over: a mentor login by `get_admin` (no `post` in
`mentor_methods`), and any caller in the mentor scope by `_file_for` (`scholars.py:86-92`: unassigned -> 404,
then any unsafe method -> 403). The sweep is `tests/test_mentor_denied_everywhere.py` (`ALLOWED`, `:31-48`) and
`tests/test_mentor_scholars.py` (`test_every_write_is_refused` `:111`, `test_a_reviewer_who_mentors_reads_their_
student_and_writes_nothing` `:176`).

**A mentor who also holds other switches.** `scholars_scope` (`views_admin/base.py:60-80`): View scholars WINS
over the mentor scope ("a holder who also mentors reads the whole organisation"). So a team member in the Mentor
role who also holds View scholars is read as a View holder (scope 'all'), not as a mentor; today they write only
if they also hold Manage scholar files. A team member who mentors without View scholars (e.g. one in the
Reviewer role) is in the mentor scope: reads their mentee, writes nothing.

### The note write today

- `AdminScholarActivityView.post` (`views_admin/scholars.py:309-327`): `_file_for`, then `_may_write_file`
  (S4: `base.may_write_file`, `base.py:98-103`, Manage scholar files + own organisation), then 409 `file_closed`
  when not in maintenance, then `activity.add_entry(app, kind, body, actor_email=admin.email, internal=...)`.
- Kinds: `MANUAL_KINDS = ('note', 'call', 'meeting', 'email')` (`models/activity.py:14`); `system` is for
  `log_event` only. `internal` ("Staff only") is a FLAG, not a kind (`models/activity.py:59`): "Staff-only: never
  shown to the student" once a student view exists (none exists today). `add_entry` (`activity.py:46-57`) checks
  kind, empty, length.
- **The web only ever writes `note`.** `ScholarActivity.save` posts `{kind: 'note', body, internal}`
  (`components/admin/ScholarActivity.tsx:153`); the composer has a "Staff only" `Toggle`
  (`ScholarActivityParts.tsx:137`). `call` / `meeting` / `email` are API-only.
- **Author.** The row stores `actor_email` (the join key every row uses). Readers get a NAME, never the email of a
  known person (`activity_people.Actors.of`, `activity_people.py:108-120`). A mentor login is `kind: 'mentor'`
  (`:99`); to a reader WITHOUT the Mentoring tab's read (`mentoring.may_read_mentoring`) its name is blanked and
  the web shows "A mentor" (`:100-104`, P1 risk 1; `ScholarActivityParts.tsx:43`). A team member who mentors is
  `kind: 'staff'`, named to all. `activity_dict(names_only=...)` strips every address for a mentor reader
  (`scholarship/scholars.py:431-448`).
- **The served flag.** `controls.can_write_activity` (`scholarship/scholars.py:370-400`, S1) is served as
  `not as_mentor and _may_write_file` (`views_admin/scholars.py:172-176`) and draws the composer on both the
  Overview side panel and the Activity tab (`app/admin/scholars/[id]/page.tsx:330,360`, `readOnly=
  {!can_write_activity}`). The page reads `mentor_view` only for which tabs to draw (`:132-137`).
- **A latent bug the build must fix.** The POST answers its new row with `Actors(..., may_see_mentors=
  mentoring.may_read_mentoring(admin))` (`scholars.py:326`) and no `names_only`. For a mentor login that would
  hand back their own note nameless; the GET uses `as_mentor or may_read_mentoring` (`:285`) and `names_only=
  as_mentor` (`:304`). The POST must use the same two.

## The change

### Server

1. **One rule, `note_rights(admin, app)`** (in `views_admin/base.py`, beside `may_write_file`), returning
   `(kinds, may_mark_staff_only)`:
   - `may_write_file(admin, app)` -> `(MANUAL_KINDS, True)` (today, unchanged);
   - else `mentor_desk.assignment_for(admin, app.pk)` is not None -> `(('note',), False)`;
   - else `((), False)`.
   Manage is asked FIRST: a Manage holder costs no mentor query, and someone holding Manage AND assigned as mentor
   gets the Manage answer (a superset); there is never a second path. A View scholars holder who mentors this
   scholar gets the mentor answer on that scholar only (Q5).
2. **`AdminScholarActivityView`:** `mentor_methods = ('get', 'post')` (the ONLY scholar view to gain a mentor
   method). The POST asks `note_rights`: no kinds -> 403 (`_deny_role`, as today); then 409 `file_closed`;
   then a kind outside the caller's kinds -> 400 `bad_kind`; `internal: true` without `may_mark_staff_only` -> 400
   `staff_only_not_allowed` (a literal true is refused, never silently dropped); then `add_entry`. (As built: the
   409 comes before the 400s so Manage holders' answers stay unchanged; it only reaches callers who can already
   read the file.)
3. **`_file_for`** gains one keyword, `mentor_may_write=False`; only the activity POST passes True. With it, a
   caller in the mentor scope passes the unsafe-method refusal (`scholars.py:91-92`); the 404 for an unassigned
   or past mentor (`:89-90`) is untouched. Every other scholar POST keeps today's 403.
4. **Race with an End.** For the mentor path, re-check the open assignment inside `transaction.atomic()` with
   `select_for_update` on it before the insert (`log_own_session`'s pattern): an End that commits first refuses
   the note with the same 404.
5. **Author.** `actor_email = admin.email` as every row (the join key); served by NAME through `Actors` (never the
   email). Fix the POST reply (`may_see_mentors = as_mentor or may_read_mentoring`, `names_only=as_mentor`).
6. **Served flags.** `AdminScholarFileView.get` serves `can_write_activity = bool(kinds)` and a new
   `controls.can_mark_staff_only = may_mark_staff_only`, both from `note_rights` (drop the `writes and` guard for
   these two only; every other control stays off for a mentor). `scholars.controls` gains the parameter; both
   keep the "in maintenance" condition. Reuse the assignment `_file_for` already found (no second
   `current_assignments` query on the file GET).

**What an unassigned mentor gets: 404**, on GET and POST alike, as today and as the plan says. One answer for
"not your student", "no longer your student", "another organisation's file", "your own application" and "no such
id", so a mentor can never learn that a scholar exists by probing ids (`mentor_desk` docstring, `:11-13`).

### Web

- `ScholarActivity` gains `canMarkStaffOnly` (from `controls.can_mark_staff_only`); `ActivityComposer` draws the
  "Staff only" toggle only when it is true and otherwise sends `internal: false`. Both call sites on
  `page.tsx` (`:330`, `:360`) pass it. `lib/admin-api/scholars.ts:133` gains the field. Nothing is derived from
  `mentor_view` or a role (`roleIsDisplayOnly` floor untouched).
- **No new strings** (the composer, toast and "A mentor" wording exist). If Q3 is answered "explain", one line
  ("Your note is seen by the team.") is added in en / ms / ta (ta / ms via Sol).
- The mentor's desk (`/admin/my-students/[id]`) is unchanged: it shows no activity log by design
  (`mentor_desk.py:14-18`). Notes are written from the scholar file, where the mentor already reads the log.

## Switch or assignment? (owner Q1)

| | **A. A switch in the Mentor role, "Add activity notes", default on** | **B. Comes with the assignment (recommended for S5)** |
|---|---|---|
| What decides | a stored key on the person, AND a current assignment | a current assignment, made and ended by a Mentoring: edit holder |
| R6 "no implicit powers" | met in full: an org admin can switch it off and keep the person mentoring | met in spirit: the power follows a visible act (assigning) and stops with another (End); nothing comes from a role label. But no one can switch notes off without ending the mentoring |
| Matches today's mentor powers | no: reading the file, logging meetings and raising a concern all come from the assignment; this would be the Mentor role's first and only switch | yes: one rule for every mentor power |
| Build | a new v2 key; `effective_v2` taught to read a mentor login (today "anyone else -> nothing", `staff_permissions_v2.py:328`); a Mentor box in the Permissions editor; en / ms / ta strings (Sol); a **data step** storing it on every current mentor (default on must be stored, or it is implicit again) | none of that |
| Size | ~8 h, plus a data step on the owner's yes | ~3.5 h |

**Recommendation: B now, and give the Mentor role its switches all together** (view the file, log meetings, add
notes; default on) when roles become stored memberships (S6b), so the Mentor role gets one coherent set rather
than one odd switch. Logged as debt (below) so it is not lost.

## Tests

- **Access manifest** (`tests/access_manifest.json`, activity POST row, `:3507-3520`): `mentor_a` joins `allow`.
  Add callers to `access_world.py` (a `MENTOR_CALLERS` tuple, like `SCHOLAR_CALLERS`): `mentor_assigned_a` (=
  `mentor_a`), `mentor_unassigned_a` (an organisation-A mentor with no assignment), `mentor_past_a` (assignment to
  student A ended), and `staff_mentor_view_a` (View scholars, mentoring student A). New
  `test_mentor_notes_open_by_assignment` over the activity POST: assigned 201; unassigned 404; past 404;
  `staff_mentor_view_a` 201 (Q5); org admin B 404. And over EVERY other scholar write pair (`SCHOLAR_WRITE_PAIRS`
  less the activity POST): every mentor caller still refused (404 unassigned / past, 403 assigned).
- **Shape refusals** (`test_mentor_scholars.py`): an assigned mentor posting `call` / `meeting` / `email` -> 400
  `bad_kind`; `internal: true` -> 400 `staff_only_not_allowed`; nothing written. The note's row: `internal`
  false, `actor_email` the mentor's; the GET serves it to the mentor by name with no address, to a Mentoring
  reader by name, to a View holder without Mentoring as `kind: 'mentor'` with no name (Q4); a team member who
  mentors is named to all. A mentor on a closed file -> 404. The race: an End between the check and the insert
  refuses with 404 (simulated, as `log_own_session`'s test).
- **Declared flips (never silent):** `test_every_write_is_refused` drops the activity POST and asserts it 201;
  `test_a_reviewer_who_mentors_reads_their_student_and_writes_nothing` becomes "... writes a note and nothing
  else"; `test_mentor_denied_everywhere.ALLOWED` gains the per-scholar activity POST in the comment block as the
  reads are (it answers 404 to the sweep's id).
- **Nobody-changes pin** (`test_s5_nobody_changes.py`): for every caller in `JWT_ROLES`, `SCHOLAR_CALLERS`,
  `WRITERS_WITHOUT_A_READ` and `PAYMENT_CALLERS`, the activity POST answer and the served `can_write_activity`
  equal a frozen copy of today's rule (`may_write_file`), and `can_mark_staff_only` equals `can_write_activity`;
  the ONLY differing cells are the mentor callers, listed by name. `test_scholar_files_open_by_switch` stays green
  unchanged (its callers are not mentors).
- **Served equals the door:** for every caller above, `controls.can_write_activity` == (POST of a note is 201) and
  `controls.can_mark_staff_only` == (POST with `internal: true` is 201). One function serves both, so no web
  mirror and no drift test is needed.
- **Pins kept green:** `courses/tests/test_role_is_display_only.py` (no label read added; `note_rights` asks the
  assignment, not `role`), `test_mentor_no_staff_emails.py`, `test_activity_people.py`, the file GET query budget
  for a mentor (must not rise: reuse the assignment).
- **Web:** `ScholarActivity.test.tsx`: the toggle is drawn with `canMarkStaffOnly`, absent without it and the save
  sends `internal: false`; `readOnly` still draws no composer. A page test: a `mentor_view` file with
  `can_write_activity: true` draws the composer on both call sites.

## Debt

- **Touches:** none closed. `mentors_now` and `is_mentor` still read the stored label (`models_staff.py:270-300`,
  e.g. `role not in STAFF_MENTOR_ROLES` keeps a `finance` row from mentoring): already the KIND reads pinned in
  `test_role_is_display_only`; S6 / S6b retire them. S5 adds none.
- **New, `TD-NEW-S5a` (low):** the Mentor role has no switches; every mentor power (read the file, log meetings,
  raise a concern, add notes) comes from the assignment. Give the Mentor role its switch set, default on, when
  roles become stored memberships (S6b). Only if Q1 = B.
- **New, `TD-NEW-S5b` (low, only if a student view of the log is ever built):** a mentor's notes are not "Staff
  only", so such a view would show them to the student; decide then.

## Size, freeze-safety, data

| Step | Hours |
|---|---|
| Server: `note_rights`, the view, `_file_for` keyword, lock, reply fix, served flags | 1.0 |
| Server tests: matrix callers, shapes, flips, nobody-changes, served = door | 1.25 |
| Web: prop, toggle, types, tests | 0.5 |
| Docs: decisions entry, CHANGELOG, role matrix, debt | 0.25 |
| Review round and fixes (auth: Opus adversarial review) | 0.5 |
| **Total** | **3.5** (plan ~3). Option A: ~8 plus a data step |

**Freeze-safe:** no schema change, no data step, no money, no new strings (unless Q3 says "explain"), one view
gains one method. **Data step: none** (option B). The phone check names the gain: "mentors can now add a note".

## OWNER: questions (plain words, with a recommendation each)

1. **Who can turn a mentor's notes off?** Either an organisation admin gets an "Add activity notes" switch on each
   mentor (on by default), or a mentor can add notes simply because they are that scholar's mentor, and the power
   stops the moment the mentoring ends. *Recommended: the second, for now.* Everything else a mentor can do
   already works this way. Mentors get a proper set of switches all together when we store who is in which role
   (S6b). The switch now would cost about 5 more hours and a data step.
2. **What can a mentor write?** Plain notes only, not calls, meetings or emails. *Recommended: notes only.* The
   screen only writes notes anyway, and meetings already have their own log on the mentor's page.
3. **"Staff only" notes.** A mentor cannot mark a note "Staff only", and cannot see staff-only notes. *Recommended:
   yes, keep it so.* A mentor is not staff, and could not read their own note back. No extra wording on screen.
4. **Whose name shows on a mentor's note?** Team members who can see the Mentoring tab see the mentor's name.
   Others who read the file see "A mentor", as they do today for anything a mentor did. *Recommended: keep today's
   rule.*
5. **A team member who mentors and can view scholars.** Someone in the Admin role with "View scholars" but not
   "Manage scholar files", who is also that scholar's mentor, can add notes on that one scholar, like any mentor.
   *Recommended: yes.* The power follows the mentoring, whoever the person is. The lead counts how many people
   this is (count 3 below).

## Production counts (read-only, lead fills; counts only, no PII)

```sql
BEGIN READ ONLY;
-- 1. mentors with at least one open assignment, by login kind (mentor login vs team member who mentors)
SELECT pa.role = 'mentor' AS mentor_login, count(DISTINCT pa.id) FROM partner_admins pa
  JOIN mentors m ON m.id = pa.mentor_id AND m.deactivated_at IS NULL
  JOIN mentor_assignments ma ON ma.mentor_id = m.id AND ma.ended_at IS NULL
 WHERE pa.is_active GROUP BY 1;
-- 2. open assignments in total
SELECT count(*) FROM mentor_assignments WHERE ended_at IS NULL;
-- 3. Q5: team members who mentor now, hold View scholars and not Manage scholar files
SELECT count(DISTINCT pa.id) FROM partner_admins pa
  JOIN mentors m ON m.id = pa.mentor_id AND m.deactivated_at IS NULL
  JOIN mentor_assignments ma ON ma.mentor_id = m.id AND ma.ended_at IS NULL
 WHERE pa.is_active AND pa.role <> 'mentor' AND jsonb_typeof(pa.permissions) = 'array'
   AND pa.permissions ? 'scholars' AND NOT pa.permissions ? 'scholars.approve';
-- 4. manual activity rows by kind (does anyone write call / meeting / email today?)
SELECT kind, internal, count(*) FROM student_activity WHERE kind <> 'system' GROUP BY 1, 2 ORDER BY 1, 2;
COMMIT;
```

| # | Result (lead fills) |
|---|---|
| 1 | |
| 2 | |
| 3 | |
| 4 | |

## Out of scope

Thank-you `scan_result` / raw text (Q4: not raised). Editing or deleting notes (no one can today). A note from the
mentor's desk page. Mentor switches (S6b, or Q1 = A). Retiring `finance` (S6).

## Risks

- A wider mentor door than intended: only the activity POST gains a mentor method; the sweep and the matrix prove
  every other write still refuses.
- A note written after the mentoring ended: the in-transaction re-check closes it.
- A mentor's own note coming back nameless: the POST reply fix, tested.

## Build order

1. Owner rulings Q1 to Q5; the lead fills the counts.
2. Server: `note_rights`, the view, `_file_for` keyword, lock, reply fix, served flags.
3. Tests: matrix callers, shapes, declared flips, nobody-changes, served = door.
4. Web: prop, toggle, types, tests.
5. Docs: decisions entry (after the rulings), CHANGELOG, `docs/scholarship/role-matrix.md` mentor row, debt.
6. Gates, then a fresh review plus an Opus adversarial review (auth).

## Gates

- api: full pytest on `/Users/elanjelian/.venvs/halatuju-py311`; `test_access_matrix`, `test_mentor_scholars`,
  `test_mentor_denied_everywhere`, `test_role_is_display_only`, `test_activity_people`, the M3 / S4 nobody-changes
  tests green unchanged.
- web: `tsc`, lint, vitest (`ScholarActivity`, `roleIsDisplayOnly`); mobile-check on the scholar file as a mentor
  (`.env.local` symlinked in the worktree).
- No budget, floor or ledger raised.

## Phone check (proposed)

1. As a mentor: open your scholar's file, add a note; it shows with your name; no "Staff only" toggle; no other
   control appears.
2. As someone with the Mentoring tab: the note shows with the mentor's name. Without it: "A mentor".
3. End the mentoring: the mentor can no longer open the file.

## File budget

About 12 files: api 4 (`views_admin/base.py`, `views_admin/scholars.py`, `scholarship/scholars.py`, maybe
`activity.py` docstring) + tests 5 (`access_world.py`, `access_manifest.json`, `test_access_matrix.py`,
`test_mentor_scholars.py`, new `test_s5_nobody_changes.py`); web 4 (`ScholarActivity.tsx`,
`ScholarActivityParts.tsx`, `scholars/[id]/page.tsx`, `admin-api/scholars.ts`) + 1 test; docs 3.
