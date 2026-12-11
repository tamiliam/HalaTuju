# S6e deploy order: a mentor on the Scholars page

S6e (11 Dec 2026; owner Q1 and the Results answer, same day). Plan: `docs/plans/2026-12-11-s6e-s6f-mentoring-plan.md`,
section 3. Sits after `docs/plans/s6d-deploy-order.md`, which must be live first (the `mentor.assigned` switch is
the gate every door below asks). No migration and no data step.

## Publish together: part 1 (server) WITH part 2 (screens)

Part 1 alone breaks the mentor's view of a scholar file: today's web still fetches Money, Contract, Letters and
Activity for a mentor and would show errors where those tabs were. Hold part 1 on `main` until part 2 is ready,
then publish both in one batch (`Services: both`). Part 3 (removing My students) goes later, on its own.

## The rule in one line

A mentor-only caller (no `scholars` key, mentoring now, `mentor.assigned` on) sees **Overview** (contact, latest
result, help asked), **Results**, **Mentoring**, **Growth** and **Surveys** of their current scholars. **Money,
Contract, Letters and Activity answer 404**, the same as a scholar who is not theirs. Admins, including an admin
who also mentors, are unchanged.

## Part 1: the doors (mentor-only caller, before -> after)

| Door | Before | After |
|---|---|---|
| Scholars list | 200, every column | 200, without status / sub-state / hold / pending review / next due / last activity; each row gains the phone; the hold and sub-state filters are ignored |
| File (Overview) | 200, full file | 200, `MENTOR_FILE_KEYS` + email and phone; controls all off |
| Results GET | 200 | 200 (owner, 11 Dec) |
| Result review POST | 403 | 403 |
| Mentoring GET | 200, every note | 200, own meetings in full, others date + how, own concerns only, no end reason |
| Meeting log POST (Scholars) | 403 | 201 for a team member who mentors; a mentor login still 403 (see below) |
| Assign / change mentor / end / mark handled | 403 | 403 |
| Growth, Surveys | 200 | 200 |
| Activity GET | 200 | 404 |
| Activity note POST | 201 | 201 (S5's path, unchanged) |
| Money, Contract | 200 | 404 |
| Letters list, letter PDF | 200 | 404 |
| Letters send / preview / resend | 403 | 403 for a mentor login (refused before the file), 404 for a team member who mentors |
| Thank-you messages (on Overview) | 200 read-only | 200 read-only (unchanged; question below) |
| Any door, `mentor.assigned` off | 403 | 403 |
| `/admin/role/` | no key | `mentor_scholars` true / false |

## Part 1 deviations from the reviewer

- Activity is hidden for reading (404) but a mentor may still ADD a note there (the brief keeps the S5 write).
- The Scholars meeting log is open only to a team member who mentors: a mentor login needs `AdminScholarMentoringSessionsView: ('post',)` added to `test_mentor_desk`'s closed list, which is the lead's call.
- An admin who mentors but lacks `mentoring.edit` still cannot log from the Scholars tab (admins unchanged); My students must stay until part 3 settles this.
- A mentor's Mentoring tab hides the end reason and who ended a past mentoring (My students never showed history).
- The thank-you messages on Overview stay readable to a mentor: hiding them means taking the mentor reading out of `test_query_budgets.THANKS_BUDGETS`, a guard ledger, so it waits for the lead.
- The list ignores the hold and sub-state filters for a mentor instead of refusing them.

## Phone check (with part 2)

1. As a mentor: Scholars shows only your scholars, with Call and Log a meeting; no hold or status columns.
2. Open a scholar: Overview, Results, Mentoring, Growth and Surveys only; another mentor's meeting shows date and how only.
3. Log a meeting with the concern tick from the Mentoring tab; it shows in full for you.
4. As an admin who also mentors: every tab and control as before.
