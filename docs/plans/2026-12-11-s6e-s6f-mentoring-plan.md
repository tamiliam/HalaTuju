# S6e, S6f and the mentoring pages: plan (DRAFT)

**Status: DRAFT, 11 Dec 2026. Docs only: nothing here is built.** Written on the laptop for the lead, from the
owner's own words of 10 Dec 2026 and the S6d hand-over notes (`docs/plans/s6d-deploy-order.md`). Every person
is "they". No names, ICs, emails or phones.

## 1. The owner's rules (apply to every part below)

- "Mentoring process similar to reviewing process; consistency is key." Where mentoring differs from
  reviewing, the difference is listed for the owner, one line each, with the reason.
- "Mentor is a role, like reviewer, like admin." One category of mentors, as there is one category of
  reviewers. Some reviewers hold QC; some mentors will hold Super mentor. "Do not complicate."
- No "staff" on screen. Team members hold the roles admin, reviewer and mentor. Where "staff" meant admins it
  becomes "admin". Where it meant every team member, the string is listed for the owner, never guessed.
- Merge, do not add: "merge Scholars and mentors together into one, just like Applications and Reviewing is
  one. Mentoring is part of Scholar management."
- A mentor who opens Scholars sees only the scholars assigned to them (as a reviewer sees only their own
  applicants), and only mentoring matters.
- Super mentor: "similar to QC". Sees all mentees and handles what mentors escalate (example from the owner:
  a mentor finds a scholar needs about RM200 of welfare help; the super mentor reviews it and recommends
  further action). The switch exists since S6d part 3c: OFF, "Not active yet", no power anywhere.

## 2. Where things stand today (main d9f1193e2)

| Page | Who | What it does |
|---|---|---|
| My students (`/admin/my-students`, list + file) | a current mentor | Simple cards: contact, latest result, help asked. Own meeting notes in full, other mentors' meetings as date + how. Log a meeting, Call, "I am worried about this student". |
| Scholars (`/admin/scholars`, list + file) | admins; a mentor sees own scholars only, read-only | Table with 6 tiles and 11 filters. Full file. Mentoring tab, Mentor column and 3 mentoring filters only for holders of the Mentoring key. Assign / change / end a mentor, log a meeting, mark a worry handled. |
| My Bursary, Mentoring tab | the scholar | Mentor's name, area, languages, About, Email, Call if shared; start date; meetings as date + how only. Never notes. |

Known gaps carried from S6d:
- **Privacy:** a mentor on the Scholars file sees every meeting note in full, other mentors' too, while My
  students shows others' as date + how only. On live a mentor can also open Money, Contract and Letters
  (read-only, own current scholars; allowed by S1-h "every tab, read-only"). Owner ruling 10 Dec: narrow it in
  S6e.
- **Menu:** the /me `mentoring` flag follows `mentors_now`, not the switch, so a switched-off mentor still
  sees "My students" (every door there refuses). It lives in `AdminRoleView`, which this lane may not touch
  (s6d-deploy-order.md, part 4 deviations).
- **Worries have no owner.** A mentor ticks "worried"; it shows as "Mentor concerned"; anyone with Mentoring
  edit may mark it handled. There is no place to say "needs RM200" and no one whose job it is.
- The old "staff mentor" link (`staff_mentor.py`, sprint 7d, 1 Nov) gives no extra power today and is
  worded around "staff".

## 3. S6e: one Scholars page for mentors (My students merged in)

One sprint in three parts. About 30 files, about 400 new lines, about 800 lines removed. **No database
change.** It is privacy work, so an Opus adversarial review and the owner's phone check come before it goes
live.

### Step 0: the picture (before any UI code)

A canvas/Stitch board of the Scholars list and file **as a mentor sees them**, next to the same pages as a
reviewer sees Applications, so the owner can check "identical". It shows: the filtered list, the mentor row
buttons, the file with mentoring-only tabs, the Log a meeting sheet with the worry tick, and the menu
without "My students". Owner says "picture ok" before part 2 starts. (Current pages board for reference:
https://claude.ai/artifact/Nf6WeRJJ6A1RSjrTzAzyqg)

### Part 1: server (Opus builds: privacy)

- **Mentoring matters only.** On the Scholars file, a mentor (no admin key for Scholars) reaches the parts
  the owner approves in question Q1 and nothing else. Money, Contract and Letters answer 404 to them, as an
  unassigned scholar does. Admins are unchanged.
- **Narrow read** (TD-NEW-s6e-mentor-scholars-read-narrow): the file's mentoring payload gives a mentor full
  notes only for their own meetings; other mentors' meetings come as date + how only, as on My students
  today. Admins with the Mentoring key are unchanged.
- **Write from Scholars:** log a meeting (with the worry tick) and add an activity note from the Scholars
  file, using the same rules as the My students doors (`mentor_desk.mentor_of` decides; the
  `mentor.assigned` switch off means every door refuses 403, as in S6d).
- **List row data** for the mentor buttons (Log a meeting, Call when the scholar shared a phone) in the
  Scholars list payload, mentor view only.
- **Menu flag:** "My students" leaves the menu; the mentor's Scholars entry shows when `mentor_of` says so,
  so the switch-off case is fixed by the removal. See lead question L1 on `AdminRoleView`.
- Tests: the access matrix rows for a mentor on every Scholars door (own scholar, other mentor's scholar,
  switched off, ended assignment); the date + how filter on mixed meetings; 404 on Money / Contract /
  Letters for a mentor.

### Part 2: screens (Sonnet builds, after "picture ok")

- Scholars list, mentor view: their scholars only, with Log a meeting and Call on each row, as on the My
  students cards. Tiles and filters a mentor cannot use are hidden.
- Scholars file, mentor view: only the approved tabs; Mentoring tab gains the worry tick and Log a meeting.
- Links: the Programmes page and the Overview pending cards point to Scholars, not My students.
- Wording: mentoring strings that say "staff" become "admin" where they mean admins; the rest are listed
  for the owner (en / ms / ta; ms and ta go to Sol, never to the owner).

### Part 3: removal (Sonnet builds)

- Delete the My students pages and their server code: `admin/my-students` (list + file),
  `components/mentor/MyStudents.tsx`, `MyStudentFile.tsx`, the My students parts of `mentorBits.tsx`,
  `admin-api/mentorDesk.ts`, `views_admin/mentor_students.py`, their URLs, tests and access-checklist
  entries. `LogMeetingSheet.tsx` moves to the Scholars file. `/admin/my-students` per question Q2.
- `mentor_desk.mentor_of` stays: it is the gate every door asks.
- Follow-ups from the part 1 reviews (dead code, clear in part 3): the `as_mentor` branch of the Activity GET
  (`views_admin/scholars.py`, unreachable now that the read answers 404 first) and the unused `names_only`
  parameter of `letters.admin_dict`.

### Files likely touched (S6e)

Server: `views_admin/scholars.py`, `views_admin/mentor_students.py` (removed), `views_admin/note_rights.py`,
`views_admin/base.py`, `views_admin/my_programmes.py`, `mentoring.py`, `mentoring_read.py`, `mentor_desk.py`,
`my_pending.py`, `urls.py`, tests (`test_mentor_desk.py`, `test_mentoring.py`, `test_s6d3b_mentor_assigned.py`,
`access_world.py`, `test_team_tables_matrix.py`, a new `test_s6e_mentor_scholars.py`).
Web: `admin/scholars/page.tsx` + `[id]/page.tsx` and tests, `admin/my-students/*` (removed),
`components/mentor/*`, `components/admin/ProgrammesLanding.tsx`, `PendingCards.tsx`, `lib/navigation.ts`,
`navigationTypes.ts`, `lib/admin-api/mentorDesk.ts`, `messages/{en,ms,ta}.json`, the navigation and i18n
tests. About 30 files changed, plus deletions.

### S6e risks

- **Privacy leak through a side door.** The file has many sub-doors (tabs, documents, activity). Each one
  needs a mentor row in the access matrix; the Opus review hunts for one that still answers.
- **Admin who is also a mentor.** Their admin keys keep working when their mentor switch is off, as for an
  admin who is also a reviewer. Tests pin both ways round.
- **Lost bookmarks and links** to `/admin/my-students` (emails, pending cards). Q2 decides.
- **Removal breaks a hidden caller.** `mentor_desk` is imported by about 12 server files; part 3 keeps the
  gate and removes only the My students views. Full suite before hand-back.

## 3a. Scholar pages redesign (owner, 11 Dec 2026): replaces part 2's picture

Picture: https://claude.ai/artifact/BSknxUjvUvVLGMRVLW6TPU. The owner agreed all six recommendations:
(1) the Overview tiles open the Scholars list already filtered; (2) Results fold into the file's Profile tab;
(3) Growth and Surveys fold into Mentoring; (4) a mentor does NOT see status (hold, probation);
(5) a mentor does NOT see the spending chart; (6) "Last activity" leaves the list.
Two widenings for mentors, approved by the owner the same day: a mentor sees "About this scholar" (the
anonymised sponsor profile) on Profile, and the results-due date (list column and header, overdue shown).
Next with the owner: the mentoring details. Part 1 changes this needs are listed for Wipe Guard before any build:
- List: dropdown filters (status, results standing incl. overdue, mentoring, mentor, intake) and the 7 columns;
  new sorts (year / funded since, results due, last met); a mentor's allowed sorts gain results due, year, last met.
- Mentor list rows and file: serve `next_due` again (approved widening), add `last_met` (their own meetings).
- Mentor file: serve the anonymised sponsor profile text (approved widening); nothing else from the sponsor side.
- Overview: a new `scholars` section key (tiles + mentoring row), customisable, gated by the Scholars key; the
  list's summary tiles go.
- Sponsorship tab (admin): a per-scholar sponsors + interactions read (new aggregation); thank-yous move here.

Goal: a modern, clean Scholars area built on the Applications framework, so mentoring fits in.
One list for admins and mentors, no actions in the list, a strong header on the file, few tabs.

#### 1. Programme Overview gets a "Scholars" section (tiles leave the Scholars page)

- New customisable section key `scholars` (Shown/Hidden + order in "Customise", like funnel/money).
  Served only to holders of the Scholars key (mentors do not see the Overview today).
- Row 1 "Scholars": In programme 65 · On track · Probation · On hold · Ready to close · Underperforming · Results overdue.
- Row 2 "Mentoring" (only with the mentoring read door): No mentor · Asked for help · Mentor concerned · Not met in 60 days (NEW, optional).
- Each tile opens the Scholars list already filtered (the pending cards on /admin already do this; today's
  Overview tiles do not link: a small deviation to approve).

#### 2. Scholars list: one table, Applications-style filters

- Header: title "{gift} Scholars" (like "{gift} Applicants"), subtitle = count ("65 scholars").
- Filters are dropdowns, as in Applications, with removable chips for anything set from a link:
  - Status: All statuses / On track / Probation / On hold / Ready to close / Closed (admin only)
  - Results: All results / Performing / Underperforming / Failing / Awaiting review / No result yet / Overdue
  - Mentoring: Anyone / No mentor / Asked for help / Mentor concerned (admin; a mentor gets "Asked for help" only)
  - Mentor: Any mentor / (names) (admin only)
  - Intake: All intakes / 2025 / 2026 (helps once there are several cohorts)
- Search, same box as Applications: admin "Search by name, NRIC, phone or email…";
  mentor "Search by name or application no." (the server never matches the IC for a mentor).
- Columns (7, was 8):
  1. Scholar (sortable): name, #id under it; chips "Asked for help", "Mentor concerned"
  2. Course & institution: course, institution under it
  3. Year (sortable): "Year 2 · since 03-2025" (funded since; semester if known)
  4. Status (sortable, admin only): On track / Probation / On hold / Ready to close / Closed pill
  5. Latest result (sortable by CGPA): "3.42" + standing word coloured (Performing / Underperforming / Failing / Awaiting review / No result yet)
  6. Results due (sortable): date; red "Overdue 12 days"
  7. Mentor (sortable by last met, admin only): mentor name, "Last met 02-12-2026" under it; "No mentor" in amber
  - Dropped: "Last activity" (moves to the file's Activity tab); separate "Standing" column (merged into Latest result).
  - Mentor sees columns 1, 2, 3, 5, 6 plus "Last met" in place of Mentor.
- Rows: the whole row opens the file. No assign, no call, no buttons. Mobile: hairline rows like Applications, Filters + Sort sheet.
- Prev/next carried into the file (as Applications).

#### 3. Scholar file: strong header + 5 tabs

Header card (everyone):
- "‹ Back to scholars" · Previous · "4 of 65" · Next
- Name (h1) + #id, pills: Status (admin only), Standing, "Asked for help", "Mentor concerned"
- Facts row (icon facts): Gift · intake | Course | Institution | Year 2 of 4 · since 03-2025 | Latest CGPA 3.42 | Mentor: name / No mentor | Results due 31-01-2027
- Contact strip: phone (Call), email (Email) — calling lives HERE now (owner point 4)
- Right-hand buttons: admin "View application", "Change status" (opens the old maintenance controls in a sheet);
  mentor "Log a meeting" (primary)

Tabs (was 9: Overview, Results, Money, Contract, Letters, Mentoring, Surveys, Growth, Activity):
1. **Profile** (everyone; boxes hidden per role like the application page)
   - About this scholar: the SAME profile sponsors read (note: "This is what sponsors see"), reference S-XXXXXX
   - Studies: course, institution, intake, study length, expected end
   - Results: term-by-term CGPA list with slips + small CGPA trend; "Review" for admins (Results tab folds in here)
   - Asked for help with (from the application)
   - Contract (admin only): status, signed date, View PDF
   - Letters (admin only): sent letters, resend
2. **Sponsorship** (admin only; money)
   - Award: Award · Paid to date · Remaining (tiles)
   - Disbursements table: Date · Payment run · Amount · Status · Reference
   - Spending: the same SpendingCard sponsors see (released vs promised bar, category donut)
   - Sponsors: who funds this scholar, since, amount
   - Sponsor interactions timeline: updates and statements sent, thank-you messages (approve/reject here), sponsor notes
3. **Mentoring** (admins with mentoring read; the scholar's mentor)
   - Mentor card: name, since; admin Assign / Change / End
   - Meetings timeline; "Log a meeting" (with "I am worried" tick); others' meetings date + how only for a mentor
   - Concerns (Mark as handled: admin)
   - Growth plan (was Growth tab), Surveys (was Surveys tab)
   - Later: escalations (S6f), welfare requests (S6g)
4. **Activity** (admin only): the log + notes (a mentor may still add a note from Mentoring)

Mentor sees: header (no status, no View application) + Profile (About, Studies, Results, Asked for help) + Mentoring.

### 3a mentoring details (owner, 11 Dec 2026; canvas row "Mentoring details", boards M1 to M6)
The owner agreed every recommendation:
- **Rhythm:** a mentor meets each scholar at least every 60 days. It is a per-programme setting (a new
  `ScholarshipCohort` field, default 60). It drives the "Meeting due" to-do card, the Overview tile "Not met in 60 days"
  and the strip at the top of the Mentoring tab (last met, next due, agreed next step).
- **Handover:** a new mentor reads an earlier mentor's meetings as date and how only, plus a short handover note
  written when the mentor changes (a new field on the assignment; written by whoever makes the change).
- **Super mentor (S6f):** reads every note, in full, for every scholar with a mentor in the organisation, like QC.
- **Growth task:** a mentor may mark their own scholar's Growth task as reviewed, with a comment the scholar sees.
  This is a new mentor write door; admins keep theirs.

Also in the pictures:
- The "I am worried" tick becomes a "Raise a concern" toggle with a kind (Study, Welfare (money), Family, Other).
  Welfare adds an amount and what it is for. This is S6f; S6e keeps today's tick.
- Mentor to-do cards on the Overview (Meeting due, First meeting, Asked for help, Results overdue) copy the
  reviewer's to-do cards. A mentor sees only these cards, never the programme sections.
- Meetings are never edited or deleted. The scholar's own Mentoring tab does not change.

Consequence for S6e: it now has **one migration** (the cohort rhythm field and the assignment handover note, both
additive and nullable or defaulted), not "no DB change".

### 3a conditions from Wipe Guard (11 Dec 2026)
- Record both widenings in `docs/decisions.md` as owner rulings dated 11 Dec, in the commit that makes them.
- Change `access_manifest` in the same commit as the code that serves the new fields. Tests pin exactly what a mentor gets:
  - the profile text (`anon_markdown`) and nothing else from the sponsor side (no name, id, email, amount or link);
  - `next_due`;
  - `last_met` from the mentor's own meetings only, with no leak through sorting by last met.
- "Anonymised" is a server guarantee: `anon_markdown` is written by the server (`profile_engine`, redaction prompt),
  and an admin reviews it before it is published. No sponsor or scholar types it.
- Landing: keep building on the S6e branch as it is (no rebase, no force). At landing, make `land/<name>` on the
  lead's base sha, merge the head in as a merge commit, then re-run the Overview tests there (#90 adds Overview code).
- Serve the profile to a mentor only when it is published, through the one home of the rule sponsors are served by (never a copy). A draft or unreviewed profile shows the mentor nothing; a test pins that.
- Opus build, Opus adversarial review aimed at what mentors can see, and a phone check with a mentor account.
- Never raise a query budget: if `last_met` presses one, ask Wipe Guard.
- The one home is `pool.profile_published(application)`, a single function in `pool.py`. `is_pool_eligible` and the mentor file read it. `access_manifest.json` stays route-level; the field pins live in tests (Wipe Guard, 11 Dec).
- Sponsor side (owner, 12 Dec 2026): "Why should the sponsor not see the scholar he sponsored?" A sponsor's view of their own scholar is NOT hidden, so S6e makes no sponsor-side change. The pool detail is already published-only (it reads `display_pool_queryset`). One edge is left. After a reopen that ends without the profile being published again, a new unchecked write-up could reach the "my scholars" page. That edge is the lead's TD-NEW sponsor-my-student-anon-unpublished. If it is ever fixed, the likely shape is "keep showing the last checked text", never hiding it.

### Part 1b must also (Wipe Guard, 12 Dec 2026)
- Remove the `api/v1/admin/sponsorships/` entry ("the list route is read by no screen") from `halatuju_api/apps/courses/tests/test_route_web_callers.py` once the Sponsorship tab's Sponsors block calls it.
- Remove the TEMPORARY S6e Growth-review reason (`scholars/<int:pk>/development/<int:mid>/review/`) from the same file once the review screen calls it.
- Make `reference` optional on the web's `ScholarMoney` releases type (`halatuju-web/src/lib/admin-api/scholars.ts`): since part 1a-E the Money door sends it only to a reader holding the payment runs read (owner ruling 1, 12 Dec 2026).

### Part 1c must (1a adversarial review round 1, 12 Dec 2026)
- **(a) Staff who mentor, in scope 'all'.** A staff seat that holds the Scholars key in scope 'all' AND has a current mentor assignment is not treated as a mentor on the Scholars door: `views_admin/scholars.py` `_as_mentor` is true only in scope 'mentor'; `development.py` (about lines 353-356) does the same; and `views_admin/mentoring.py` sessions POST sends every 'all' caller to `mentoring.log_session`. So a custom seat with Scholars but without `mentoring.view` / `development.view` who mentors gets 403 on their own mentee's Mentoring tab and on the Growth GET and review POST, and the meeting they log is a staff entry. Today My students covers them. Before 1c removes My students, mentor powers must be judged by `mentor_desk.assignment_for` in both scopes. Wipe Guard yes, 12 Dec 2026, with conditions:
  1. The mentor path adds powers for the CURRENT assignment's scholar only, and never more than a scope-'mentor' seat gets for that scholar. Where the seat's own keys already give more (for example `mentoring.view`), the keys' answer stands. The mentor path never narrows what a seat already had, and never reaches any other scholar.
  2. A meeting that seat logs for its own mentee is recorded as the mentor's entry; a meeting for anyone else stays a staff entry.
  3. The cards and the list must agree: the cards count current assignments only, like the list. Fixed in the same change, which folds in (b).
  4. Matrix pins: `admin_mentor`, `org_admin_mentor` and `reviewer_mentor`, each with a current mentee, an ended mentee and someone else's scholar; plus a custom Scholars-only seat that mentors.
  5. It lands in the same branch push as 1c's removal of My students, so no build has the removal without the fix. It goes into 1c's adversarial review by name.
- **(b) Card and list disagree for an admin who mentors.** `my_pending._mentor_cards` counts last met across every stint, while the list uses the current open assignment; and without the Mentoring read the list ignores `?mentor=` and `?rhythm=`, so the card opens the unfiltered list. Fixed together with (a) (condition 3).
- **(c) Noted, not fixed.** A mentor can partly infer "ready to close" or a pending review from a past `next_due` with a standing other than `not_submitted` (own scholars only). Accepted by Wipe Guard as low sensitivity (own scholars only); recorded, no fix.
- **(d) The list page decides "mentor view" partly by role name.** `halatuju-web/src/app/admin/scholars/page.tsx` (`asMentor = !readsAllScholars(role) && (effectiveRole(role) === 'mentor' || role?.mentoring === true)`) was there before 1b and 1b-list kept it. The server already trims the rows, so the web only picks columns, but it breaks "judge by key, never by role". With (a), the list serves its `scope` (`'all'` or `'mentor'`, plus whether the seat acts as a mentor for any row), and the web reads that instead.
- **(e) Small server gaps found by 1b-list.** The list serves no `intakes` (the Intake dropdown offers the years seen so far), and there is no Status sort (the plan's column 4 says sortable). Both are additive; add them with (d), or log them as TD-NEW if 1c runs long.
- **(f) The mentor's "Log a meeting" still uses the My students door.** 1b-file's header button and Mentoring tab call `logMyMeeting` (the My students server code). Before 1c removes My students, they must move to the Scholars Mentoring sessions POST, with the mentor-entry rule from (a) condition 2. Same push as the removal.
- **(g) Server gaps found by 1b-file.** The file payload serves no phone or email (the Call / Email buttons stay hidden), no `next_meeting_due` from the 60-day rhythm (the "Next due" fact stays hidden), no `mentor_concerned` (the pill stays hidden) and no intake. Each is additive and must be keyed the same way as the list: phone and email only where the seat may contact the scholar (`mentor_desk.contact_of` for a mentor), the rhythm and concern only with the Mentoring read or the mentor path. Add with (d)/(e), or log as TD-NEW if 1c runs long.
- **(h) Optional tidy-ups.** Prev/next across list pages (today it stops at the page edge); unused Overview strings left by 1b-list.
- **(i) A mentor's activity note from the Scholars file (1b web review, finding 1).** The server sends a mentor `controls.can_write_activity` and the activity POST accepts it, but the web draws the composer only inside the Activity tab, which a mentor never gets. Today My students covers it; once 1c removes My students it is a gap. Fix in 1c: a POST-only composer in the Mentoring tab when `can_write_activity` is served and `last_activity_at` is not; it never GETs the activity list. Page test for a mentor file. Same push as the removal.
- **Wipe Guard conditions on (f)-(h), 12 Dec 2026:**
  - (g) Phone and email are personal data. Serve them only to callers who already see contact details today: the scholar's assigned (current) mentor, or holders of the existing Scholars view key. No new path to contact details for anyone else. Tests: a mentor not assigned to the scholar gets no phone/email; the assigned mentor gets them. These tests are in the 1c review's scope. `next_meeting_due`, `mentor_concerned` and intake are fine as additive fields.
  - (f) The Scholars Mentoring sessions POST covers everything `logMyMeeting` does today: the same fields, the same rule that only the assigned mentor writes, and the same audit trail. Test: a mentor not assigned to the scholar is refused. It lands in the same push that removes My students.
  - (h) Only what stays inside S6e; anything else goes on the later list.
  - Query budgets are not raised. If a new field pushes a count up, fix the query.

### Part 1c-server: built (branch s6e-1c-server, 12 Dec 2026, not live)
- Done on the server: (a) + (b) the mentor path in both scopes, the mentor entry, cards and list on the current stint, `?mentor=<own id>` / `?rhythm=` for the path; (d) + (e) the list serves `scope`, `acts_as_mentor`, `mentee_ids`, `intakes` and a Status sort; (f) sessions parity with My students and the module-file equivalent; (g) `intake`, `next_meeting_due`, `mentor_concerned`, and phone / email for the current mentor or the case's Applications reader. Matrix pins in `halatuju_api/apps/scholarship/tests/test_s6e_mentor_path.py`. Rulings and the capability map: `docs/decisions.md`, 12 Dec 2026 "The mentor path in both scopes".
- The Applications read rule has two homes (`reads_application` and `_scoped_application`). `views_admin/base.py` is untouched in S6e; a test-only equivalence pin in `test_s6e_mentor_path.py` keeps the two in step until the one-home refactor, TD-975 (raised on main, bbea775b9).
- Owner ruling, 12 Dec 2026: a returning mentor sees the meetings they logged themselves in an earlier spell in full; meetings logged by other mentors or by the team stay date and how only.
- Left for 1c-web, in the same push: the web reads `scope` / `mentee_ids` instead of the role name (d), "Log a meeting" moves to the Scholars sessions POST (f), the mentor's note composer (i), then the removal of My students (web callers first, then its server code).

## 4. S6f: Super mentor powers and escalations

**Money-adjacent.** Order: owner questions first (Q4 to Q7), then the picture, then the build (Opus), then an
Opus adversarial review, then the owner's phone check before it goes live. One sprint in three parts. About
25 files. **Probably one database change** (an escalation record: who raised it, which scholar, what kind,
an amount if any, the super mentor's recommendation, status, times). The number is taken at build time from
the scholarship leaf on main.

### What it does (draft, pending Q4 to Q7)

- **Raise:** a mentor's "I am worried" on a meeting becomes an escalation with a kind (welfare, study, family,
  other) and, for welfare, an amount asked. The mentor sees its status on the scholar's Mentoring tab.
- **See:** a super mentor sees the Scholars list filtered to every scholar with a mentor in the
  organisation, mentoring matters only (the S6e view, not narrowed to their own), plus an Escalations filter.
  Like QC on Applications.
- **Handle:** the super mentor reviews an escalation and records a recommendation (for example "welfare
  help, RM200") or closes it with a reason. They never move money: a recommended payment goes to the people
  who already approve payments (Q4).
- **Show:** open escalations appear on the Overview pending cards for super mentors; recommended ones for the
  admins who act on them.
- **The switch:** `mentor.super` stops reading "Not active yet". Switching it off is never blocked (S6d 3c);
  open escalations simply wait for another super mentor. The access matrices gain its rows.
- Today's "Mark as handled" moves into the escalation (an escalation closed = the worry handled), so there is
  one way to clear a worry, not two.

### Parts

1. Server (Opus): the escalation record and doors, the super mentor scope, the switch made live, tests.
2. Screens (Sonnet, after "picture ok"): the escalation box on the Mentoring tab, the super mentor's list
   and filter, the pending cards.
3. Review and phone check: Opus adversarial review (scope, money wording, who can see the amount), then the
   owner on their phone.

### Files likely touched (S6f)

`staff_permissions.py` (`MENTOR_INACTIVE` emptied), `models/mentors.py` + one migration, `mentoring.py`,
`mentor_desk.py` (the super mentor scope), `views_admin/scholars.py`, a new `views_admin/escalations.py`,
`my_pending.py`, `urls.py`, tests; web: the Scholars file Mentoring tab, the Scholars list filter,
`PendingCards.tsx`, the Mentors switches tab (drop the tag), `messages/{en,ms,ta}.json`. About 25 files.

### S6f risks

- **Money creep.** An escalation must never become a payment by itself. Tests pin that no escalation door
  writes to payments or spending.
- **Seeing too much.** "All mentees" must stay inside the organisation and inside mentoring matters only.
- **The amount is sensitive.** Who sees it (mentor, super mentor, admins who pay) is part of the review.
- **A super mentor with no mentor switch.** Q6 decides; tests pin the answer.

## 4a. S6g welfare payments (after S6f)

- **A separate organisation welfare pot** with its own balance. Awards stay as signed: welfare is never taken
  from a scholar's award and never counts against it.
- **Where things live:** the payment lives under Payments; the request and the super mentor's recommendation
  live under Mentoring.
- **No new switch:** `payments_prepare` and `payments_approve` decide who prepares and who approves the payment.
- **When it is paid:** on the next monthly run, as a separate "welfare" line, not capped by the award.
- **S6f prepares for it:** the escalation record S6f adds should allow a later link to a payment (a nullable
  link added by S6g, or room for one), so S6g needs no change to S6f's meaning.
- **Gates:** Opus build, adversarial review, owner phone check (money). Likely one migration (the pot, its
  balance and the welfare line).
- **Status:** a plan section only. Nothing is built until the owner says build.

## 5. The mentoring pages redesign (everything the owner asked)

This is S6e parts 0 to 2 plus S6f part 2; it is not a separate sprint. In one place:
- One Scholars page for admins and mentors, as Applications is one page for admins and reviewers.
- A mentor's list is filtered to their scholars; their file shows mentoring matters only.
- The mentor's buttons (Log a meeting, Call, I am worried) live on the Scholars rows and file.
- The Mentor permissions tab looks identical to the reviewer's (done in S6d part 4, now live).
- The Super mentor sits under Mentor assigned students, as QC sits with Review assigned students.
- No "staff" on screen.
- The scholar's own My Bursary Mentoring tab does not change.

## 6. Deviations from reviewing (to list for the owner as they arise)

Carried from S6d (s6d-deploy-order.md, parts 3c and 4): seven one-line deviations, including the menu flag,
which S6e fixes. New ones expected in S6e and S6f, to be written up the same way:
- A reviewer reads every part of an applicant's file; a mentor reads mentoring matters only (owner ruling).
- QC reviews other reviewers' decisions; a super mentor handles mentors' escalations (owner's description).

## 7. Order and size

| Sprint | Parts | Size | Model | Gate before live |
|---|---|---|---|---|
| S6e | 0 picture, 1 server, 2 screens, 3 removal | ~30 files, no DB change | Opus (part 1), Sonnet (2, 3) | Opus adversarial review, owner phone check |
| S6f | questions, picture, 1 server, 2 screens, 3 review | ~25 files, one DB change | Opus (part 1), Sonnet (2) | Opus adversarial review, owner phone check |

S6e goes first: S6f builds on its mentor view of Scholars. Laptop work rides the release train through
side/laptop (release-train.md, Station and laptop); TD numbers come from the lead.

## 8. Open questions for the owner (recommendation first)

- **Q1. What parts of a scholar's file does a mentor see?**
  A (recommended): Overview (contact, latest result, help asked), Mentoring, Growth and Surveys. Money,
  Contract, Letters and Activity hidden.
  B: Mentoring tab only.
- **Q2. What happens to the old My students address?**
  A (recommended): it sends the mentor on to Scholars, so old links still work.
  B: it is removed and shows "not found".
- **Q3. The old "staff mentor" link (sprint 7d).**
  A (recommended): leave it as it is now; retire it in a later clean-up sprint.
  B: retire it in S6e part 3.
- **Q4. What may a super mentor do with an RM200-type request?** (S6f)
  A (recommended): review and recommend only; the payment goes through the existing payment approvals.
  B: approve a small amount themselves, up to a limit the owner sets.
- **Q5. Who may raise an escalation?** (S6f)
  A (recommended): the scholar's mentor, from a meeting.
  B: the mentor and any admin.
- **Q6. Must a super mentor also be a working mentor?** (S6f)
  A (recommended): they must hold the mentor role, but need not have scholars of their own.
  B: they must also have Mentor assigned students switched on.
- **Q7. Who is told when a super mentor recommends payment?** (S6f)
  A (recommended): admins who approve payments see it in their Overview pending cards.
  B: the same, plus an email.

### Owner answers (11 Dec 2026)

- **Q1:** A, plus the **Results** tab: a mentor sees Overview, Results, Mentoring, Growth and Surveys. Money,
  Contract, Letters and Activity are hidden (404), and the **thank-yous are hidden too** (review round 1, L4).
  The guard door (the closed list of mentor-login doors in `test_mentor_desk`) gets the meeting log: yes
  (review round 1, M1).
- **Q2:** A: the old My students address sends the mentor on to Scholars.
- **Q3:** A: the old "staff mentor" link stays for now and is retired in a later clean-up.
- **Q4:** A: a super mentor reviews and recommends only; the payment goes through the payment approvals.
- **Q5:** the scholar's mentor raises an escalation, from a meeting, naming its kind and, for welfare, an amount.
- **Q6:** A: a super mentor holds the mentor role and needs no scholars of their own.
- **Q7:** A: the pending cards of the admins who approve payments; no email.
- **The /me flag:** `AdminRoleView` gains ONE additive key, `mentor_scholars` (mentoring now with
  "Mentor assigned students" on; the same two tests as `mentor_desk.mentor_of`). Nothing else in that view changes.

## 9. Questions for the lead (not the owner)

- **L1.** The menu flag sits in `AdminRoleView`, off-limits to this lane. Removing My students in S6e may make
  the flag unused, but the Scholars entry for a mentor still reads /me. May S6e change `AdminRoleView`
  (one field), or should the lead's own lane make that one change?
- **L2.** S6f's database change: confirm the migration number at build time from main's scholarship leaf.
