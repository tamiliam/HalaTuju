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
Contract, Letters, Activity and the thank-yous answer 404**, the same as a scholar who is not theirs. Admins, including an admin
who also mentors, are unchanged.

## Part 1: the doors (mentor-only caller, before -> after)

| Door | Before | After |
|---|---|---|
| Scholars list | 200, every column | 200, without status / sub-state / hold / pending review / next due / last activity; each row gains the phone; the hold and sub-state filters are ignored; search by name, #id, email or phone, never the IC; sort by name, CGPA or #id only; "Mentor concerned" counts only concerns they logged |
| File (Overview) | 200, full file | 200, `MENTOR_FILE_KEYS` + email and phone; controls all off except the activity note, no close refusal, no money read |
| Results GET | 200 | 200 (owner, 11 Dec) |
| Result review POST | 403 | 403 |
| Mentoring GET | 200, every note | 200, own meetings in full, others date + how, own concerns only, no end reason |
| Meeting log POST (Scholars) | 403 | 201 for their own current scholar, a mentor login included (review M1); 404 for another mentor's scholar or an ended mentoring |
| Assign / change mentor / end / mark handled | 403 | 403 |
| Growth, Surveys | 200 | 200 |
| Activity GET | 200 | 404 |
| Activity note POST | 201 | 201 (S5's path, unchanged) |
| Money, Contract | 200 | 404 |
| Letters list, letter PDF | 200 | 404 |
| Letters send / preview / resend | 403 | 403 for a mentor login (refused before the file), 404 for a team member who mentors |
| Thank-you messages (on Overview) | 200 read-only | 404 (owner, review L4) |
| Any door, `mentor.assigned` off | 403 | 403 |
| `/admin/role/` | no key | `mentor_scholars` true / false |

## Part 1 deviations from the reviewer

- Activity is hidden for reading (404) but a mentor may still ADD a note there (the brief keeps the S5 write).
- RESOLVED (review round 1, owner): a mentor login logs meetings from Scholars too. `AdminScholarMentoringSessionsView: ('post',)` is in `test_mentor_desk`'s closed list; the write is `mentor_desk.log_own_session`, which reads only My students' form fields.
- An admin who mentors but lacks `mentoring.edit` still cannot log from the Scholars tab (admins unchanged); My students must stay until part 3 settles this.
- A mentor's Mentoring tab hides the end reason and who ended a past mentoring (My students never showed history).
- RESOLVED (review round 1, owner): the thank-you messages are hidden from a mentor (404, like Money and Letters; they name the sponsor and the decision, which a mentor does not need). The mentor reading left `test_query_budgets.THANKS_BUDGETS` and its record left `code-standards.json` (a narrowing).
- The list ignores the hold and sub-state filters for a mentor instead of refusing them.

## Review round 1 fixes (11 Dec 2026)

- M1: a mentor login logs a meeting from the Scholars Mentoring tab (own current scholar only; switch off 403; another mentor's scholar or ended 404; no field beyond My students' form is read).
- M2: a mentor's list search matches name, #id, email and phone, never the IC.
- L1: a mentor's file controls are all off except the activity note, with no close refusal and no `has_live_money` read.
- L2: a mentor's "Mentor concerned" (row, tile and filter) counts only concerns they logged, never a previous mentor's.
- L3: a mentor sorts only by name, CGPA or #id; any other key falls back to name.
- L4: thank-yous hidden from mentors (see above).
- L5 and N1: tests for a real phone value and a blank one, the ignored sub-state filter, an admin who mentors (every note, the full history, the `/me` flag true with the admin's file).
- N2: the unreachable mentor branches in the letters read and the file payload are removed.
- Review round 2 (fresh Opus, 11 Dec 2026): SHIP. Its one LOW, L-a, is done: the thank-you review POST also answers 404 to a team member who mentors (was 403), the same as the read. Part 2 caution (N-a): the web narrows a scholar's file on the file's `mentor_view`, never on the `/me` flag `mentor_scholars` (that flag is true for an admin who also mentors; it only shows the menu entry).
- Web, for part 2: the Overview still mounts the thank-you card and the compact activity list for a mentor; both reads now answer 404, so part 2 must not draw them on `mentor_view`.

## Phone check (with part 2)

1. As a mentor: Scholars shows only your scholars, with Call and Log a meeting; no hold or status columns.
2. Open a scholar: Overview, Results, Mentoring, Growth and Surveys only; no thank-you card; another mentor's meeting shows date and how only.
3. Log a meeting with the concern tick from the Mentoring tab; it shows in full for you.
4. As an admin who also mentors: every tab and control as before.
