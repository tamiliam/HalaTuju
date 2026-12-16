# Untangle roadmap: one place decides each case fact (16 Dec 2026)

Status: DRAFT for lead and owner review (round 1 fold in progress). Docs only. Nothing is built before v3.2.0 (about 21 Dec): every phase, F0 included, starts after the release, as the owner ruled ("A A", docs/decisions.md) and as the release freeze requires.

Owner ruling (docs/decisions.md, 16 Dec 2026, reply "A A"):
- Decision 1 = A. When Gopal and a chip disagree, the chip wins. One problem list per document; Gopal only puts it into words. This lifts the Gopal 2.0 rule "never import a chip module". Gopal's anti-cheating rules stay: he never says why a page looks wrong, and never shows scores or bands.
- Decision 2 = A. One shared case-facts result per request. No new table. A pure refactor, proven by parity tests and the eval replay. A stored, versioned facts record (F5) is deferred to a later, optional phase with its own owner decision.

## For the owner, in plain words

- Today about 14 server screens each work out the student's verdict again for themselves. Only one keeps a copy.
- Gopal checks each paper in his own way. So Gopal and the card can disagree about the same paper. For example, an STR marked "unconfirmed" shows a green chip, but Gopal tells the student to fix it.
- The browser re-decides about 10 things itself. 54 "drift" tests (about 22 of them about case facts) keep its hand copies in line with the server.
- The plan: work out the facts once per request, then let every screen, Gopal, Guna and the interview list only read them.
- Your table ruling ("one fact, one home") is part of this plan: programme rules (H1), referral source (H2), and personal and money details (H3).
- 13 sprints are firm: 10 for the case facts (F0 to F4) and 3 for the tables (H1a, H2, H3a). Up to 2 more (H1b, H3b) only if H1a or H3a find data that must move, and only with your yes. The optional stored record (F5) would add about 2 more; you decide on it later.
- Nothing starts before v3.2.0.
- F0, Fs, F1a and F1b change nothing you can see. Tests prove the screens stay the same. F1b still gets one short phone check of the asks list, because opening a case can raise asks and email the student.
- Sprints that touch identity, money or eligibility get an Opus build, a hostile review and your phone check. Any change to live data, and any dropped table, needs your separate yes.
- Gopal's G1b now waits for F2a, so Guna from U1b onward starts about one sprint later (section 5).
- It keeps the Check 2 order (X1, then X2, then X3a) and changes the scope of three Gopal phases. The exact changes are in section 7; those plans are not edited here.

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
- The F1 cache rule, from `document_snapshot.py` (TD-282) and widened from documents to every verdict input: never open a case-facts scope around a write to any verdict input (documents, the application, the profile, the cohort, the asks). Open it after the request's own writes; key each entry by (concrete model, pk), that is (ScholarshipApplication, pk); use an explicit scope (not middleware); clear the entry on every write to an input; every sync that writes builds fresh and never joins a scope; prove ON equals OFF byte for byte.
- A pure-refactor phase must show the parity harness (F0) and the eval replay unchanged. Any difference found is a finding for the owner, never a silent fix.
- Every phase: targeted tests while building, full suite once before the push, a fresh reviewer reads the diff, at most 3 review rounds.
- Each build brief ends with: "Stop after your first compact. Commit your work. Send back a split plan."

## 3. Phases

Paths are under `halatuju_api/apps/scholarship/` unless they start with `halatuju-web/`.

### F0. Parity harness (test-only)

- Goal: record what every decider says today, so later phases can prove "no change" or show exactly what changed.
- Scope: a new test helper `tests/parity/case_facts_record.py` and test `tests/test_case_facts_parity.py`. Over the test fixtures, record: build_verdict output, card chips and points, Gopal codes (`help_verdict.verdict_for_document`, line 240), anomalies, the interview agenda, `consent_blockers`, both Income card scores, and the served keys of `detail_blocks` (household_check 120, income_shown 141, qc_floor_facts 203, shows_reporting_date_box 209, resolution_items 255, handoff 291, consent_blockers 298, required_doc_rows 331). A replay hook for the eval set is written into the hand-back for the lead (`eval/replay/settings.py` is lead-owned).
- Verdict-input inventory (B2), written as a test-side table: every model and field the verdict and the other deciders read, and where each is written. Known on 16 Dec:
  - `ApplicantDocument` (every field the readers use);
  - `ScholarshipApplication`: `income_route`, `income_earner`, `income_working_members`, the pathway fields (autofilled from an offer), `profile_completed_at`, the family roster, and these fields that the decision-record fingerprint (`verdict_context.py` `DECLARED_FIELDS`, line 68) leaves out: `other_scholarships` (`income_engine/followups.py:36`), `siblings_in_school` and `siblings_in_tertiary` (`income_engine/gaps.py:202-203`, `income_engine/occupation.py:31, 39`), `father_occupation_other` and `mother_occupation_other` (`income_engine/informal.py:137, 140`), `pre_u_track` (`pathway_engine.py:329`), `pre_u_institution` (`pathway_engine.py:414`);
  - `ResolutionItem` params: the student's `payslip_claim` answer (`income_engine/informal.py:105-120`) and `pension_claim` answer (`income_engine/pension.py:100-113`), plus item status (resolve, reopen);
  - `StudentProfile` and `ScholarshipCohort`.
  - Every bulk `.update()` on these models, because it sends no signal (for example the reopen at `resolution.py:277`).
  - The fingerprint gap goes to the lead as a TD candidate (`verdict_context.py` is lead-owned).
- Staleness baseline: record write-then-read sequences on one application object (today's `_cached_verdict` can outlive a write: `card_blocks.py` 128-136 says the gate may run again on the same object after an upload). Today's behaviour is the baseline. Any case where today serves a stale verdict is listed for the lead as a TD, never fixed silently inside F1.
- Acceptance: (1) the record is stable over two runs; (2) a deliberate one-line change in a chip rule makes the parity test fail and names the field; (3) it counts how often the two Income scores differ on fixtures and prints the cases, with points, band and best earner for each (input to question 1); (4) no production file changes; (5) the input inventory names every field listed above.
- After F0, for question 1: a lead helper counts the same difference on live data (read-only, no AI calls, owner yes first).
- Complexity: low. Build: Sonnet. Review: Sonnet. Phone check: no.
- Model guard: none. Outputs: none (test-only).

### F1a. Case facts per request: the read paths (including the GET that writes)

- Goal: build the verdict once per request on the admin and student GET screens, and never serve a verdict from before a write.
- Scope:
  - New `case_facts.py`: a ContextVar whose entries are keyed by (ScholarshipApplication, pk), opened by `case_facts_scope(app)` beside the existing snapshot scopes, joined if already open. `case_facts.verdict(app)` returns the entry or builds it.
  - One rule for the three stores of `_cached_verdict`: `serializers_admin/detail_blocks.py` `_verdict` (54-62, stored at 61, reused at 282 and 313), `card_chips.py` `application_verdict` (384-393, stored at 392) and `views/consent.py:79` (a GET, inside `snapshot_unless_open` at 75) all become `case_facts.verdict(app)`. The on-object `_cached_verdict` attribute is removed. Its readers `card_blocks.verdict_of` (127-136) and `card_notes.py` 370-373 read `case_facts.verdict(app)`.
  - Cleared by every write to a verdict input (F0 inventory): `post_save` and `post_delete` on `ApplicantDocument`, `ScholarshipApplication`, `StudentProfile`, `ScholarshipCohort` and `ResolutionItem` clear the entry for the application concerned (a profile or cohort write clears every open entry). A bulk `.update()` sends no signal, so it clears explicitly (the reopen at `resolution.py:277`; any other the inventory finds).
  - A test-time guard on the same signals fails any test in which a write runs while a scope is open for that application. In production the clear makes a missed path serve fresh, not stale.
  - Syncs always build fresh: `sync_resolution_items` (`resolution.py:175`, which reaches `build_verdict` at 154 through `_ticketable_unresolved` at 149, called at 205), `after_document_deleted` (252), `check2_queries.sync_check2_queries` and `check2_confirms.py` 141-142 call `build_verdict` directly and never read or join a scope.
  - The GET that writes: `views_admin/applications.py:255` opens `document_snapshot` around `_detail_payload`, and its comment (247-253) says this GET is NOT read-only. `detail_blocks.get_resolution_items` (255) runs `sync_resolution_items` and `sync_check2_queries` at 263-264, which create and resolve asks and can email the student. F1a moves those two calls out of `get_resolution_items` into `_detail_payload` (`applications.py:53`), before the case-facts scope opens. Check 2 X3a later removes them from the GET.
  - Scope openers, each opened only after the request's own writes: `views_admin/applications.py:53` and `:255`; `views_admin/resolution.py:40` and `:95` (POSTs: the write runs first, then `_detail_payload`); `views_admin/interviews.py:231` (submit POST); `views/consent.py:75` (GET).
  - Move the GET readers: `card_blocks.py:135`, `card_chips.py:391`, `fact_bands.py:122`, `gap_engine.py:150`, `profile_engine.py:323`, `submission_review.py:53`, `verdict_narrative.py:175`, `views_admin/interviews.py:81`, `views_admin/verdict.py:284` (floor facts, read only).
- Acceptance: (1) F0 parity identical; (2) eval replay identical; (3) an ON==OFF byte-identical test like `test_document_snapshot.py`, comparing the first open as well as a warmed one; (4) the query budget in code-standards.json for the main GET falls or stays the same, never rises; (5) a counter test proves `build_verdict` runs once per GET, plus one fresh build per sync that writes; (6) a test proves the cache is gone after the scope closes; (7) for each input model, a test proves a write inside an open scope fails the guard, and a write outside a scope clears the entry so the next read rebuilds; (8) a test proves the two syncs run before the scope opens on the cockpit GET.
- Complexity: medium. Build: Opus (every eligibility screen reads it). Review: adversarial. Phone check: no (no output change).
- Model guard: `card_chips.py` and `document_snapshot.py` are in the `verdict_engine` files, so their digests change. Follow the guard's rule for a no-output change (open fact 1). Outputs: none (pure refactor).

### F1b. Case facts per request: the paths near writes

- Goal: the same, on the paths that write and then read, without ever serving a stale verdict.
- Needs: F1a (the scope, the clear and the guard) and Fs (room in `upload_read.py`, `card_chips_income.py`, `verdict_income_salary.py`).
- Write chains (each write runs with no scope open; each sync after it builds fresh; the next read sees the new state):
  - Consent POST, `views/consent.py`: `_consent_gate` at 122 is a read BEFORE any save (a scope may open for it and must close before the save); `record_consent` at 175; `reconcile_income_route(app, by='auto_consent')` at 188, which goes to `services/assignment.py:569` `reconcile_income_route`, then `income_route_follow.align_route_to_documents` (58), then `assignment.switch_income_route` (534; saves the route at 558; `sync_resolution_items` at 564-565).
  - Student self-serve route switch: `views/applications.py:224` calls `switch_income_route` (same save and sync).
  - Route follow: `income_route_follow.follow_documents` (161) and `align_route_to_documents` (58) call `switch_income_route` at 68 and 82.
  - Upload, `upload_read.py`: `sync_resolution_items` at 371-372, `follow_documents` at 373-374, `autofill_pathway_from_offer` at 379-382 (`services/offer_sync.py:185`, a pathway write), `follow_documents` again at 506 and 519.
  - Delete, `views/documents.py` 385-388: `after_document_deleted` (`resolution.py:252`, which reopens asks and syncs) then `follow_documents`.
  - Asks: the bulk reopen `.update()` at `resolution.py:277` (explicit clear); the student's resolve of a `payslip_claim` or `pension_claim` ask (`views/resolution.py`); the officer's resolve, reopen and "Ask again" (`views_admin/resolution.py` 40, 95, 150-164).
- Readers near writes, moved to `case_facts.verdict(app)`: `services/consent_blockers.py` (50, 152), `services/income_gate.py` (101, 117), `services/document_gate.py` (57, 73: the `_HELD` memo folds into case facts), `views_admin/verdict.py:148` (freeze), `services/pre_interview.py:99`, `recent_letter.py:234`, `serializers_admin/required_docs.py:201`, `card_chips_income.py` (167, 577), `verdict_income_salary.py:549`. `check2_confirms.py:142` stays a fresh build (it runs inside a sync).
- Scripts (`management/commands/band_shift_report.py`, `management/commands/family_earners_dry_run.py`, `management/commands/realign_income_routes.py`, eval dry runs) stay as they are or open a scope per application.
- Acceptance: (1) F0 parity and replay identical; (2) one write-then-read test per write kind, each proving that the next read and the next sync in the same request see the new state: consent with an automatic route switch; the student's route switch; upload with route follow; pathway autofill from an offer; the student's resolve of `payslip_claim` and of `pension_claim`; the officer's resolve and reopen; document delete; a new document; (3) a test proves no scope is open while any write runs (mirror the snapshot's "no write path may open a snapshot" test); (4) `upload_read.py` does not grow (it is at 597: Fs makes room first).
- Complexity: high. Build: Opus. Review: adversarial, by a fresh Opus reviewer. Phone check: light. After deploy, the owner opens one test case and checks that its asks list (the student's Action Centre and the cockpit box) is the same as before, since these paths raise asks and send emails.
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
- Scope: `income_engine/str_route.py` (state tuples 52-62) becomes the one table; the word tables in `doc_chips_income.py` (172-175) derive from it; settle 'unconfirmed' (Status chip says verified, Year chip says partial, Gopal says fix it) and 'future' (Year chip says not; `income_engine/evidence.py:121` counts it as breached). `doc_problems` gains income, utility (`doc_chips.py`), payslip (`doc_chips_income.py` 50-70) and STR. `help_verdict.py` `_help_income_proof` (142-163) and `_help_utility_bill` (166-175) become readers. If the owner picks A in question 1, one Income card answer is built once in case facts with the chips' narrower "still reading" rule (only the Name and IC No rows of a family IC wait; the Type chip and the link row still count), and both the verdict and `services/income_gate.py` read it. If B, each difference is written down and pinned by a test. The verdict never takes the gate's whole-entry set-aside (it would drop a suspect parent IC's Type chip). Needs F2a, F1b and Fs. Lead: KEY doc, goldens, `rulings.py` if a ruling changes.
- Acceptance: (1) each STR state has one row stating Status chip, Year chip, evidence breach and Gopal ask, with a test per state; (2) D06, D07 and the 'unconfirmed' and 'future' cases each have a test; (3) F0 shows every changed band and chip, listed for the owner before merge; (4) if question 1 is A, a test proves the verdict and the gate give the same Income score, and a test proves a suspect family IC's Type chip still counts while its read is held up; if B, one test per listed difference.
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

### H. One fact, one home (owner ruling "A on table findings", docs/decisions.md, 16 Dec)

Source: `docs/audits/2026-12-16-db-tables-report.md`, findings H1 to H3; `docs/technical-debt.md` TD-1226, TD-1227, TD-1228. Model paths under `halatuju_api/apps/`. A live data move, a migration that changes live data, or a table drop is never done without the owner's separate yes; a drop cannot be undone.

#### H1a. Programme owner and rules: one reader (TD-1226)

- Goal: one place answers "who owns this programme and what are its rules"; every reader asks that place.
- Scope: list every programme-level field held on both `ScholarshipCohort` (`scholarship/models/programmes.py:185`; its note at :192 says it "historically did TWO jobs") and `Programme` (`programmes.py:10`), with its readers and writers, and tenant ownership (`courses/models/organisations.py:55` points at `ScholarshipCohort.owning_organisation`). Add one reader seam that returns the owner and the rules for an application and names which model is the truth today. Move every reader onto it. No data moves.
- Acceptance: (1) a test lists every such field and fails when one is read directly, not through the seam; (2) F0 parity identical; (3) a read-only helper count (owner yes, no AI calls) of live programmes where the two homes disagree, listed for the owner, never fixed silently.
- Needs: F1b (the eligibility readers it moves read case-facts inputs).
- Complexity: medium. Build: Opus (eligibility). Review: adversarial. Phone check: yes (one programme's apply form and a case's eligibility screen read the same as before).
- Migrations: none. Deploy: one.

#### H1b (conditional). Programme owner and rules: move the data

- Only if H1a finds fields that must move to one table. Scope: a migration and a live data move, owner yes first; dropping the old columns is a further owner yes.
- Acceptance: F0 parity identical; a before and after count of moved rows, listed for the owner.
- Complexity: medium. Build: Opus. Review: adversarial. Phone check: yes. Migrations: yes. Deploy: one.

#### H2. Referral source: document the homes, drop the backups (TD-1227)

- Goal: each referral fact has one documented home.
- Facts (16 Dec): the old `PartnerOrganisation.programme` column is already dropped (`courses/migrations/0080_drop_partner_organisation_programme.py`). The homes left hold different facts, not copies: `ReferralSource` and `ProgrammeReferralSource` (the sources and their programme links); `StudentProfile.referral_source` (first touch) and `StudentProfile.referred_by_org`; `ScholarshipApplication.referral_code` and its source link (per application).
- Scope: document the three facts and their homes in the schema docs; a helper confirms read-only that the 0080 column is gone on live; then one change drops the 5 backup tables (`referral_link_backup_20261009`, `partner_org_programme_backup_td379`, `referral_chip_backup_20261019`, `student_profile_source_backup_sources_d`, `partner_org_show_in_apply_backup_sources_d`), only after v3.2.0 and only with the owner's separate yes.
- Acceptance: (1) the schema docs name each referral fact and its one home; (2) a read-only helper count shows each backup's row count before the drop, listed for the owner with the drop request; (3) `makemigrations --check` clean.
- Complexity: low. Build: Sonnet. Review: Sonnet. Phone check: no (attribution only, no money or eligibility). Migrations: the drop only. Deploy: one.

#### H3a. Personal and money details: the list and one reader each (TD-1228)

- Goal: for each personal or money detail held on both the student profile (`api_student_profiles`) and the application (`scholarship_applications`), one side is named the truth and readers read it through one reader.
- Scope: list the duplicated fields (`courses/models/student.py:91` calls the profile "canonical source for the B40 Assistance Programme"; the application copies at submit). For each, name the truth (for example the profile before submit, the application after) and add one reader. Move the verdict-input readers (F0 inventory) onto it. No data moves.
- Acceptance: (1) a table in the schema docs: field, both homes, the truth, the reader; (2) a test fails when a listed field is read directly; (3) F0 parity identical; (4) a read-only helper count (owner yes, counts only, no personal data copied out) of live rows where the two homes disagree, listed for the owner.
- Needs: F1b and F2b (it moves readers of verdict inputs).
- Complexity: high. Build: Opus (identity, money). Review: adversarial. Phone check: yes (one test case's profile, apply form and cockpit show the same details as before).
- Migrations: none. Deploy: one.

#### H3b (conditional). Personal and money details: fix the data

- Only if H3a finds live rows that disagree or a field that must move. Scope: a migration and a data fix, owner yes before any live data changes.
- Acceptance: F0 parity identical; before and after counts listed for the owner.
- Complexity: high. Build: Opus. Review: adversarial. Phone check: yes. Migrations: yes. Deploy: one.

### F5 (optional, later). Stored case-facts record

- Goal: a stored, versioned record per application, written on upload or answer; screens read it.
- Needs its own owner decision after F4 is live. About 2 sprints plus a migration. Not counted below.

## 4. Sprint count and why

13 sprints are firm:
- case facts (10): F0, F1a, F1b, Fs, F2a, F2b, F3a, F3b, F3c, F4;
- one fact, one home (3): H1a, H2, H3a.

Up to 2 more are conditional: H1b and H3b, only if H1a or H3a find data that must move, and each only with the owner's yes. F5 (optional, about 2 sprints) is not counted.

The first count was 9 (the investigation guessed about 7). It grew because:
- F1 is split by risk. F1a covers the read paths and the cockpit GET that writes. F1b covers the write chains (consent, route switch and follow, upload, pathway autofill, asks, delete), each with its own test. A stale verdict there would be saved as asks and emailed, so it gets its own sprint and an Opus reviewer.
- Fs is a separate move-only sprint, so the four near-cap files have room before F1b, F2b and Check 2 X12a change logic in them. Mixing moves with logic would hide real changes in the diff.
- F3 is split three ways (F3a server keys, F3b web cockpit, F3c web income notes, Action Centre and parent name), so each sprint stays on one stack and under the file cap. (Section 3 still shows the old two-way F3 text; the round 1 fold part 2 rewrites it.)
- The owner's table ruling (16 Dec) adds H1a, H2 and H3a, and the conditional H1b and H3b.
- Each sprint stays well under 40 files: F1a and F1b about 18 to 22 each, F2a and F2b about 15 to 20, each F3 part about 12 to 15, H phases about 5 to 15.

Rails: Opus build with an adversarial review for F1a, F1b, F2a, F2b, F3a, F3b, F3c, F4, H1a and H3a (and H1b, H3b); Sonnet for F0, Fs and H2. Owner phone check for F2a, F2b, F3a, F3b, F3c, F4, H1a and H3a (and H1b, H3b), plus the light asks-list check after F1b.

## 5. Combined build order

Nothing starts before v3.2.0. At most 2 builders at once (lane A and lane B). Two phases that edit the same file never run side by side; the `messages/{en,ms,ta}.json` files are the one exception, rebased as the Check 2 plan (section 8) already allows. Guna's prerequisites (U1a after G1a, U1b after G1b) and Check 2's chain (X1, then X2a and X2b, then X3a) are kept.

| Step | Lane A | Lane B | No builder (owner, lead, helper) |
|---|---|---|---|
| 1 | Gopal G1a | F0, then Check 2 X7a | Check 2 X0, Gopal G0, Guna U0 |
| 2 | F2a | Guna U1a | |
| 3 | Gopal G1b | Fs | |
| 4 | Guna U1b, then U1c | Check 2 X1, then X12a, then X12b | lead answers Check 2 Q11 before X12a |
| 5 | F1a | Check 2 X2a, then X2b | |
| 6 | F1b | Check 2 X11a, then H2 | owner yes before the H2 drop; F0 live count for question 1 |
| 7 | F2b | Check 2 X3a, X3b, X3c, X3d1, X3d2 (one at a time) | owner answers question 1 before F2b starts |
| 8 | Gopal G2a, then G2b | Check 2 X11d (in the TD-1162 lane), then X11b, X11c | |
| 9 | F3a | H1a | |
| 10 | F3b | H3a | |
| 11 | F3c | (Check 2 continues: X5, X6a to X6c) | |
| 12 | F4 | (Check 2 X4, after F3c) | H1b and H3b only if needed, each with owner yes |

Then: decide on F5 once F1 to F4 are live and parity holds. Free lane slots from step 7 on take the rest of Guna (U2; U3 after Gopal G3; U4a after X3a; U4b after X2a; U5), Gopal G3 to G5, and Check 2 X7b, X8, X9a to X9c, X10 and X3e, each in its own plan's order and never beside a phase that shares a file below.

Dependencies and the files that keep phases apart:

| Phase | Needs | Files it edits that another phase also edits |
|---|---|---|
| F0 | v3.2.0 | none (tests only) |
| F2a | F0 | `help_verdict.py` (also G1b, G2a, G2b) |
| G1b | G1a, F2a | `help_verdict.py` |
| Fs | F0 | `upload_read.py`, `serializers/documents.py`, `card_chips_income.py`, `verdict_income_salary.py` |
| U1b | G1b | `gap_engine.py`, `profile_inputs.py` (also F1a, X7b) |
| X1 | v3.2.0 | `detail_blocks.py`, `views_admin/resolution.py` |
| X12a, X12b | Fs; lead answer to Check 2 Q11 | `card_notes.py`, `card_chips_income.py`, `doc_chips_income.py`, `incomeNoteRows.ts` |
| F1a | F0, X1, U1b, X12a | `detail_blocks.py`, `gap_engine.py`, `card_notes.py`, `card_chips.py`, `views_admin/interviews.py` |
| X2a, X2b | X1 | `OutstandingPanel.tsx`, `ActionCard.tsx`, `actionCentre.ts` |
| F1b | F1a, Fs | `upload_read.py`, `card_chips_income.py`, `verdict_income_salary.py`, `resolution.py`, consent and gate services |
| X11a | F1a (shares `detail_blocks.py` and `views_admin/interviews.py`) | `detail_blocks.py`, `views_admin/interviews.py`, `cockpitVerdict.ts` |
| H2 | v3.2.0; owner yes for the drop | none shared |
| F2b | F2a, F1b, Fs; owner answer to question 1 | `help_verdict.py`, `doc_chips_income.py`, `str_route.py`, `services/income_gate.py` |
| X3a to X3d2 | X2a, X2b, F1b | `detail_blocks.py`, `upload_read.py`, `views/resolution.py`, `resolution.py` |
| G2a, G2b | F2b; G2b also X12a, X12b | `help_verdict.py`, `incomeNoteRows.ts` |
| X11d | F2a, Fs, TD-1162 | `serializers/documents.py`, `doc_problems.py` |
| F3a | F1b, X1, X11a, X3a | `detail_blocks.py`, `award.py` |
| H1a | F1b | programme models and their readers |
| F3b | F3a | `cockpitVerdict.ts`, `cockpitStages.ts`, `cockpitTrail.ts`, `deriveCockpit.ts` |
| H3a | F1b, F2b | profile and application readers |
| F3c | F3b, X2a, X2b, X3c, G2b | `incomeNoteRows.ts`, `actionCentre.ts`, `OutstandingPanel.tsx`, `fieldVerification.ts` |
| F4 | X11a, F2a, X11d | `anomaly_engine.py`, `doc_problems.py` |
| X4 | Check 2 order; F3c merged | `detail_blocks.py`, `actionCentre.ts` |

What it costs Guna, in plain words: in Gopal's own plan G1b follows G1a straight away. Here G1b waits for F2a, so it starts about one sprint later. Guna U1b needs G1b, so U1b and everything after it (U2 to U5) start about one sprint later. U1a and U1c do not move (they need only G1a). U4a now builds on F1 and Check 2 X3a (section 7); if X3a is not done when U4a would start, U4a slips about one more sprint. U3 already waits for Gopal G3. Note: Guna's status line says "after Gopal G1 (G1a and G1b merged)", while its section 13 lets U1a need only G1a. This order follows section 13; if the lead keeps the status line, U1a and U1c also start about one sprint later.

## 6. Owner questions

1. Should the Income card have one answer for the verdict and the gate? Asked only after F0 has counted, on the test fixtures, how often the two answers differ, and a lead helper has counted the same on live data (read-only, no AI calls, your yes first). You see how many cases differ, and by how many points, band steps and which earner, before you choose.
   Today the consent and document gate (`services/income_gate.py` 33-62) sets aside a family member's whole IC entry while our read of it is unfinished, including the Type chip (the genuineness check) and the link row. The verdict (`verdict_income_salary.py` 432-439) sets nothing aside; the chips grey only the Name and IC No rows while reading (`doc_chips_identity.py` 190-199). So the two can give different points, band and best earner.
   - A (recommended): one Income answer, built once in case facts, using the chips' narrower "still reading" rule: only the Name and IC No rows wait; the Type chip and the link row still count. Risk: while our read of a family IC is held up, the gate now scores that IC's Type and link rows, so a family's gate score can be lower than today until the read finishes.
   - B: keep two answers. Write down why each differs and pin each difference with a test. Risk: the officer's card and the consent gate keep using different numbers for the same family.
   - Not offered: the verdict taking the gate's whole-entry set-aside. It would drop a suspect parent IC's Type chip whenever our read is held up, so a doubtful card would stop counting against the case.
   - Either way F2b is money and eligibility: Opus build, adversarial review and your phone check before it goes live.

No question is needed on Gopal's re-scope: Decision 1 = A settles it. The earlier question on moving Check 2 X3a, X11a and X4 earlier is dropped: the order in section 5 keeps Check 2's own chain (X1, then X2a and X2b, then X3a).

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

- Round 1 fold part 1 (B1-B6) done; part 2 pending.
