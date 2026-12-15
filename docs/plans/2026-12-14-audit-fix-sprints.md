# Audit fix sprints: two sprints from the 14 Dec 2026 monthly audit

## Plan after the 14 Dec 2026 audit

Owner replies of 15 Dec 2026 (c1, p1, q1, t1) are in `docs/decisions.md`. This section replaces the release groupings further down ("Order" lines of both sprints).

- **v3.2.0 (target about 21 Dec 2026)** = Release 1 (72f0f85fe, live 15 Dec) + 1.9 (TD-1044) + 2.1 + 2.5 + 2.7 + 2.8.
- **2.1 has three parts.** 2.1a: the ask stays open after the lock (building). 2.1b: the officer BC ask fault. 2.1c: the web part, with the trim of /scholarship/apply and /scholarship/application.
- **Next version:** 1.8 payslip (its review failed, 2 must-fix), the photo tool 1.5 to 1.7, 2.2 to 2.4, 2.6.
- **Straight after v3.2.0:** contract work, scholar lifecycle, S6f. Then req 92 (S6g, analysis 219; the owner approves in the cockpit).
- **Also live on 15 Dec 16:00:** 1abafe5be (the hourly re-read loop fix).
- **TD targets:** 400 or fewer open by 21 Dec 2026, 300 or fewer by 14 Jan 2027, then 150.

---

Source: the audit ranking of 14 Dec (rows 1 to 9) and the owner's answers Q1 to Q5 of the same day.
Paths are under `halatuju_api/apps/scholarship/`; `courses/` = `halatuju_api/apps/courses/`; `web` = `halatuju-web/src/`.
KEY DOC = `halatuju_api/docs/card-points-system.html` (now v1.4). "NC" = not confirmed in code yet.

## Rules for both sprints

- **Neither sprint adds a branch to `verdict_engine.py`.** A part that seems to need one stops and asks the lead.
- One part = one builder, finished before its first compact. At most 2 builders at once, each in its own worktree.
- Every build brief ends: "Stop after your first compact. Commit your work. Send back a split plan."
- Opus for money, eligibility and identity. Sonnet for the rest.
- Targeted tests while building. One full suite per release batch, through `test_queue.py`.
- Review: a fresh Opus adversarial review of every Opus part and of each joined sprint diff; a fresh Sonnet reads each Sonnet part. At most 3 rounds per item, then stop and ask the owner. The reviewer gets the diff, not our opinion of it.
- A part that can change a card band also replays the 50 frozen exam cases (KEY DOC, v1.2 rule) and gives a read-only before/after count by case id.
- KEY DOC is amended, and its version raised, in the same change as the code. The lead updates the published copy.
- The Guide and FAQ change in the same part as the words they describe. Malay and Tamil: plain drafts, marked for Sol.
- Live reads, paid reads and live writes: the lead only, dry-run count first, then the owner's yes.

## Sprint 1: "Our own mistake must not stop an honest student" (rows 1, 2, 3, 9)

**Why 1.1 is first (TD-1058, TD-1059; also TD-926, 1049, 1048 F1, 689).** Case 1225: a real IC PDF was refused with
`PDF render refused: OverBudget: object 23 (32) was read from bytes that are not its header`
(`pdf_object_identity.py:488`). `vision/ocr.py:143-146` then stores "Bad image data.", and `services/blockers.py:42`
turns that into "unreadable", so the student reads "The photo was blurry or cut off". Nothing tries again.
About 7 ICs and 33 other papers have no read today.

**1.1 Keep the true reason** (Opus, server). Waits for: nothing.
- Goal: the gate's answer reaches the document as a closed code: `pdf_password`, `pdf_gate_refused` or `pdf_render_busy`. Busy is OUR fault: "try again later", never "your file". The other two keep the card red: identity is still unproven.
- Files: `pdf_page_render.py`, `pdf_pages.py`, `pdfium_run.py` (busy = no free slot or a passing fault), `vision/ocr.py` (3 places: lines 146, 210, 248), `read_errors.py`, `services/blockers.py`, `resolution.py`, `services/query_item_titles.py`. No raw reason text in the API answer.
- Tests: `test_pdf_object_identity.py`, `test_ic_capture.py`, `test_document_replace_blocker.py`; one made-up PDF per code; old rows that hold "Bad image data." still read as today.

**1.2 True words in three languages** (Sonnet, web). Waits for: 1.1. Goes live with 1.1.
- Goal: before Submit, in the ask after Submit and on the staff line, say what happened: "We could not open this PDF safely. Please take a photo of the IC and upload the photo." Own words for a password and for "we are busy, try later".
- Files: web `messages/en|ms|ta.json` (today's words: en 2113-2114 and 5101), web `lib/actionCentre.ts`, web `content/manual/` (Guide and FAQ). Tests: jest on each code in 3 languages; `check-i18n`; the bundle gate.
- Check the page budget first. If the new words break it, 1.4 lands before this part.

**1.3 Age and birth year** (Opus; TD-870, 876, 877, 843). Waits for: nothing; runs beside 1.1. **Live before 1 Jan 2027.**
- Goal: the oldest age to open an account is 25, by birthday: allowed until the day before they turn 26. The century comes from today's date, so 2012 is never read as 1912. One rule, same answer on web and server.
- Files: `courses/profile_claim.py:197-200`; web `lib/ic-utils.ts:55, 69-72`; the words `nricAgeRange` (line 3333 of each message file) and the two fixed English messages. Pattern to copy: `services/consent.py:77-82`.
- The lower limit (15) is not part of the ruling. Keep it by calendar year as today, or a student who turns 15 later in the year would be newly refused.
- Tests: a fixed "today" in tests only. Cases: the day before and the day of the 26th birthday, 29 February, born 2012 seen in 2027, 2015 refused as too YOUNG (TD-877: today it is read as 1915, so the old test proves nothing). Swap the 25 real-looking numbers for fakes (TD-876, 843). Files: `courses/tests/test_nric_claim.py`, `test_profile_fields.py`, `test_fake_ics_guard.py`, web `ic-utils.test.ts`, `AuthGateModal.claim.test.tsx`.

**1.4 Page-size headroom** (Sonnet; TD-680). Waits for: 1.3 merged (shared message files).
- Goal: make room under the limits (median 155.18 of 156 kB, worst page 249.837 of 250 kB, as measured for the audit). Find the largest shared piece; load it later or split it. Never raise the limit.
- Files: NC, found by `npm run bundle-budget`. Tests: the bundle gate with before/after figures; existing page tests.

**1.5 Read the photo inside a refused one-page PDF: the reader** (Opus; owner Q1 = A). Waits for: 1.1.
- Goal: a new small module that takes bytes and returns ONE JPEG or nothing. Strict caps: one page, exactly one photo in the raw bytes, file size, pixel size, time. Two photos, a password or any doubt = refused as today.
- It never loosens the gate: `pdf_object_identity.py` does not change.
- Files: one new module beside `pdf_page_render.py`. Tests: made-up PDFs only (two photos, hidden second photo, huge picture, cut-off JPEG, two pages, password, the 1225 shape rebuilt with no real data).

**1.6 Wire it in** (Opus). Waits for: 1.5.
- Goal: `pdf_gate_refused` tries 1.5 and marks the read as made that way, where staff can see it. `pdf_render_busy` is tried again by the hourly sweep. The log line carries the document id and never a name or number. New model version.
- Files: `vision/ocr.py`, `vision/gemini_read.py:67`, `services/read_retry.py`, `genuineness/ic.py`, `model_versions/`. Where the mark is stored is NC; use a field we have. Tests: own IC, parent IC, payslip; a busy fault is retried, then stops; a two-photo file stays red. Staff must see the same photo we read.

**1.7 Re-read the stuck files** (Opus). Waits for: 1.6 live.
- Goal: a command that lists the refused files still with no read: ids and counts only, dry run by default. The lead shows the count and cost. Only after the owner's yes are they read, through the live service, not a laptop.
- Files: a new command, or a mode of `reextract_documents.py` (it skips ICs today). Tests: dry run writes nothing; decided cases are left out; running twice does no harm.

**1.8 A payslip with no wage lines** (Opus; TD-743; owner Q3). Waits for: nothing in code; slot after 1.6.
- Goal: name + month + net pay but no wage lines = amber, moved to informal income, card **Probable at best**; the income limit still applies. A paper with no name, month or net pay stays red.
- Files: `genuineness/salary_doc.py:319-332` (copy the salary-voucher path of #88), `income_informal_cap.py`, `card_chips_income.py`; KEY DOC v1.5; new model version. Tests: `test_informal_payslip_followup.py`, `test_salary_voucher.py`, `test_rescore_salary_statutory.py`, plus a claim form and an aid voucher that must stay red.
- Settle first: KEY DOC route 3 asks for a typed amount plus a support paper. The slip should count as that paper.
- Stored slips change only by a re-score: count first (9 cases expected), then the owner's yes.

**1.9 Read the IC number on the results slip** (Opus; TD-1044). Waits for: 1.8 merged (both bump versions).
- Goal: a badly read name alone no longer turns the Academic card red. KEY DOC already has the IC No chip (weight 1); no colour or weight rule changes. 1 live case (738).
- Files: `genuineness/results_doc.py`, `stpm_parse.py`, `doc_chips_academic.py`, `card_points.py:55`; reader files NC. Tests: one misread letter, many misread letters with a matching number, a wrong number (stays red), no number (as today).
- Re-reading old slips costs money: 738 first, the rest only with the owner's yes.

**Order.** Slot A: 1.1, 1.2, 1.5, 1.6, 1.7. Slot B: 1.3, 1.4, 1.8, 1.9. Release 1 = 1.1 + 1.2 + 1.3 (+ 1.4 if needed).
Release 2 = 1.5 + 1.6. Release 3 = 1.8 + 1.9. One model version step per release.

**Phone check, Sprint 1 (owner)**
1. Upload a password-locked PDF as an IC: the words say it is locked and ask for a photo. Nothing says "blurry".
2. Same on Malay and Tamil. The staff page gives the same reason in staff words.
3. Type the IC number of someone aged 24, then 26: the first is accepted, the second refused with "15–25".
4. After release 2: case 1225 shows a read, or a true reason. After release 3: a plain typed payslip gives amber and Submit opens.

## Sprint 2: "An honest answer is never a dead end; what we hold is counted" (rows 4 to 8)

**2.0 Settle the pension clash, and show the plan for awarded students** (Opus, documents and read-only counts). First.
- The clash: the `docs/decisions.md` entry "The pension is ask-and-evidence, NOT re-band" (#117, 2026-07-14) says a pension is asked for but NOT put into income per person. KEY DOC line 461 says a retiree's pension statement counts as a payslip. One plain question to the owner; the answer goes into both papers. TD-959 (an EPF with no employer reads RM0 and stops the pension question) goes with it.
- The plan: a table by case id of what 2.3 to 2.6 would change. Salary route only: 57 cases hold such a paper, 43 readable, 14 not. 6 would go over the limit: 95 awarded, 789 interviewed, 247, 433, 1028 and 1047 rejected.
- **Nothing changes for an awarded student until the owner has seen this table and said yes.**

**2.1 An ask stays open after the lock** (Opus; row 8, case 1025; TD-650). Waits for: nothing.
- Goal: a paper WE asked for can be uploaded after the interview lock, and the ask stays open until QC accepts it. Only that paper and that person; everything else stays locked.
- Files: `views/document_lock.py` (`doc_type_open`), `resolution.py`, web upload button NC. Tests: `test_documents_stage_lock.py`, `test_document_replace_blocker.py`; a type nobody asked for is still refused.

**2.2 Picture of the "nobody works" screen** (Sonnet). Waits for: nothing. A private Claude Design prototype: one paper slot on the
income step, and the list of papers a family can always get. **No code for 2.4 before the owner's "picture ok".**

**2.3 "Nobody works" is a real answer: server** (Opus; row 4, owner Q4). Waits for: 2.0.
- Goal: nobody works, no STR, one support paper = informal income, **Probable at best**, Submit opens, the reviewer checks. Staff see an honest reason, not "wizard incomplete". After Submit the student sees one ask that points to Profile > Family.
- Files: `services/income_gate.py:69-75, 119-122`, `verdict_income_salary.py`, `income_informal_cap.py`, `card_chips_income.py`, `card_points_income.py`, `resolution.py:117-121`; KEY DOC v1.6.
- Settle in the amendment: what the Within limit chip says when there is no amount. Tests: `test_req90_p2f2d_income_gate.py`; case 908's shape; no paper = still blocked with a clear reason; a home with an earner is unchanged.

**2.4 "Nobody works": screens** (Sonnet). Waits for: 2.2 approved and 2.3 merged.
- Files: web `lib/incomeWizard.ts:245-249`, web `components/ScholarshipDocuments/incomeWizardParts.tsx`, 3 message files, Guide and FAQ. Tests: `incomeWizard.test.ts`, `incomeWizardDrift.test.ts`, mobile check, bundle gate.

**2.5 Do not trust an EPF average that does not fit** (Opus). Waits for: 2.0.
- Goal: an EPF average that does not fit the last contribution is not counted (case 95's figure is not believable; 95 then has no readable income on file). Say "cannot read the amount"; never guess one.
- Files: `doc_parse_epf.py:438-451`, `epf_contribution_fallback.py`, `income_engine/salary_figures.py`; parser version step. Tests: `test_epf_contribution_fallback.py`, `test_salary_plausibility.py`; normal statements unchanged.

**2.6 Count the paper we hold** (Opus; TD-1025, 1069, 959, 1026; owner Q5 = A). Waits for: 2.0 (owner's yes), 2.3, 2.5.
- Goal: salary route, after Submit: a parent listed as not working, with a current payslip or EPF in their name, is counted and flagged on the Income card; the student is asked to confirm or correct. Before Submit one good earner still carries the card.
- Count ONLY when the student filled in the new family list. Old cases with an empty list get the flag only.
- A brother or sister who lives outside the home never counts (case 789). No new question: the form already asks for siblings at home only.
- Files: `family_earners.py:178-189, 232-236`, `verdict_income_salary.py`, `card_chips_income.py`, `resolution.py`; KEY DOC next version if a chip or note changes. TD-1069 and 1026 only if they fit; else they stay open.
- Tests: `test_family_earners.py`, `test_family_earners_freeze.py`; awarded, empty list, sibling away, STR route unchanged.

**2.7 UTMSPACE as one word** (Opus; row 6, case 1148). Waits for: the lead's count of stored UTM offers that hold the word.
- Goal: a private-wing course is flagged. Guard: a web address in a footer gives the same letters and must not mark a public letter private. Files: `genuineness/results_doc.py:463`, `offer_private.py:76`, `genuineness/offer_rulings.py:74`. Mend the test that hides it (`test_offer_private_rule.py:275` passes "UTMSPACE / SPACE", so SPACE alone answers).

**2.8 Show why Submit was refused** (Sonnet; row 7, TD-1041). Waits for: 2.4 (shared message files).
- Goal: the server's reason in the student's language; own words for "this round has finished". Files: web `components/ScholarshipNextSteps.tsx:252-253`, 3 message files. Tests: one per reason code, and an unknown code.

**Order.** 2.0 first, with 2.2 beside it. Then slot A: 2.3, 2.4, 2.6, 2.8. Slot B: 2.1, 2.5, 2.7.

**Phone check, Sprint 2 (owner)**
1. Test student, nobody works, no STR: one paper slot shows; after one letter the card is Probable and Submit opens.
2. The same student without the letter: the page says which paper is missing.
3. Locked test case with an open ask: that one paper can be uploaded, others cannot; the ask stays until QC accepts.
4. Test case with "homemaker" and a payslip in her name: the Income card shows the flag and the student gets the question.
5. Press Submit on a finished round: the words say the round has finished.

## Migrations
None planned. `vision_error` already holds 200 characters, enough for the codes. If the mark in 1.6 or the confirm answer in 2.6 needs a
field: stop, tell the lead, take a free number (0231 to 0239 are held), additive only, owner's yes.

## Risks
- **The new photo reader opens a door the gate closed.** It accepts one photo only, refuses any doubt, and gets its own review.
- **The date.** 1.3 must be live before 1 January; it can go out alone if the rest is late.
- **Page budget.** New words may fail the build; then 1.4 moves up.
- **Awarded students.** 2.5 and 2.6 can change figures on paid cases; nothing moves before the owner sees the 2.0 table.
- **Old cases.** Re-reads and re-scores are separate steps with a count and a yes; a deploy alone must not change decided cases.
- **Shared files.** Message files: 1.3, 1.2, then 2.4, 2.8, one after another. `resolution.py`: 2.1 merges before 2.6.
- **Not in these sprints:** TD-1057 (case 323 and 1225's two-person ask) is first in "later"; slot A may take it if it has room.
