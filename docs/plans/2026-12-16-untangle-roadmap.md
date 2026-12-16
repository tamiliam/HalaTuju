# Untangle roadmap: one place decides each case fact (16 Dec 2026)

Status: DRAFT for lead and owner review. Docs only. Built after v3.2.0 (about 21 Dec), except F0 and F1a, which may be built on a branch now and merged after the release.

Owner ruling (docs/decisions.md, 16 Dec 2026, reply "A A"):
- Decision 1 = A. When Gopal and a chip disagree, the chip wins. One problem list per document; Gopal only puts it into words. This lifts the Gopal 2.0 rule "never import a chip module". Gopal's anti-cheating rules stay: he never says why a page looks wrong, and never shows scores or bands.
- Decision 2 = A. One shared case-facts result per request. No new table. A pure refactor, proven by parity tests and the eval replay. A stored, versioned facts record (F5) is deferred to a later, optional phase with its own owner decision.

## For the owner, in plain words

- Today about 14 server screens each work out the student's verdict again for themselves. Only one keeps a copy.
- Gopal checks each paper in his own way. So Gopal and the card can disagree about the same paper. For example, an STR marked "unconfirmed" shows a green chip, but Gopal tells the student to fix it.
- The browser re-decides about 10 things itself. 54 "drift" tests (about 22 of them about case facts) keep its hand copies in line with the server.
- The plan: work out the facts once per request, then let every screen, Gopal, Guna and the interview list only read them.
- 9 sprints (F0 to F4). The optional stored record (F5) would add about 2 more, and you decide on it later.
- The first two sprints change nothing you can see. Tests prove the screens stay the same.
- Sprints that touch identity, money or eligibility get an Opus build, a hostile review and your phone check.
- It moves three Check 2 phases earlier and changes the scope of three Gopal phases. The exact changes are in section 7; those plans are not edited here.

## 1. Why

The numbers (re-checked on 16 Dec unless marked):
- `build_verdict(` is called from 19 non-test files. About 14 are production readers, and each rebuilds the verdict. Only `serializers_admin/detail_blocks.py` keeps a copy on the object (`_cached_verdict`, lines 54-62).
- The Income card is scored twice, in two ways. The verdict uses `verdict_income_salary.income_points_score` (lines 432-439). The consent and document gate uses `services/income_gate.scored_card` (lines 94-106), which sets aside family ICs whose read is unfinished on our side (`_our_read_unfinished`, line 33). The two answers can differ by design. `services/income_gate.py` is not in the `verdict_engine` model-guard files.
- `document_gate.holding_document_codes` (line 73) keeps its own memo "without this the verdict would be built twice".
- 54 web drift, parity and mirror tests sit in `halatuju-web/src/lib/__tests__/` (the report counted 51; three more since). About 22 concern case facts.
- The web libraries that re-decide facts: cockpitVerdict.ts (345 lines), cockpitStages.ts (471), cockpitDocFacts.ts (415), actionCentre.ts (372), cockpitTrail.ts (332), fieldVerification.ts (215), incomeNoteRows.ts (115) and `app/admin/scholarship/[id]/view/deriveCockpit.ts` (150).
- Not versioned (outside `model_table.py` MODELS): anomaly_engine, gap_engine, card_notes, check2_*, resolution CODE_TO_TICKET, help_verdict (Gopal), services/income_gate, and every web derivation. A change to any of them is invisible to the replay and to version bumps.
- One finding can carry up to four wordings (ladder, anomaly, Gopal, web).

Target shape:

```
papers + answers
      |
  readers of papers (OCR models, already versioned)
      |
  CASE FACTS, built once per request
    = build_verdict (4 facts) + per-document problems + one Income card answer
      + asks ledger (Check 2) + interview-bound list (Check 2)
      |
  readers only: card chips/points/notes, cockpit (served keys), Gopal (words only),
                Guna (ask cards), Check 2 asks, interview agenda, award gate, profile/gap,
                anomaly list (true cross-document findings only)
```

## 2. Rules for every phase

- Lead-owned files are never builder edits. A builder writes the change it needs into its hand-back; the lead makes it. Lead-owned: `rulings.py`, `adapters.py`, `eval/replay/settings.py`, `prediction_metrics.py`, `ai_score.py`, `verdict_context.py`, `vocab_engine.py`, the goldens, and the Card Points KEY doc (`docs/card-points-system.html`).
- The 600-line cap. Near the cap at HEAD: `upload_read.py` 597, `serializers/documents.py` 597, `verdict_income_salary.py` 590, `card_chips_income.py` 589 (the Check 2 plan says 598; 589 is today's count). Never add lines to these. Sprint Fs splits them first.
- The F1 cache rule, copied from `document_snapshot.py` (TD-282): never open the cache around a write. Open it after the request's own writes, key it by application id, use an explicit scope (not middleware), and prove ON equals OFF byte for byte.
- A pure-refactor phase must show the parity harness (F0) and the eval replay unchanged. Any difference found is a finding for the owner, never a silent fix.
- Every phase: targeted tests while building, full suite once before the push, a fresh reviewer reads the diff, at most 3 review rounds.
- Each build brief ends with: "Stop after your first compact. Commit your work. Send back a split plan."

## 3. Phases

Paths are under `halatuju_api/apps/scholarship/` unless they start with `halatuju-web/`.

### F0. Parity harness (test-only)

- Goal: record what every decider says today, so later phases can prove "no change" or show exactly what changed.
- Scope: a new test helper `tests/parity/case_facts_record.py` and test `tests/test_case_facts_parity.py`. Over the test fixtures, record: build_verdict output, card chips and points, Gopal codes (`help_verdict.verdict_for_document`, line 240), anomalies, the interview agenda, `consent_blockers`, both Income card scores, and the served keys of `detail_blocks` (household_check 120, income_shown 141, qc_floor_facts 203, shows_reporting_date_box 209, resolution_items 255, handoff 291, consent_blockers 298, required_doc_rows 331). A replay hook for the eval set is written into the hand-back for the lead (`eval/replay/settings.py` is lead-owned).
- Acceptance: (1) the record is stable over two runs; (2) a deliberate one-line change in a chip rule makes the parity test fail and names the field; (3) it counts how often the two Income scores differ on fixtures and prints the cases; (4) no production file changes.
- Complexity: low. Build: Sonnet. Review: Sonnet. Phone check: no.
- Model guard: none. Outputs: none (test-only).

### F1a. Case facts per request: the read paths

- Goal: build the verdict once per request on the admin and student GET screens.
- Scope: new `case_facts.py` (a ContextVar keyed by application id, opened by `case_facts_scope(app)` beside the existing snapshot scopes, joined if already open). Replace the ad hoc `_cached_verdict` in `serializers_admin/detail_blocks.py` (54-62), `card_chips.py` `application_verdict` (384-393), `card_blocks.verdict_of` (128-136) and `views/consent.py:79`; read in `card_notes.py:370-373`. Move the GET readers: `card_blocks.py:135`, `card_chips.py:391`, `fact_bands.py:122`, `gap_engine.py:150`, `profile_engine.py:323`, `submission_review.py:53`, `verdict_narrative.py:175`, `views_admin/interviews.py:81`, `views_admin/verdict.py:284` (floor facts, read only). Scope openers: `views_admin/applications.py:53` and `:255`, `views_admin/interviews.py:231`, `views_admin/resolution.py:40` and `:95`.
- Acceptance: (1) F0 parity identical; (2) eval replay identical; (3) an ON==OFF byte-identical test like `test_document_snapshot.py`; (4) the query budget in code-standards.json for the main GET falls or stays the same, never rises; (5) a test proves build_verdict runs once per GET; (6) a test proves the cache is gone after the scope closes.
- Complexity: medium. Build: Opus (every eligibility screen reads it). Review: adversarial. Phone check: no (no output change).
- Model guard: `card_chips.py` and `document_snapshot.py` are in the `verdict_engine` files, so their digests change. Follow the guard's rule for a no-output change (open fact 1). Outputs: none (pure refactor).

### F1b. Case facts per request: the paths near writes

- Goal: the same, on the paths that write and then read, without ever serving a stale verdict.
- Scope: `views/consent.py` (GET line 84, POST line 122 after its save), `services/consent_blockers.py` (50, 152), `services/income_gate.py` (101, 117), `services/document_gate.py` (57, 73: the `_HELD` memo folds into case facts), `upload_read.py` (judge, then `sync_resolution_items` at 371-372, which calls `build_verdict` at `resolution.py:154`), `views_admin/verdict.py:148` (freeze), `services/pre_interview.py:99`, `check2_confirms.py:142`, `recent_letter.py:234`, `serializers_admin/required_docs.py:201`, `card_chips_income.py` (167, 577), `verdict_income_salary.py:549`. Scripts (`band_shift_report.py`, `family_earners_dry_run.py`, eval dry runs) stay as they are or open a scope per application.
- Acceptance: (1) F0 parity and replay identical; (2) for each write path, a test uploads or saves in the same request and proves the next read sees the new paper; (3) a test proves no scope is open while a write runs (mirror the snapshot's "no write path may open a snapshot" test); (4) `upload_read.py` does not grow (it is at 597: move code out first, or wait for Fs).
- Complexity: high. Build: Opus. Review: adversarial. Phone check: no (no output change).
- Model guard: as F1a. Outputs: none.

### Fs. Line-cap splits (move only)

- Goal: make room in the four near-cap files before F2a and F2b touch them.
- Scope: move whole functions, unchanged, out of `upload_read.py`, `serializers/documents.py`, `card_chips_income.py` and `verdict_income_salary.py` into new sibling modules. Re-export names so callers do not change. Coordinate with Check 2 X11d, which also edits `serializers/documents.py`.
- Acceptance: (1) each file at or under 540 lines; (2) F0 parity and replay identical; (3) new modules added to the `verdict_engine` files list where their parent is listed.
- Complexity: low. Build: Sonnet. Review: Sonnet. Phone check: no.
- Model guard: digests change for listed files and the files list grows; no logic change (open fact 1). Outputs: none.

### F2a. One problem list per document: identity, slip, offer

- Goal: the chips decide what is wrong with an IC, a results slip or an offer letter; Gopal only words it.
- Scope: new `doc_problems.py`: `doc_problems(doc)` built from `doc_chips_identity.py`, `doc_chips_academic.py`, `doc_chips_offer.py` and `slip_ic_match.py`. `help_verdict.py` `_help_student_ic` (32), `_help_parent_ic` (55), `_help_higher_results` (76), `_help_results_slip` (83) and `_help_offer_letter` (119) become readers that map a problem code to coach wording. Gopal never says why a page looks wrong and never shows a score or band. Build beside Check 2 X11d (`ic_copy_match.py`), which feeds the same list. Lead: `vocab_engine.py`, `adapters.py` (around line 310, which maps the help verdict), and the Gopal goldens.
- Acceptance: (1) for every disagreement D01, D02, D03 in the appendix, a test shows Gopal now says what the chip says; (2) a test proves `help_verdict` no longer re-runs the IC or name match; (3) F0 parity: only Gopal codes change, and only in listed cases; (4) the Gopal replay diff is listed for the owner; (5) Gopal's anti-cheating tests still pass.
- Complexity: high. Build: Opus. Review: adversarial. Phone check: yes.
- Model guard: add a `doc_problems` entry to MODELS covering `doc_problems.py` and `help_verdict.py`, with its own version constant. Outputs: change (Gopal's words where D01 to D03 disagree).

### F2b. One problem list per document: income, utility, payslip, STR

- Goal: one STR state table and one answer per income paper, read by chips, the verdict, the gate and Gopal.
- Scope: `income_engine/str_route.py` (state tuples 52-62) becomes the one table; the word tables in `doc_chips_income.py` (172-175) derive from it; settle 'unconfirmed' (Status chip says verified, Year chip says partial, Gopal says fix it) and 'future' (Year chip says not; `income_engine/evidence.py:121` counts it as breached). `doc_problems` gains income, utility (`doc_chips.py`), payslip (`doc_chips_income.py` 50-70) and STR. `help_verdict.py` `_help_income_proof` (142-163) and `_help_utility_bill` (166-175) become readers. If the owner says yes (question 1), one Income card answer: the gate's set-aside rule moves into case facts and both the verdict and `services/income_gate.py` read it. Lead: KEY doc, goldens, `rulings.py` if a ruling changes.
- Acceptance: (1) each STR state has one row stating Status chip, Year chip, evidence breach and Gopal ask, with a test per state; (2) D06, D07 and the 'unconfirmed' and 'future' cases each have a test; (3) F0 shows every changed band and chip, listed for the owner before merge; (4) if question 1 is yes, a test proves the verdict and the gate give the same Income score.
- Complexity: high. Build: Opus. Review: adversarial. Phone check: yes.
- Model guard: `verdict_engine` bump if any chip or band changes; `services/income_gate.py` joins the `verdict_engine` files if it reads case facts; `doc_problems` bump. Outputs: change (money).

### F3a. Serve, do not derive (1): disqualifiers, read chips, status groups, Recommend gate

- Goal: the cockpit reads served keys instead of copying server lists.
- Scope: serve from `detail_blocks` (within the 38-query pin): the disqualifier and lead reason (`award.py` CONFIDENT_DISQUALIFIERS, line 100), read-chip weights (`card_points` WEIGHTS), status groups, and the Recommend gate. Web: drop CONFIDENT_DISQUALIFIERS (`cockpitVerdict.ts` 77-82), READ_CHIPS (172-178), the status sets in `cockpitStages.ts` (17, 19, 34, 353) and `cockpitTrail.ts` (102, 160), the Recommend gate in `deriveCockpit.ts` (129-141) and the box rule in `cockpitTrail.ts` (190-224, which already prefers the served `shows_reporting_date_box`). Retire disqualifier-drift, officerGateDrift, reportingDateBoxDrift, applicationStatusDrift and the case-fact parts of appMirrorDrift.
- Acceptance: (1) the same screens before and after over the fixtures (snapshot test of the cockpit); (2) each retired drift test is replaced by a server test of the served key; (3) the main GET query count does not rise.
- Complexity: medium. Build: Opus (eligibility wording). Review: adversarial. Phone check: yes (the Recommend gate).
- Model guard: none (served from versioned code). Outputs: none on screen (display only).

### F3b. Serve, do not derive (2): income notes, asks shown, parent name

- Goal: the web stops re-deciding income note order, which asks show, and the parent-name chip.
- Scope: serve income note rows from `card_notes.py` (`_letter_items`, 189); drop the SIBLINGS rule and order in `incomeNoteRows.ts` (28, 96). Serve the asks shown in the Action Centre and Outstanding panel; drop LATE_HIGHER_ASKS (`actionCentre.ts:284`, copies `higher_owed.LATE_ASK_STATUSES` line 85) and its use at `OutstandingPanel.tsx:119`. Serve the parent-name chip; drop the old rule in `fieldVerification.ts` (5-12) and its use in `cockpitDocFacts.ts`. Retire cardNotesDrift and the matching parts of chip-words-drift and doc-chip-parity.
- Acceptance: (1) cockpit and Action Centre screens unchanged over fixtures, except listed wording fixes; (2) each retired drift test has a server test; (3) the owner sees the listed wording changes on the phone.
- Complexity: medium. Build: Opus (money display). Review: adversarial. Phone check: yes.
- Model guard: add `card_notes` to MODELS. Outputs: small wording changes.

### F4. Anomaly fold and one code-to-text source

- Goal: a finding has one wording; the anomaly list keeps only true cross-document findings.
- Scope: `anomaly_engine.py` `_detect_ic_low_confidence` (358-366), `_detect_parent_ic_low_confidence` (369-375) and `_detect_document_not_genuine` (387-415) read case facts instead of re-deriving genuineness. The verdict ladder already raises `ic_low_confidence` and `document_not_genuine` (`verdict_ladder.py` 185-207, `doc_caveat` 210). One code-to-text key (TD-1213), shared by ladder, anomaly, Gopal and web. Lead: vocab_engine, goldens.
- Acceptance: (1) a test proves each overlapping code has one text; (2) F0 shows the anomaly list differs only by the folded codes; (3) Gopal still never says why a page looks wrong.
- Complexity: medium. Build: Opus (identity). Review: adversarial. Phone check: yes.
- Model guard: add `anomaly_engine` to MODELS. Outputs: change (wording).

### F5 (optional, later). Stored case-facts record

- Goal: a stored, versioned record per application, written on upload or answer; screens read it.
- Needs its own owner decision after F4 is live. About 2 sprints plus a migration. Not counted below.

## 4. Sprint count and why

9 sprints: F0, F1a, F1b, Fs, F2a, F2b, F3a, F3b, F4. The investigation guessed about 7. It grew because:
- F1 is split by risk. Read paths (F1a) are safe. Paths near writes (F1b) can serve a stale verdict, so they get their own sprint and review.
- Fs is a separate move-only sprint, so the four near-cap files have room before F2a and F2b change logic in them. Mixing moves with logic would hide real changes in the diff.
- Each sprint stays well under 40 files: F1a and F1b about 18 each, F2a and F2b about 15-20, F3a and F3b about 25.

## 5. Combined build order

1. Now, on branches (merge after v3.2.0): F0, F1a. Check 2 X0/X7a and Guna U1a as already planned.
2. After v3.2.0: F1b and Fs, beside Check 2 X1, X3a, X11a, X4, Gopal G0/G1a and Guna U1b/U1c.
3. F2a with Check 2 X11d, then Gopal's re-scoped G1b.
4. F2b, then Gopal's re-scoped G2a and G2b.
5. F3a, F3b and F4, with the rest of Check 2 (X3b to X3d2, X11b/c, X5, X6) and Guna U2 to U4. Guna U4a builds on F1 and X3a.
6. Decide on F5 once F1 to F4 are live and parity holds.

At most 2 builders at once. F1b and Check 2 X3a both touch `detail_blocks.py` and `upload_read.py`: run them one after the other, not side by side.

## 6. Owner questions

1. Should the Income card have one answer for the verdict and the gate?
   - A (recommended): yes. Case facts hold one Income answer that already sets aside unfinished family IC reads. F0 first counts how often the two differ today, and you see the list before F2b merges.
   - B: keep two answers, write down why, and add a test that names the difference.
2. May Check 2 X3a, X11a and X4 move earlier, to right after v3.2.0?
   - A (recommended): yes, so the asks door and the interview list land on the shared facts.
   - B: keep the Check 2 order; F3a and F3b wait for those phases.

No question is needed on Gopal's re-scope: Decision 1 = A settles it.

## 7. Changes needed in other plans (not edited here)

Gopal 2.0 (`docs/plans/2026-12-15-gopal-2-roadmap.md`):
- Section 4, Builders row (line 76): replace "Gopal code never imports `doc_chips_identity.py` (or any chip module)" with "Gopal reads the shared problem list (`doc_problems`), never re-checks a paper".
- G1a test 10 (line 429) and G1b test 13 (line 432): replace "no Gopal module imports a chip module" with "no Gopal module re-runs a match or genuineness check; codes come from `doc_problems`".
- G1b scope: `_help_student_ic` and `_help_parent_ic` read `doc_problems` (after F2a), including the ic_back_side case.
- G2a scope: the per-state STR causes come from the F2b STR table; `_help_income_proof` only words them; `str_reading_later` stays as a wording of the deferred state.
- G2b scope: income slots read `doc_problems` (after F2b).
- Test 1b (card coverage): codes come from `doc_problems`, not `help_verdict.py` plus `str_route.py`.
- Add dependencies: G1b after F2a; G2a and G2b after F2b.

Check 2 (`docs/plans/2026-12-16-check2-fixes-roadmap.md`):
- Section 8 (line 1187) order: X3a, X11a and X4 move to right after v3.2.0 (if question 2 is A).
- X11d (section 6.25a, line 1011): build with F2a; `ic_copy_match.py` feeds `doc_problems`; the edit to `serializers/documents.py` waits for Fs.
- X3a (section 6.6, line 483): the `detail_blocks` sync removal is sequenced after F1b, not beside it.
- X11a (section 6.23, line 921): the served interview-bound list becomes part of case facts.

Guna 2.0 (`docs/plans/2026-12-16-guna-2-roadmap.md`):
- U4a: build on F1 `case_facts` and the X3a asks door, not on the current filters.
- Section 13 dependencies: add F2a before G1b, and F2b before G2b, since Guna waits on those Gopal phases.

## 8. Risks

- A stale verdict after a write (F1). Guard: the snapshot rule, write-then-read tests, an adversarial review.
- Refactor digests changing files in the `verdict_engine` list may force a version bump and a replay, which costs time (open fact 1).
- Plans collide on the same files: `detail_blocks.py`, `help_verdict.py`, `serializers/documents.py`, `upload_read.py`. Guard: the order in section 5; never two builders on one file.
- Parity turns up hidden differences (for example the two Income scores). Guard: list them for the owner; never fix silently.
- The 600-line cap. Guard: Fs first; F-phases must lower line counts.
- Lead workload: F0, F2a, F2b and F4 each need lead edits (goldens, vocab, adapters, KEY doc).

## 9. Open facts

1. How `model_guard` treats a digest change with no output change (bump needed, or a refactor note?). Read the guard before F1a.
2. How often the verdict and gate Income scores differ on live data. Needs a read-only dry run by a lead helper, no AI calls.
3. Whether the eval replay makes any AI calls (believed: stored reads only). Check before F0.
4. Exact lines in `gap_engine.py` and `profile_inputs.py` for the ask filters (the report's 186-200 and 272-287 have drifted; `_render_qa` is near profile_inputs.py:271). Re-find in F1a.
5. The Guna label cites (section 5 of the investigation) were not re-checked.

## 10. Cost estimate

9 sprints for F0 to F4. Seven are Opus builds with adversarial review (F1a, F1b, F2a, F2b, F3a, F3b, F4); two are Sonnet (F0, Fs). Five need an owner phone check (F2a, F2b, F3a, F3b, F4). F5 would add about 2 sprints. No AI spend: no phase calls Gemini or re-reads papers.

## Appendix A. Investigation evidence (copied from the 16 Dec investigation, cites re-checked)

Marks: (ok) re-checked on 16 Dec; (moved) re-checked, line changed, new line given; (copied) not re-checked.

### A.1 Fact table

| # | Fact | Decided | Re-decided elsewhere | Disagreement |
|---|------|---------|----------------------|--------------|
| 1 | Identity confirmed | verdict_identity.py, verdict_engine.py | help_verdict.py `_help_student_ic` 32, `_help_parent_ic` 55 (moved); anomaly_engine.py 358-375 (ok); serializers/documents.py 279-302 (copied); fieldVerification.ts 5-12 (ok); cockpitDocFacts.ts ~149 (ok) | Gopal vs identity chip (D01); web parentName chip vs server chip (C11) |
| 2 | Document genuine | `_suspect_genuineness` verdict_engine.py 489-500 (ok); verdict_ladder.py 185-207 and `doc_caveat` 210 (moved from 193-215) | anomaly_engine.py `ic_low_confidence` 366, `parent_ic_low_confidence` 375, `document_not_genuine` 415 (ok); help_verdict.py `verdict_for_document` 240 (moved from 238) | the same finding with up to four texts (TD-1213) |
| 3 | STR state | income_engine/str_route.py: STR_RED_STATES 52, STR_FAILED_STATES 55, STR_COACH_STATES 59, STR_NOT_THIS_YEAR_STATES 62 (ok) | doc_chips_income.py `_V12_STR_STATUS_WORDS` 172-173, `_V12_STR_YEAR` 174-175 (ok); income_engine/evidence.py 121 (ok; path corrected) | 'unconfirmed': Status verified, Year partial, Gopal fix it. 'future': Year not, evidence breached |
| 4 | Income band and route | verdict_income*.py, income_engine/*, card_points_income.py | card_chips_income.py; incomeNoteRows.ts SIBLINGS 28, sibling STR rule 96 (moved from 94-99); services/income_gate.py `scored_card` 94-106 (new) | web note order vs card_notes.py `_letter_items` 189 (ok); verdict vs gate Income score (new) |
| 5 | Household and earners | income_engine, family roster | anomaly_engine household findings; familyRosterDrift | wording (flow map, copied) |
| 6 | Academic band | verdict_academic.py, academic_engine.py | help_verdict.py `_help_results_slip` 83 (moved) | Gopal ignores slip IC and exam year (D02); academic_engine.py 665-667 (ok) |
| 7 | Pathway / offer | verdict_pathway, pathway_engine.py, doc_chips_offer.py | help_verdict.py `_help_offer_letter` 119 (ok) vs card_chips.py 30-36 (ok) | D03 |
| 8 | Utility and payslip freshness | doc_chips.py 350+ (copied), doc_chips_income.py 50-70 (copied) | help_verdict.py `_help_income_proof` 142-163, `_help_utility_bill` 166-175 (moved) | D06, D07 |
| 9 | Open asks | resolution.py `sync_resolution_items` 175 (ok), `add_officer_item` 309 (ok), check2_queries.py `sync_check2_queries` 277 (ok) | actionCentre.ts 220-232 (ok), LATE_HIGHER_ASKS 284 (ok); OutstandingPanel.tsx 119 (ok) | GET creates asks: detail_blocks.py 263-264 (ok); upload syncs only system asks: upload_read.py 371-372 (ok); profile vs gap filters (open fact 4) |
| 10 | Interview-bound items | views_admin/interviews.py `_NEEDS_INTERVIEW_AMBERS` 48 (moved from 46-48) | deriveCockpit.ts agenda 81-110 (ok); cockpitVerdict.ts INTERVIEW_SIGNALS 136 (ok) | income_declared_probable / income_salary_unsure missing from the agenda (verdict_income_salary.py 249, 419, 581, copied); check2_queries.py 38 imports `completeness_gaps` (ok) |
| 11 | Disqualifiers and lead reason | award.py CONFIDENT_DISQUALIFIERS 100 (ok) | cockpitVerdict.ts 77-82 (ok); READ_CHIPS 172-178 (ok) | drift tests only |
| 12 | Status and Recommend gate | models and server status lists | cockpitStages.ts 17, 19, 34 (ok); deriveCockpit.ts 129-141 (moved from 128-139); cockpitTrail.ts 190-224 (moved from 191) | QC_ACCEPTED_STATES was once wrong for 47 of 143 records (copied) |
| 13 | Profile and gap inputs | profile_inputs.py, gap_engine.py | each rebuilds the verdict | ask filters differ (open fact 4) |

### A.2 build_verdict callers (ok; build_verdict is at verdict_engine.py:510, not 509)

Production: card_blocks.py:135, card_chips.py:391, check2_confirms.py:142, fact_bands.py:122, gap_engine.py:150, profile_engine.py:323, resolution.py:154, serializers_admin/detail_blocks.py:60, services/pre_interview.py:99, submission_review.py:53, verdict_narrative.py:175, views_admin/interviews.py:81, views_admin/verdict.py:148 and :284. Scripts: eval/chip_dry_run.py:67, eval/offer_s6_dry_run.py:142, eval/replay/lens_human_rows.py:214, band_shift_report.py:89, :120, :371, family_earners_dry_run.py:92.

### A.3 Snapshot scopes (ok)

views_admin/applications.py:53, :255; views_admin/interviews.py:231; views_admin/resolution.py:40, :95; views/consent.py:75; services/consent_blockers.py:50, :152; services/income_gate.py:101, :117; services/document_gate.py:57; card_chips.py:322, :410; card_chips_income.py:167, :577; card_notes.py:372; recent_letter.py:234; serializers_admin/required_docs.py:201; verdict_income_salary.py:549.

### A.4 Readers of consent_blockers and the income gate (ok)

- consent_blockers: views/consent.py `_consent_gate` 30-34 (GET 84, POST 122); nudge.py 56-57; serializers_admin/detail_blocks.py 298-321; management/commands stuck_report.py 36, band_shift_report.py 122; document_replace.py 173-176.
- income gate: views/consent.py 17, 44; services/completeness.py 19, 91; serializers_admin/required_docs.py 96-97 (`scored_card`); family_earners_dry_run.py 106.

### A.5 Served-once keys in detail_blocks (moved)

household_check 120, income_shown 141, qc_floor_facts 203, shows_reporting_date_box 209, resolution_items 255, handoff 291, consent_blockers 298, required_doc_rows 331.

### A.6 Anomaly and ladder overlap (split item 2, ok)

The ladder (`verdict_ladder.py` 185-207) raises `ic_low_confidence` for identity, `offer_not_official` for a fake offer, and `document_not_genuine` otherwise, via `doc_caveat` (210). The anomaly list raises the same `ic_low_confidence` (366) and `document_not_genuine` (415), plus `parent_ic_low_confidence` (375), from the same genuineness bands. Three codes overlap; F4 folds them.

## Review log

(empty)
