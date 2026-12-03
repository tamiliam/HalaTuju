# Retrospective: the document chip standard arc (26 Nov to 4 Dec 2026)

Arc start: branch `chip-std-s0`, base `ee2d58f7b`. Arc close: `602e4e5de` (Doc 7 and the profile-tick switch). Nothing in the arc moved a verdict, ladder, band, award or `verdict_engine` rule; the one digest change (`2d0ade79`) came from Fix 3 alone.

## What Was Built

One rule for document chips: the server decides, both screens draw.

- **Base 1 and Base 2, Sprints 0-9 (Finish 1-5):** the server sends the chips and the pill for every document, to both audiences. The officer drawer and the student cards draw only those. The web's own copies of the rules were deleted (Finish 1-5, Clean 2). A catalog of every chip word (`chip_words.json`) and a drift test stop a new server word reaching a screen untranslated.
- **Every document family is on the standard:** bills (Doc 1), income proofs (Doc 2), STR (Doc 3, Sprint 4), school results (Doc 4, Sprint 5), family papers (Doc 5, Sprint 6), offer letter (Doc 6, Sprint 7), IC and parent IC (Doc 7).
- **Repairs:** Fix 1 repair pack, Fix 2 result type, Fix 3 bill month ranges (TD-807), Fix 4 v2 (the student sees the read name and IC on an offer mismatch, with one helper line; closes TD-854).
- **Clean-up:** Clean 1 fake IC numbers in tests (TD-843, eight chunks, plus a guard test that reads the folders by a glob), Clean 2 dead web income facts, TD-858 (a wrong-type page no longer ticks), TD-859, TD-861.
- **Profile ticks switch (a):** the officer profile ticks (name, NRIC, school, grades, CGPA, address, STR) read the served chips. The `parentName` tick keeps the old rule; the four offer ticks are unchanged. Read-only live count on 3 Dec: 1241 applications, 0 ticks change.
- **Close:** the word `icCheck.notGenuine` retired (Doc 7 replaced it): removed from en, ms, ta, the catalog generator and its fixture, and two tests. Nothing served it (the server builds `icCheck.<key>` only for type, icNo, name, address).
- **Migrations:** none from the chip arc. `git diff --stat ee2d58f7b..HEAD -- "*/migrations/*"` shows three files (0102 pre-U in courses, 0219 and 0220 criteria in scholarship); all belong to other lanes (pre-U sprint, criteria Sprints 2-3b).

## What Went Well

- **Server decides, screens draw.** One rule and one parity fixture for both screens turned "the two screens disagree" from a recurring bug into a failing test.
- **Owner answers were written into the plan the same turn** and never asked twice.
- **A fresh reviewer each round, capped at 3, nits fixed before the gate.** Every family passed within the cap.
- **The tick switch was proven before it was built:** a read-only dry run on live data (0 ticks change) gave the owner a number, not a promise.

## What Went Wrong

1. **Too many parallel landing branches (land, land2, land3, int, int2, doc7m).**
   - Symptom: the same changes were merged and re-checked several times; heads moved under the gates.
   - Root cause: each train got its own integration branch while chip lanes were still building on the old one.
   - System change: one landing branch per train; a lane rebases onto it only when the lead says so.
2. **Test fixtures held IC-like values for weeks.**
   - Symptom: Clean 1 (TD-843) took eight chunks and 1672 hits, after the lanes had copied the old values into new tests.
   - Root cause: the fake-IC guard test came last, not first, so nothing stopped new real-looking numbers.
   - System change: the guard test (`test_fake_ics_guard.py`) now reads every test folder by a glob. For any project that holds identity data in tests, write the guard before the first family sprint.
3. **Merges onto a frozen head gave ten test-file conflicts.**
   - Symptom: Doc 7 and the clean-up chunks conflicted in the same test files.
   - Root cause: a repo-wide clean-up landed between family sprints, touching the files they edit.
   - System change: land a repo-wide clean-up before the family sprints or after all of them, never between.
4. **Heavy gates waited behind other lanes for hours.**
   - Symptom: the Doc 7 gates queued behind other work; the mobile re-run was dropped.
   - Root cause: the queue slot was booked when the build finished, not when it started.
   - System change: book the `test_queue.py` slot when the build starts.
5. **The mobile check lost 95 cells (then 19) to network-idle timeouts in Malay and Tamil.**
   - Symptom: 829 of 848 cells pass; the 19 failures are all ms/ta timeouts.
   - Root cause: warm-up opened pages in English only (TD-889, fixed on its own lane); the remaining 19 are on live already and not Doc 7 (TD-901).
   - System change: TD-889 warm-up per language; the 19 stay under TD-901; no more re-runs on this arc (lead decision).

## Bite-checks (step 4b)

- **Tick test:** in `halatuju-web/src/lib/fieldVerification.ts` the `nric` call `set('nric', 'ic', 'ic_no', 'mykad')` was changed to read the chip key `'icNo'`. `npx jest src/lib/__tests__/fieldVerification.test.ts` then gave 1 failed, 48 passed: the test speaks. The file was restored from a byte copy (sha256 `04ed493a...` before and after, `git status` clean for it), and the suite was 49 of 49 green again.
- **Retired word:** after removing `icCheck.notGenuine`, `chip-words-drift.test.ts`, `messagesRegistry.test.ts`, `offerChipKeys.test.ts`, `GenuinenessNote.test.tsx` and `identityChips.test.tsx` pass (4 + 2 suites, 85 + 33 tests); `tsc --noEmit` is clean. The generator was run and its output equals the hand edit (one line removed).
- **Not run here:** the API catalog test (see the command below). The API suite runs in WSL.

## Design Decisions

- Server decides, screens draw; a document with no served chips draws a grey Unread pill and no chips (owner s9b = a).
- Profile ticks read the served officer chips; `parentName` keeps the old rule (owner tick (c)); a document served with no chips gives no tick (accepted risk, pinned).
- Parent IC colour (owner, 3 Dec): grey on the IC, red on the income document when they truly disagree; a wrong card is amber on both.
- Fix 4 v2 (owner, 2 Dec): show the read name and IC with one helper line; do not hide them.
- Fix 3 (owner, 3 Dec): a two-month bill period reads as its later end.
- Retire `icCheck.notGenuine` at the arc close, not before: other open chip branches still served it until Doc 7 was live.

## Numbers

- API: 30010 passed (`dfe4a43c4`, full run).
- Web gates (`602e4e5de`): 609 suites, 9687 tests, gates exit 0; bundle median 155.379 / 156 kB budget.
- Mobile: 829 of 848 cells; 19 ms/ta network-idle timeouts, filed as TD-901 (live already, not from this arc).
- Tick dry run, live, read-only, 3 Dec: 1241 applications, 0 chip fallbacks, 0 ticks appear or disappear (name 687, nric 691, school 205, grades 500, higherCgpa 429, address 342, str 167 ticks compared).
- Close-out touched: 4 message and catalog files, 2 tests, 5 docs. Targeted after the close edits: 6 web suites (118 tests) and `tsc` green.

## Owed owner phone checks (chip arc only)

| Item | Checks | Status |
|---|---|---|
| Doc 7 IC | (1) own IC match: Name and IC No green, no Type; (2) unreadable IC No: amber and "upload again"; (3) a non-IC photo in the IC slot: red Type, the rest red, "upload the right document"; (4) parent IC against the STR or slip (grey on the IC, red on the income document when they disagree; a wrong card amber on both); (5) profile name, NRIC and parent-name ticks unchanged | Owed; goes live with the next train (planned 4 Dec 11:00). Status: lead to confirm |
| Tick switch | Open 2 or 3 cockpit applications: the ticks look the same as before | Owed after release (planned 5 Dec 11:00). Status: lead to confirm |
| Fix 3 (TD-807) | A bill with a two-month period such as Dis 2025 - Jan 2026 reads as Jan 2026 | `e21a6a928` and its merge `b342f2ab8` are ancestors of this head and sit in the combined 16:00 head the plan says went live 21:00 on 3 Dec. Check owed after release. Status: lead to confirm |
| Fix 4 v2 | Offer letter with a red Name or IC No: the student sees the read name, the read IC and the one helper line (the 3-line case); no helper under a red Type | Owed. Status: lead to confirm |
| chip-land3 (10 items) | The list was logged by the lead with the 21:00 head (2 Dec); it is not in the plan file | Status: lead to confirm |

## Words for Sol (ms and ta to review)

New or changed en words whose ms and ta are first drafts (exact keys from the CHANGELOG):

- Fix 4 v2: `scholarship.docs.offerCheck.action.mismatchHelp`.
- Doc 7 (13 named new keys; the 52 counted in its CHANGELOG are these plus the reworded ones, all with drafts): `scholarship.docs.icCheck.type`; `scholarship.docs.icCheck.action.reupload`, `.reuploadTheirs`, `.fixName`, `.fixIc`, `.fixProof`, `.weCheck`; `scholarship.docs.assist.incomplete`; `scholarship.docs.assist.read`; `admin.scholarship.docsDrawer.reason.icNotIc`, `.icProofMismatch`, `.icWrongCard`; `admin.scholarship.docsDrawer.checks.identity.theProof`.
- Doc 6 offer: `admin.scholarship.docsDrawer.reason.offerIcNoProfile`; `scholarship.docs.offerCheck.*`, the ten offer reason words and `admin.scholarship.docsDrawer.checks.offer.*`.
- STR (Sprint 4): `scholarship.docs.strCheck.type`; `scholarship.docs.strCheck.action.reupload`, `.uploadStr`, `.salary`, `.thisYear`; `admin.scholarship.docsDrawer.reason.strNotStr`, `.strNameMismatch`, `.strIcMismatch`, `.strStatusUnreadable`, `.strNotApproved`, `.strWrongType`, `.strRejected`, `.strYearUnconfirmed`, `.strYearStale`, `.strYearFuture`, `.strYearUnreadable`; `admin.scholarship.docsDrawer.checks.str.yearRule`; changed `admin.scholarship.docsDrawer.fact.recipient` and `.fact.current`.
- Income (Sprint 3): `admin.scholarship.docsDrawer.checks.income.docName`, `.icName`, `.docNric`, `.icNric`, `.payPeriod`, `.dateRuleText`, `.monthsAveraged`, `.figureRefused`.
- Academic (Sprint 5): `scholarship.docs.slipCheck.type`, `.kind`, `.cgpa`; `admin.scholarship.docsDrawer.fact.kind`; the academic officer reason lines and student action lines (see the Sprint 5 CHANGELOG entries).
- Base 2 drawer keys: see the Base 2 CHANGELOG entry (not re-listed here).

Drop in ms and ta (already gone in this branch's files; confirm Sol's copy matches): the 24 Finish 5 keys (`scholarship.docs.choose`, `.vision.good`, `.vision.name-soft`, `.vision.nric-bad`, `.vision.unreadable`, `.incomeIcCheck.linked`, `.nameMismatch`, `.reviewing`, `.incomeProofCheck.monthlyContribution`, `.notRead`, `.pathwayCheck.name`, `.ic`, `.programme`, `.institution`, `.issuer`, `.date`, `.address`, `.fromLetter`, `.status.match`, `.partial`, `.mismatch`, `.unreadable`, `.pending`, `.uncertain`) and the Doc 7 removals (`scholarship.docs.icCheck.fromIc`, `.match`, `.partial`, `.mismatch`, `.unreadable`, `.none`, `.fromTheirIc`; `scholarship.docs.incomeIcCheck.matchesProof`, `.proofMismatch`, `.wrongCard`) and `scholarship.docs.icCheck.notGenuine` (retired at this close, already removed in en, ms and ta).

Keep in en, ms and ta: `admin.scholarship.docsDrawer.fact.wrong_card` (the profile tick feed still uses it).

## Code review of the diff (step 4b)

Each round of every sprint had its own fresh reviewer (cap 3, all within it). The close edits (docs, one retired word, tests) were checked by the targeted runs above. Findings left open from the arc are in `docs/technical-debt.md`: TD-856, TD-NEW-1 to TD-NEW-6 (real numbers from the lead).

## Code health (taken 4 Dec, not written to `docs/code-health.md`)

Readings that got worse since the last run, put to the owner by name (none accepted by the agent; the Trend row is held back): `hot#1` verdict_engine.py 29.2 to 38 (69 fixes; the chip arc touched the engine only through Fix 3, TD-807, the rest is other lanes); `fix%` 57 to 60 (WARN); `td_open` 249 to 367 (WARN; six rows are this arc's TD-NEW rows). `guard%` 9 to 11 is read as ok. `tsc`, `i18n`, `std`, `dup`, `xapp` unchanged.
