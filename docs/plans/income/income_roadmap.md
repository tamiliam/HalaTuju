# HalaTuju: Income step overhaul. Roadmap (APPROVED)

## Sprint IDs (standard of 17 Dec 2026)

Plan code `INC` (see `docs/plans/plan-codes.md`). IDs are permanent; the old names below stay in the body in brackets.

| ID | Goal | Status | Commit |
|---|---|---|---|
| INC-01 | Sprint 1 quiet bill and EPF noise, fix misleading words | done | 85493def9 to 9dbccea8e |
| INC-02 | Sprint 1b I do not have this on every Check 2 ask | done | 30c14194c |
| INC-03 | Sprint 2 Important and Useful tiers | done | 14bb81cd4 |
| INC-04 | Sprint 2b student Action Centre groups, Useful fold | done | db44f99ea |
| INC-05 | Sprint 3 join the double asks, one card per working person | planned (no commit found 17 Dec; in no new plan; the per-working-member ladder is folded into CK2-11/CK2-13 as named scope, see the 17 Dec update) |  |
| INC-06 | Sprint 4 pension / benefit proof slot (backend) | MERGED into CK2-12 (owner, 17 Dec 2026), plus 2 lines: read the amount and the earner name; a pension passes the income gate like a payslip |  |
| INC-07 | Sprint 5 pension card in the income wizard | DROPPED (owner, 17 Dec 2026): superseded by the 9 Dec job-list split; the rest sits in CK2-12 |  |
| INC-08 | Sprint 6 names for siblings and guardians | done | c8226b967 |
| INC-09 | Sprint 7 required income-specific Fail reason | planned (kept; fold TD-704 in) |  |
| INC-10 | Sprint 8 said versus shown | planned, runs AFTER CK2-13 (TD-1195, one reconciliation rule) |  |
| INC-11 | Sprint 9 clean up the STR path | planned, trimmed: no D7/D8 parts, no STR-household slip-skip bullet (see the 17 Dec update) |  |
| INC-12 | Sprint 10 the AI uses the income clues it ignores | planned, WITHOUT the "route x STR claim" tap signal |  |
| INC-13 | Sprint 11 who brings money in, capture | DROPPED (owner, 17 Dec 2026): the family list built most of it |  |
| INC-14 | Sprint 12 the proof follows the type | DROPPED (owner, 17 Dec 2026): as written it breaks the 13 Dec Check 1 rule |  |
| INC-15 | Sprint 13 did it work? LL7 round, findings register | MERGED into LRN-08 (round 4; the gate counts cases by one engine version, not by date) |  |

INC-01 to INC-04 and INC-08 are done. Dropped and merged rows keep their text below, marked (IDs are permanent).

Old name -> new ID: Sprint 1 -> INC-01; Sprint 1b -> INC-02; Sprint 2 -> INC-03; Sprint 2b -> INC-04; Sprint 3 -> INC-05; Sprint 4 -> INC-06; Sprint 5 -> INC-07; Sprint 6 -> INC-08; Sprint 7 -> INC-09; Sprint 8 -> INC-10; Sprint 9 -> INC-11; Sprint 10 -> INC-12; Sprint 11 -> INC-13; Sprint 12 -> INC-14; Sprint 13 -> INC-15.

## Update, 17 Dec 2026 (owner rulings INC-1, INC-2, INC-3; said by the owner in the station session)

- **Done:** INC-01 to INC-04 (commits above) and INC-08. INC-08 (sibling names) is on main in `c8226b967`
  (6 Dec, "family list - sibling split ... named members"). Leftovers: re-measure the sibling name
  mismatch on new cases (read-only, in the LRN-08 round), old rows with no name (the D5-A skip rule is
  unchecked), and the stale help text at `models/applications.py:694-697`.
- **INC-1.** INC-06 folds into CK2-12 with 2 named lines: (1) read the monthly amount and the earner
  name from the pension paper; (2) a pension passes the income gate like a payslip (a retired parent's
  pension statement is formal income for that earner; see the 16 Dec pc1 ruling in `decisions.md`).
  Acceptance needs a test that the pension slot still carries Check 1 route 2 and that the amount is
  summed. INC-10 runs after CK2-13. Neither is its own early sprint. The matching notes sit in the CK2
  plan rows CK2-12 and CK2-13 as cross-references only.
- **INC-2.** Where INC clashes with a newer ruling, the newer rule wins (GOP-03, approved 16 Dec; UNT-06).
  So: (a) INC-11 loses its D7 and D8 parts (D7-A "undated approved STR = Certain" and D8-A "payment
  record page accepted" were approved on 28 Nov but clash with the 22 Jul STR rulings, the STR
  precedence rule and GOP-03; the July rules hold, "do not re-propose" the wider STR parser; STR states
  settle in GOP-03 and UNT-06); (b) the bullet "skip the slip / income-proof ask for a formal earner in a
  genuine STR household" is REMOVED from INC-11 (it breaks the 1 Dec ruling that STR families still get
  the income card, and the "all earners count" rule); (c) INC-12 goes ahead without its tap signal (the
  "route x STR claim" signal reads the Apply STR tap; under the 7 Dec rule a tap has no part in the
  route).
- **INC-3.** INC-13 and INC-14 are dropped. Re-propose only if LRN-08 data shows a gap.
- **INC-05** (one card per working member: payslip, then EPF, then amount, then paper) is in no new plan.
  It is folded into CK2-11/CK2-13 as named scope, after CK2-08, and must say how the ladder sits with
  CK2-27 and GUN-01 card words.
- **INC-09** stays (D6-A answered): fold TD-704 in. **INC-15** merges into LRN-08: the round-4 gate is
  "40+ decided cases whose stored context carries ONE verdict-engine version", counted by version, not
  by date. Old rows coded by the retired LL2 reasons are all stored as `other` (F3, 22 Nov); add that
  to INC-15's "Income Fail reason mix".
- **D4-D10 were all answered `A` on 28 Nov** ("approve income"); the log entry is in `decisions.md`
  (17 Dec). Sizes have moved (`IncomeWizard.tsx` 433 lines, `verdict_income_str.py` already split out):
  re-size any step before it starts.

Date: 28 Nov 2026. **APPROVED by the owner 28 Nov ("approve income"), with the owner amendments below.** Decisions:
D1 replaced by the amendments (bills stay asked); D2 = A; D3 replaced by the three tiers; D4-D10 = A.
Start: when the OCR session finishes its work and frees its lane (owner, 28 Nov). Builder session: to be chosen.
The builder commits this folder to docs/plans/income/ in Sprint 1.
Written to `Settings/_workflows/implementation-planning.md`.
Evidence (the PRD): `income_investigation.md`, `income_followup.md`, `income_replay.md`, `income_ask_audit.md` (same folder).
Code sized at `origin/main` `f5fc303fc` (28 Nov). Line counts below come from that commit.

---

## Owner amendments, 28 Nov 2026 (these override anything below)

Owner, verbatim: "I want all documents, including bills to be asked, but there must be a way for the student to say
no and explain their situation." and "In check 1 required documents block. In check 2, all documents uploaded are in
theory additional documents that strengthen the student's case. If the student choses not to give or doesn't have,
it is on the student as determined by an objective viewer."

What this means for the plan:
1. **Check 1 (before Submit): unchanged.** Required documents still block Submit.
2. **Check 2 (after Submit): every document ask can be declined.** The student taps "I don't have this", picks a
   reason (or "Other" with a note), and the ask closes. This covers every Check 2 document ask: AI (check2), system
   and officer asks, not only today's 4 optional ones (EPF, electricity bill, water bill, school-leaving cert in
   `optional_asks.py`). Post-award operational tasks (bank details, Vircle) are NOT Check 2 asks and stay as they are.
3. **The decline never changes a verdict by itself.** The gap the document would have filled stays visible. The
   reviewer sees the reason and the note, and judges it as an objective viewer. A declined ask is never re-asked.
4. **Bills stay asked.** D1 is replaced by this rule: no bill ask is removed; the wording is softened ("Optional:
   only if you have one"), and the student can decline. **D2 = A:** the ~212 open bill asks stay open; families can
   now answer them with a decline. No data job.
5. New **Sprint 1b** (below Sprint 1) builds point 2 and 3. It touches eligibility-adjacent flow (system asks raised
   from verdict gaps), so it gets an adversarial review and an owner phone check.
6. **Three document tiers (owner, 28 Nov): "we give greater weightage to documents. Certain documents are a
   must/required and they are asked in check 1. Certain documents are important but not required. Others are useful,
   but not important. So, the tone of the ask could be moderated accordingly."**
   - **Required:** asked in Check 1; blocks Submit (unchanged).
   - **Important:** asked in Check 2; a firm tone ("This helps your case a lot"); shown first; can be declined.
   - **Useful:** asked in Check 2; a light tone ("Optional: only if you have one"); shown after, muted and folded;
     can be declined.
   This replaces D3: Sprint 2 groups the Outstanding list by tier (Important first, Useful folded). D3 is closed.
   Before the Sprint 2 build, the builder drafts one table (every Check 2 document ask -> tier, with the en wording
   of each tone) and the owner approves it. Bills and EPF start as Useful in the draft.

## The plan in plain English (read this first)

**The problem.** The income step asks families too much and the wrong things. Each family gets about 6 income
questions after they apply. A third of them are about water and electricity bills. Bills tell us nothing about
whether a family is poor. Most of those bill questions go to families who never sent a bill. Meanwhile some
families cannot finish at all. A family living on a pension has no place to put the pension paper. A brother's
payslip is checked against the wrong names. And the AI almost never spots the families our reviewers turn down
on income. It gets only 1 in 5 of them.

**What we will do, in 13 small steps:**

1. **Stop the noise first (steps 1 to 3).** No more bill questions to families who never sent a bill. Fix the
   wording that confuses people. Show each family which questions matter and which are only "nice to have".
   Join the questions that ask the same thing twice. None of this changes who gets money.
2. **Clear the blockers (steps 4 to 6).** Give pensions and benefits their own upload place. Let a family say
   "my father gets a pension" without pretending he works. Add names for brothers, sisters and guardians, so
   their papers stop showing "this is not your document".
3. **Help the reviewers (steps 7 and 8).** A reviewer who fails income must pick a reason. Show the reviewer
   what the family said they earn next to what the papers show.
4. **Teach the AI (steps 9 and 10).** Stop one doubt about STR that costs points for nothing. Let the AI use the
   clues it ignores today, such as a high income the family declared themselves. The AI will say "look harder",
   never "reject".
5. **The new income question (steps 11 and 12).** For each person at home, ask one thing: works for an employer,
   works for themselves, gets a pension or benefit, or has no income. Then ask only for the proof that fits.
   We design the screen first and you approve it before we build.
6. **Check it worked (step 13).** Run a new AI-versus-reviewer round. Re-check request #84 after 10 December.
   Keep what we learn to train the AI later.

**What we need from you.** Ten choices, listed in section 4. Each has two options and our advice. Three are
needed soon: two before step 1 (bills, and the bill questions already open) and one before step 2 (how the
"optional" questions look).

**What stays the same.** The money lines (RM5,860 per household, and each intake's per-person line) do not move.
The "either line passes" rule stays, as you ruled. Every step that touches who gets money gets an extra
expert check before it goes live, and your phone check after.

**How long.** 13 small steps. Each one is a single change we can check on its own. The first three are quick
and safe. The money-touching ones (4, 5, 6, 9, 10, 12) are slower on purpose.

---

## 1. Problem statement

Reviewers judge the **level** of a household's income; the income step and the AI judge the **paper**. The result
is an ask set that is heavy where the signal is weak and silent where it is strong. Families get **6.2 income
asks each** (2,602 items over 421 apps; other facts get 1.2-1.4). **33.5%** (872) are utility asks, which carry no
signal (fail 8-10% vs base 14%), and **89%** of bill rechecks (555 of 624) go to families who never uploaded a
bill. Document asks are answered with the document only **27-37%** of the time. Real households have no honest
path: there is no pension or benefit slot (pension proof lands in the salary-slip slot), 17 retired parents were
ticked "working", siblings and guardians have no name so **84%** of their payslips read "name mismatch", and
**50%** of started-but-unsubmitted forms (61 of 122) stall at "route chosen, no income document". The AI's
income score is **22%** (Identity 82%); it flags only **7 of 33** reviewer Fails (21%) and grades **19 of 33**
Certain/Probable, because it ignores the strongest signals already held (declared income, route x STR claim, a
formal earner, declared-vs-documented gap: 25% fail when they disagree vs 6% when they agree) while
`str_not_current` lowers the band on families the reviewer passes 93% of the time. **25 of 33** income Fails
carry no reason, so nobody can learn why.

## 2. Aims and measurable targets

Baselines are MEASURED in the evidence files unless marked. "After" is measured on applications whose step 4 is
completed after the relevant sprint is live (Sprint 13 measures all of them).

| # | Aim (owner-approved 28 Nov) | Measure | Baseline | Target |
|---|---|---|---|---|
| 1 | Every real family can finish the income step honestly | Started-not-submitted forms stalled at "route chosen, no income doc" | 61 of 122 (50%) | under 25% |
| | | Retired / unable members ticked "working" (new step-4 completions) | 17 households (18% of salary ticks disagree) | 0 retired/unable ticked working where a pension card exists |
| | | Informal / pension members' papers in the salary-slip slot | 135 informal + 34 retired/unable slips (66% / 44% suspect) | halve the share of new uploads |
| | | Sibling / guardian slips reading `name_mismatch` | 36 of 43 (84%) | at or below the parent rate (under 20%) |
| 2 | Fewer, sharper asks | Income asks per family (Check 2) | 6.2 (median 6, max 15) | 3.5 or fewer |
| | | Utility share of income asks | 872 items, 33.5% | under 10% |
| | | Bill rechecks to families who never uploaded a bill | 555 of 624 (89%) | 0 |
| | | Doc-ask answered with the document | 27% (EPF), 37% (slip) | 50% or more |
| | | STR slot re-upload rate / `str_not_current` asks still open | 54% re-uploaded; 55 of 112 open | under 30%; no new `str_not_current` student asks |
| | | Apps with officer free-form income queries | 87 of 421 (21%) | 12% or fewer |
| 3 | The AI catches income Fails | LL7 income score (official AI score) | 22% (25% since 19 Nov) | 40% or more |
| | | Reviewer Fails the AI flags (Unsure / Can't verify / Rule not met) | 14 of 33 (7 Rule not met / Can't verify + 7 Unsure) | 60% or more |
| | | Generous-wrong (Certain / Probable + reviewer Fail) | 19 of 33 (58%) | 30% or fewer |
| | | Harm: reviewer-Pass families pushed down to Unsure by new signals | n/a | 15% of passes or fewer (replay gate before push) |
| | | `str_not_current` on reviewer-Pass cases | 42 of 45 | 0 |
| 4 | Reviewer decisions are explainable | Income Fails with no specific reason (blank or default "Other") | 30 of 33 (25 blank + 5 other) | 0 blank; "Other" 20% or less |
| 5 | Measure | New LL7 round after Sprints 9-12 are live | last round 3, 27 Nov | round run on 40+ post-change decided cases |
| | | Request #84 re-check | n = 13 post-#84 apps | after 10 Dec, 40-60 apps |
| | | Findings register for AI training | none | one register file, appended each round |

## 3. Rules that apply to every sprint

- **Eligibility / money / identity sprints** (marked **[ELIG]**): Opus builder; an Opus adversarial review BEFORE the
  push; at most 3 review rounds, then stop and ask the owner; owner phone check after live.
- **UI sprints** (marked **[STITCH]**): a Stitch prototype (or an approved artifact mock) and the owner's visual yes
  BEFORE any template code. The Stitch step is step 1 of the sprint. HalaTuju Stitch project `10844973747787673276`.
- **Reviewer-facing change** (marked **[GUIDE]**): update `docs/reviewer-guide-content.md`,
  `halatuju-web/src/app/admin/guide/page.tsx` and `halatuju-web/src/content/manual/faq-reviewer.tsx` in the same sprint.
- **Student text**: real drafts in `halatuju-web/src/messages/en.json`, `ms.json`, `ta.json` (Tamil per
  `tamil-style-guide.md`); British English.
- **Versions**: released versions append-only. Bump `VERDICT_ENGINE_VERSION` (`verdict_engine.py:127`) when a rule
  changes; `MODEL_VERSION` (+ `model_versions/*.json`) when a reader or genuineness rule changes; prompt versions when
  a prompt changes. Never bump `profile_engine.PROMPT_VERSION` (paid re-drafts) without asking.
- **Migrations** (marked **[MIGRATION]**): owner's yes first; additive only.
- **600-line rule**: four files sit at the edge on `origin/main`: `check2_queries.py` **599**, `verdict_engine.py`
  **600**, `IncomeWizard.tsx` **597**, `views_admin/verdict.py` **589**; `apply/page.tsx` is **746** and
  `models/applications.py` **915** (already over). The first sprint that touches each splits it first, as its own
  commit, with no behaviour change.
- No bundle-budget raises; no new eslint-disable; ~40 files per sprint; release train 11:00 / 16:00 / 21:00 MYT with
  Phone-check / Migration / Services trailers; this roadmap waits for a free HalaTuju builder lane (2 on the station).
- Every build brief ends: "Stop at 120k. Commit your work. Send back a split plan."; a fresh reviewer reads every diff.

---

## 4. Owner decisions (each placed before the sprint that needs it)

| ID | Needed before | Question | Option A | Option B | Recommendation |
|---|---|---|---|---|---|
| **D1** | Sprint 1 | Bills | Stop bill rechecks only for families who never uploaded a bill; keep bills as optional proof; soften the wording | Drop bills from the income step entirely (no slot, no asks) | **A now.** Bills carry no signal, but dropping the slot removes evidence some reviewers still look at, and B is an eligibility change. Revisit B at Sprint 13 with data |
| **D2** | Sprint 1 | The ~212 bill rechecks already open | Leave them; they close as families answer or the reviewer waives | Close open rechecks for never-uploaded bills as "no longer needed" (one data job, owner yes, dry-run count first) | **B.** It clears the families' lists at once; the job only waives optional asks and never touches a verdict |
| **D3** | Sprint 2 | How optional asks look on the student's Outstanding list | Two groups: "Needed for a decision" first; "Optional: helps us" below in a muted colour and folded away | One list, but optional items get a grey icon and an "Optional" tag and always sit last | **A.** A family with 6-15 items cannot tell which matter; a folded group makes the 1-2 real ones obvious |
| **D4** | Sprint 4 | Pension / benefit money | Evidence only: the paper proves the member's situation; the amount is shown to the reviewer but not added to the income figure (keeps the 14 Jul ruling "ask-and-evidence, NOT re-band") | Add the pension amount into the household income figure the engine tests against the lines | **A.** B changes who passes; reconsider after Sprint 13 if reviewers ask for it |
| **D5** | Sprint 6 | Sibling / guardian name | Add a name field for brothers, sisters and guardians in the roster and match their papers against it; old rows without a name skip the name test and rely on that member's own IC | Do not add a name; skip the name test for any slip tagged to a sibling or guardian | **A.** It fixes the cause, and the per-person step (Sprint 11) needs names anyway |
| **D6** | Sprint 7 | Income Fail reasons | Income gets its own reason list: over the line / an earner not declared / story does not add up / proof missing or false / interview differs; no chip pre-selected; a Fail cannot save without one | Keep today's five general reasons, but stop pre-selecting "Other" and add a required short note | **A**, with an optional note box. Income-specific codes are what the AI can learn from |
| **D7** | Sprint 9 | An STR that is approved but shows no date (`str_not_current`) | Count it as current: Certain, no doubt code, no student re-ask | Keep it at Probable for the reviewer, but stop the student re-ask | **A.** Reviewers pass 93% of these; the new declared-income signal (Sprint 10) is the safety net for a stale STR |
| **D8** | Sprint 9 | What counts as STR proof | Accept any one of: the app screenshot (status or dashboard), the approval letter, or the payment record page | Keep today's forms, but make the help text and example clearer | **A.** STR slots are re-uploaded 54%; officers re-ask STR by hand in 38 apps |
| **D9** | Sprint 10 | What the new AI signals may do | Lower the band to **Unsure** ("look harder") at most; never to Rule not met; thresholds tied to each intake's own per-person line, not a flat RM3,500 | Show them to the reviewer only (Sprint 8); the band does not move | **A**, behind a read-only replay on the 240 decided cases: ship only if Fails flagged rise and harm stays at or under 15% of passes |
| **D10** | Sprint 11 | Where the per-person income answers live | One new additive JSON field on the application (per member: type, rough monthly amount, name) | Add type + amount columns next to each existing roster field | **A.** One additive migration; the roster JSON already works this way; easier to replay for LL7 |

Not up for decision (owner rulings 28 Nov): the income join mode stays `any`; the RM lines do not change; the
pension-only family fix is part of aim 1; findings may later feed AI training.

---

## 5. Sprints

### Phase A: quick wins, no eligibility change

#### Sprint 1. Quiet the bill and EPF noise, fix misleading words
*Decisions needed first: D1, D2.*
- **Goal:** families stop getting bill and EPF asks they cannot or need not answer, and the remaining asks say
  what they really mean.
- **Scope:**
  - Step 0 (own commit, no behaviour change): split `halatuju_api/apps/scholarship/check2_queries.py` (599 lines),
    e.g. move `CLARIFY_SPECS` / `DOC_SPECS` / `GOVERNED_BY` to a new `check2_specs.py`.
  - Step 1 (read first): confirm no gate, status or score counts an open bill recheck or EPF ask
    (`check2_confirms.py:77-84`, `anomaly_engine.py`, `verdict_engine.py`, `check2_deferred.py:40`
    `HELD_WHILE_DEFERRED`). If one does, stop and report.
  - ~~`income_engine/bill_followups.py`: no recheck when no bill was ever uploaded~~ **REMOVED by the owner
    amendment (28 Nov): bills stay asked; only the wording changes.**
  - `income_engine/epf_evidence.py` + `check2_queries.py:391-394`: no EPF ask to an unemployed member.
  - `services/query_item_titles.py` + `messages/{en,ms,ta}.json`: bill text "Optional: only if you have one"
    (no "We couldn't use your water bill" unless a bill was really sent); EPF purpose "to confirm your parent's
    income" (not "savings record"); drop "alongside his payslip".
  - ~~D2 data job~~ **REMOVED: D2 = A (open bill asks stay open).**
  - Tests: unit tests for each trigger change; message drift tests.
- **Acceptance:** an application with no bill ever uploaded gets no bill recheck; an unemployed parent gets no EPF ask;
  a replay of `_gap_sets` over a fixture set shows the ask count drop; all three languages carry the new text;
  `check2_queries.py` and the new file both under 600 lines; full suite green.
- **Complexity:** low-medium. ~15-20 files.
- **Flags:** Eligibility **no** (changes who is asked, not who passes; step 1 proves it). Stitch no. Migration no.
  Guide/FAQ **yes** (fewer bill asks on the reviewer's Outstanding panel; FAQ "why no bill question?"). Data job: owner yes (D2).

#### Sprint 1b. "I don't have this" on every Check 2 document ask **[ELIG-ADJACENT] [GUIDE]** (owner amendment)
- **Goal:** after Submit, a student can decline any document ask with a reason and a note; the ask closes; the
  reviewer judges.
- **Scope:**
  - `optional_asks.py`: from "4 optional doc types" to "every Check 2 document ask" (source check2, system or
    officer; kind doc). Keep the per-document reason lists; add one general list for every other document type
    (do not have it / cannot get it now / choose not to give it / other + note). Exclude post-award tasks (bank,
    Vircle) by an explicit list.
  - `views/resolution.py` L111-120: the decline path accepts these asks; the upload_doc_instead refusal stays for
    asks that are not Check 2 asks.
  - The verdict sync (`resolution.sync_resolution_items`) and the Check 2 sync must never re-open a declined item
    (`is_declined`).
  - Read first, and report before changing: does any gate, stage move, score or nudge count an open or declined
    document ask? A decline must close the ask and change nothing else.
  - Reviewer: the Outstanding panel and the fact card show "Student declined: <reason>, <note>".
  - Student: the "I don't have this" button on every document ask in the Action Centre (existing component).
    Messages en/ms/ta (real drafts).
  - Guide (Outstanding step) and FAQ ("What if the student says they don't have it?").
  - Tests: decline on a system, officer and check2 ask; post-award tasks refuse; sync never re-opens; verdict and
    stage unchanged by a decline; reviewer sees the reason.
- **Acceptance:** every Check 2 document ask can be declined; no verdict or stage changes from a decline (replay over
  submitted cases: 0 verdict change); Check 1 Submit still blocks on required documents.
- **Complexity:** medium. ~15-20 files. Stitch: no (the button exists today; same component).
- **Flags:** adversarial review (eligibility-adjacent), owner phone check: on a test case, decline a payslip ask
  with a note; the ask closes and the reviewer sees the note.

#### Sprint 2. "Needed" versus "Optional" on the Outstanding list **[STITCH] [GUIDE]**
*Owner amendment point 6 replaces D3: group by tier (Important / Useful), tone per tier. Step 0 of this sprint:
the tier table (every Check 2 document ask -> tier, en wording per tone), owner approval before the build. The
`weight` field below takes the values `important` / `useful` (not `needed` / `optional`).*
- **Goal:** each family sees at a glance the one or two asks that matter; optional, low-signal asks are played down
  (muted icon and tone, own group), as the owner asked.
- **Scope:**
  - Step 1: Stitch screen of the student Action Centre with the two groups (phone width), plus the reviewer
    Outstanding panel tag; owner visual yes.
  - API: expose a per-item `weight` (`needed` / `optional`) on each resolution item, computed from the spec
    (`DOC_SPECS[...]['optional']` already exists for bills / EPF; extend the spec with a weight for clarify asks).
    No migration (computed). Files: `check2_specs.py` (from Sprint 1), the resolution item serializer.
  - Web: `halatuju-web/src/lib/actionCentre.ts` (532 lines) `sortByWeight` and `_KIND_WEIGHT`: today **every**
    doc sorts first (`doc: 0`), so optional bill/EPF docs sit above needed clarify asks; sort by `weight` first,
    kind second. `components/ActionCentre.tsx` (330): the two groups, muted style for optional, folded group.
    `app/admin/scholarship/[id]/view/OutstandingPanel.tsx` (304): an "Optional" tag.
  - Progress bar (`computeProgress`): decide whether optional items count (proposal: they do not count against the
    family).
  - Messages en/ms/ta for group headings and the tag. Guide step 6 ("Outstanding") text and screenshot; FAQ entry.
  - Tests: jest for sort order and grouping; existing `ActionCentre.*.test.tsx` updated; bundle-budget check.
- **Acceptance:** a fixture with 2 needed + 5 optional items shows the 2 first and the 5 folded and muted; progress
  bar not lowered by unanswered optional items; reviewer panel shows the tag; mobile check passes; no bundle raise.
- **Complexity:** medium. ~20-25 files.
- **Flags:** Eligibility no. **Stitch yes (first).** Migration no. **Guide/FAQ yes.** Owner phone check: recommended
  (student-facing layout), not mandatory.

#### INC-05 [Sprint 3]. Join the double asks
- **Goal:** one question where we ask two today.
- **Scope:** merge `informal_income_detail` + `informal_work_detail` into one ask (`income_engine/informal.py`);
  merge `sibling_tertiary_funding` + `sibling_school_detail` into one sibling ask; old codes stay readable (released
  codes are append-only: new code, old ones retired from raising, still rendered); titles in
  `services/query_item_titles.py`; `lib/actionCentre.ts` code lists; LL7 vocab mapping
  (`eval/replay/vocab_engine.py`, `eval/replay/lens_gap.py`) so old and new codes score the same; messages en/ms/ta.
- **Acceptance:** an informal household gets one informal ask; a family with siblings gets one sibling ask; old
  open items still show and resolve; lens tests green; ask count on fixtures drops by the expected amount.
- **Complexity:** low-medium. ~15 files.
- **Flags:** Eligibility no. Stitch no (text in existing cards). Migration no. Guide/FAQ yes (FAQ lists the asks).

#### Sprint 3 also carries: Check 2 "one card per working person" (Option 1) **[ELIG-ADJACENT] [GUIDE]** (owner, 1 Dec 2026)
- **Approved design:** board 3 of the "Family list mockups" artifact (https://claude.ai/artifact/3kktZKYZ6t2Ead85BSnD6w,
  v24, tappable). Design note: `check2_working_member_design.md` (Option 1), lead scratchpad; copy it here before the build.
- **Cards:** the MyKad card stands alone (new `<m>_ic_missing`, parent_ic slot tagged to the member, Important).
  The income card is one ladder, one step shown at a time: payslip -> (button "He has no payslip") EPF ->
  (button "He has no EPF either") "Roughly how much does he earn a month? RM" + Save -> one supporting paper (employer
  letter stating the wage / recent bank statements / penghulu or ketua kampung letter). Back on each step; "Change" on
  the amount. When a payslip is on file, the EPF card stands alone as Useful. Step moves are NOT declines.
- **Layout (owner):** [Upload] [I don't have this] buttons side by side; "See a sample" is a text link below, like other
  uploads. Reason list on the MyKad card, the lone EPF card and the last income step only: I don't have it / I can't get
  it now / I'd rather not share it / Other (tell us). "Other" opens a text box; Send needs text.
- **Rulings (owner, 1 Dec):** (1) A: an informal earner needs the declared amount first, then one paper (today's rule).
  (2) A: chase the MyKad of a working member the gate skipped (62 live today), Important, declinable.
  (3) A: STR families still get the income card (the 16 July rule).
- **Scope notes:** "working" = one definition from the roster (`earning_members` / `_roster_occupations`, family.py);
  coach `income_proof_needed` reads income_shown; wrong-slot guard; delivered per role key (two working sisters share one
  card until Sprints 6/11/12; flag with a clarify). ~8-10 files on top of Sprint 3, no migration.
- **Needs first:** Sprint 1b (decline everywhere) and Sprint 2 (tiers). Adversarial review before the push; owner phone
  check on a case with a slip but no MyKad and on a case with nothing on file.

### Phase B: clear the blockers

#### INC-06 [Sprint 4]. A pension / benefit proof slot (backend) **[ELIG] [MIGRATION] [GUIDE]**
> **17 Dec 2026 ruling: MERGED into CK2-12, plus two lines: read the amount and the earner name; a pension passes the income gate like a payslip. Not its own sprint.**

*Decision needed first: D4.*
- **Goal:** pension, PERKESO and welfare papers have their own honest home, read and judged as what they are.
- **Scope:**
  - `models/documents.py`: new doc type (proposal `pension_doc`, label "Pension or benefit statement") in `DOC_TYPES`;
    additive choices migration (state only).
  - Reader + genuineness: new `genuineness/pension_doc.py` with its own `MODEL_VERSION` and `model_versions/pension_doc.json`;
    reader label and field read (payer, monthly amount, name); `vision/judge.py` name check.
  - `income_engine/pension.py` + `check2_specs.py`: `*_pension_proof_missing` asks for the new slot (not `salary_slip`).
  - `services/blockers.py` (490): a pension doc satisfies `income_evidence_missing:<member>` for a retired / unable
    member. **This changes who can submit, so it is [ELIG].**
  - Per D4-A: amount shown to the reviewer, not added to `income_per_capita` (`amounts.py`).
  - Reviewer: doc chip + label (`doc_chips.py`), Guide/FAQ ("what is a pension statement and how is it judged").
  - Tests: reader fixtures (no paid calls; stored samples only), blocker tests, model-version tests.
- **Acceptance:** a retired-father household can submit with a pension statement in the pension slot; pension
  asks point at the new slot; the reader labels a pension paper as pension, not "suspect salary slip"; versions bumped;
  adversarial review passed (at most 3 rounds).
- **Complexity:** high. ~25-30 files.
- **Flags:** **Eligibility yes** (Opus build, Opus adversarial review before push, phone check). **Migration yes**
  (owner yes, additive). **Guide/FAQ yes.** Stitch no (no screen change yet; the wizard card is Sprint 5).

#### INC-07 [Sprint 5]. The "gets a pension or benefit" card in the income wizard **[ELIG] [STITCH] [GUIDE]**
> **17 Dec 2026 ruling: DROPPED. Superseded by the 9 Dec job-list split (`family.py` has retired_pension and unable_allowance as normal earners). The only leftover, "pension upload goes to the pension slot", is in CK2-12.**

- **Goal:** a family can say "my father is retired and gets a pension" and upload that paper, instead of ticking him
  "working" and pushing the paper into the payslip slot.
- **Scope:**
  - Step 1: Stitch screens for the salary route member card with four choices (payslip / EPF / pension or benefit /
    paid in cash + letter), phone width; owner yes.
  - Step 0 (own commit): split `components/ScholarshipDocuments/IncomeWizard.tsx` (597 lines).
  - `lib/incomeWizard.ts` (249): retired / unable members get the pension card first; the member can be picked without
    being called "working" (the q2Multi wording: "who brings money into the home").
  - `family.py` `earner_tick_conflicts` (#84): a retired / unable member with a pension card is not a conflict.
  - Messages en/ms/ta; Guide/FAQ (reviewer sees "pension" as the member's evidence).
  - Tests: wizard unit tests, #84 conflict tests, mobile check.
- **Acceptance:** a retired parent can be chosen, shown with the pension card, and the step completes; the #84 warning
  no longer fires for that case; a pension upload goes to the pension slot; phone check passed.
- **Complexity:** medium-high. ~20-25 files.
- **Flags:** **Eligibility yes** (proof path for submission). **Stitch yes (first).** Migration no. **Guide/FAQ yes.**
- **Depends on:** Sprint 4 live.

#### INC-08 [Sprint 6]. Names for siblings and guardians **[ELIG: identity] [STITCH] [GUIDE]**
> **17 Dec 2026 ruling: DONE in c8226b967. Leftovers go to the LRN-08 measure.**

*Decision needed first: D5.*
- **Goal:** a brother's or sister's payslip is checked against that person's own name, so honest papers stop reading
  "this is not your document".
- **Scope:**
  - Step 1: an approved artifact or Stitch mock of the roster row with a name field.
  - `components/FamilyRosterFields.tsx` (214): name input for brother / sister / guardian rows.
  - `serializers/application.py`: accept and validate `name` inside `other_family_members` entries (JSON key; no
    database change; the model help text in `models/applications.py:720-723` updates; if that makes a state-only
    migration, it is additive). `models/applications.py` is 915 lines: only the help text moves, or split first.
  - `vision/names.py:231-251` `reference_names`: include each member's name; per D5, a slip tagged to a sibling with no
    name on file skips the name test and relies on the member's IC (`income_engine/identity_checks.py`).
  - `vision/judge.py`: version bump per the doc-recognition rule; recompute the stored `student_verdict` for live
    sibling slips from stored fields (no re-extraction, no paid calls; Cloud Run job, owner yes).
  - Messages en/ms/ta; Guide/FAQ (what the red name chip means for a sibling).
- **Acceptance:** a sibling slip whose name matches the roster name reads `ok`; the 36 live mismatches are recomputed
  and the rate falls to the parent level (under 20%); no parent check changes; adversarial review passed.
- **Complexity:** medium. ~20 files.
- **Flags:** **Identity yes** (Opus build + adversarial review + phone check). **Stitch / artifact yes (first).**
  Migration: possibly state-only (owner yes). **Guide/FAQ yes.** Data job: owner yes.

### Phase C: the reviewer side

#### INC-09 [Sprint 7]. A required, income-specific Fail reason **[GUIDE]**
*Decision needed first: D6.*
- **Goal:** every income Fail says why, in a code the AI can learn from.
- **Scope:**
  - `fail_reasons.py` (74): per-fact code lists (income gets the D6 list; other facts unchanged); income has no
    default, so `keep()` refuses an income Fail without a reason (400); the F3 pre-select of "Other" stays only for
    the other facts. Remove the one-release `OLD_CODES_READ_AS_OTHER` if TD-704 is due.
  - `halatuju-web/src/lib/failReasons.ts` (33) + drift test; `view/FactsInDoubt.tsx` (123) chips and an optional note;
    `view/PreInterviewReject.tsx` (the reject-before-interview door); `views_admin/verdict.py` (589: split first if it
    grows past 600); `services/pre_interview.py`.
  - Readers of the codes: `ai_score.py`, `eval/replay/lens_human.py`, `lens_score.py`, `components/admin/overview/AiPredictionTables.tsx`.
  - Admin strings en/ms/ta; Guide step 8 ("Decision") and FAQ.
- **Acceptance:** an income Fail without a reason cannot be saved (web blocks, server refuses); the new codes appear in
  the AI prediction tables and the LL7 lens; old rows still read; other facts behave as today.
- **Complexity:** low-medium. ~15-20 files.
- **Flags:** Eligibility no (no verdict change). Stitch: no for chips; an artifact mock if a note box is added.
  Migration no (JSON inside `officer_verdict`). **Guide/FAQ yes.**

#### INC-10 [Sprint 8]. "Said versus shown": declared and documented income side by side **[STITCH] [GUIDE]**
> **17 Dec 2026 ruling: runs AFTER CK2-13 (TD-1195, one reconciliation rule).**

- **Goal:** the reviewer sees, in one box, what the family declared, what the papers show, the gap, the per-person
  figure against this intake's line, the earner types and the route x STR claim.
- **Scope:**
  - Step 1: Stitch screen of the box inside the reviewer's income section; owner yes.
  - API: new `income_engine/signals.py` (pure): declared household income (`intake_snapshot.profile`), documented
    total (slip, then EPF-derived, then declared informal, as `earner_monthly_income`), gap %, per person vs cohort
    line, household class (formal / informal / pension / none), route x STR claim. Exposed on the admin detail
    serializer (`serializers_admin/application_detail.py`) or `verdict_context.py`. **Display only: the band does not read it.**
  - Web: a new `view/IncomeSaidShown.tsx` in the reviewer's income section (`ApplicantCards.tsx` / `DecisionCard.tsx`).
  - Guide/FAQ: what the box means and that it is a prompt, not a rule.
  - Tests: pytest for `signals.py` on fixtures (agree / higher on paper / lower on paper / no paper); jest for the box.
- **Acceptance:** the box shows correct figures on fixtures for each household class; nothing in the verdict changes
  (verdict tests unchanged, no version bump); reviewer phone check of the box.
- **Complexity:** medium. ~15-20 files.
- **Flags:** Eligibility no (display only). **Stitch yes (first).** Migration no. **Guide/FAQ yes.**
- **Feeds:** Sprint 10 reuses `signals.py`.

### Phase D: teach the AI

#### INC-11 [Sprint 9]. Clean up the STR path **[ELIG] [GUIDE]**
> **17 Dec 2026 ruling: TRIMMED. The D7 and D8 parts and the STR-household slip-skip bullet are removed; newer rules win (GOP-03, UNT-06).**

*Decisions needed first: D7, D8.*
- **Goal:** STR families prove STR once, in any honest form, and the AI stops doubting approved STRs for nothing.
- **Scope:**
  - Step 0 (own commit): split `verdict_engine.py` (600 lines), e.g. move `_str_precedence_verdict` and helpers to
    `verdict_income_str.py`.
  - D7: the `unconfirmed` branch (`verdict_engine.py:343`) no longer emits `str_not_current` (per A: Certain); the
    student ask stops (`resolution.py:84`, `:413`, `gaps.py:120-140`); `help_engine.py`, `help_verdict.py`,
    `income_engine/advice.py` texts follow.
  - D8: `income_engine/str_route.py` (`STR_COACH_STATES`, `student_str_check`) and the STR reader accept the approval
    letter and the payment record page as proof on their own; reader prompt / `MODEL_VERSION` bumped if the read
    changes; STR help text and example in messages en/ms/ta.
  - `docs/scholarship/str-proof-spec.md`, `docs/decisions.md`; `VERDICT_ENGINE_VERSION` bump; LL7 vocab.
  - Replay (read-only, no paid calls) on the 240 decided cases: how many move band; none of the 33 Fails may move up
    to Certain without being listed for the owner.
- **Acceptance:** an approved, undated, genuine STR with a matching parent grades as D7 says; no new `str_not_current`
  asks; a letter or a payment record alone passes the STR check in fixtures; replay table attached to the review;
  adversarial review passed; phone check.
- **Complexity:** high. ~25-30 files.
- **Flags:** **Eligibility yes** (what counts as proof; the STR shortcut). Stitch no (text only; if the STR example
  image changes, an approved artifact first). Migration no. **Guide/FAQ yes** (reviewers re-ask STR by hand today).

#### INC-12 [Sprint 10]. The AI uses the income clues it ignores **[ELIG]**
> **17 Dec 2026 ruling: KEEP, but WITHOUT the "route x STR claim" tap signal (`income_salary_no_str_claim` reads the Apply STR tap). Order after CK2-22 and UNT-04.**

*Decision needed first: D9.*
- **Goal:** the AI says "look harder" on the cases reviewers fail, using signals already held.
- **Scope:**
  - `verdict_income_salary.py` (397) and the STR branch from Sprint 9: read `income_engine/signals.py` (Sprint 8);
    new doubt codes (proposal `income_declared_high`, `income_said_shown_gap`, `income_salary_no_str_claim`) cap the
    band at **Unsure**, never lower; declared-high is measured against each intake's per-person line, not a flat RM3,500
    (the RM3,500 signal is a cohort 3/5 effect: 50-60% fail there, 12% in cohort 1).
  - The join mode stays `any`; no RM line changes (owner ruling).
  - Doubt-code vocab: `eval/replay/vocab_engine.py`, `lens_gap.py`; reviewer chip text; Guide/FAQ entries for the new codes.
  - `VERDICT_ENGINE_VERSION` bump; `docs/decisions.md`.
  - **Replay gate before the push:** run the lens on the 240 decided cases with the new rule (read-only); report
    Fails flagged, generous-wrong, harm (reviewer passes pushed to Unsure) and the new income score. Ship only if the
    D9 bar is met; otherwise stop and bring the table to the owner.
- **Acceptance:** replay shows Fails flagged up from 14 of 33 towards 60%, generous-wrong down from 19, harm at or under
  15% of passes, income score up; adversarial review passed; phone check.
- **Complexity:** high. ~15-20 files (small diff, heavy review).
- **Flags:** **Eligibility yes** (AI band). Stitch no. Migration no. **Guide/FAQ yes** (new doubt codes).
- **Depends on:** Sprints 8 and 9.

### Phase E: the new per-person income step

#### INC-13 [Sprint 11]. "Who brings money in, and how?": capture **[STITCH] [MIGRATION] [GUIDE]**
> **17 Dec 2026 ruling: DROPPED. The family list built most of it.**

*Decision needed first: D10.*
- **Goal:** for each person at home the family answers one question (works for an employer / works for themselves
  or daily wage / gets a pension or benefit / no income) and a rough monthly amount; we store it and show it to the
  reviewer. Nothing reads it for the verdict yet.
- **Scope:**
  - Step 1: Stitch screens for the roster with the per-person question (phone width, three languages' longest strings);
    owner yes. Include the live "people listed vs household size" count (prevents the 238 size / roster follow-ups).
  - Step 0 (own commits): split `app/scholarship/apply/page.tsx` (746 lines) and the touched part of
    `models/applications.py` (915 lines).
  - Model: one new additive JSON field per D10 (per member: role, name, type, rough amount); migration (owner yes).
  - `components/FamilyRosterFields.tsx`; serializer validation; `family.py` mapping from type to the existing groups;
    admin detail shows the answers next to the Sprint 8 box.
  - Messages en/ms/ta; Guide/FAQ.
  - Tests: serializer, roster component, mobile check.
- **Acceptance:** a new application stores one type + amount per member; old applications are unaffected; the
  reviewer sees the answers; size / roster mismatch is caught on the form.
- **Complexity:** medium-high. ~25-30 files.
- **Flags:** Eligibility no (stored and shown only). **Stitch yes (first).** **Migration yes.** **Guide/FAQ yes.**
  Owner phone check recommended (main apply form).

#### INC-14 [Sprint 12]. The proof follows the type **[ELIG] [STITCH] [GUIDE]**
> **17 Dec 2026 ruling: DROPPED. Per-type blockers clash with the 13 Dec "any one of three" Check 1 rule and the "documents decide the route, a tap never sets it" rule.**

- **Goal:** each person's answer decides the one proof we ask for; informal work becomes a first-class path; a household
  with no earner is asked who supports it; an "other relative" earner exists.
- **Scope:**
  - Step 1: Stitch screens for the wizard driven by the Sprint 11 answers; owner yes.
  - `lib/incomeWizard.ts` + the split `IncomeWizard` parts: employer = payslip OR EPF OR employer letter; self / daily =
    amount + support letter OR bank statement (nothing extra when a genuine STR is on file); pension = Sprint 4 slot;
    no income = one line why. The salary-route "tick who is working" step is replaced by the roster answers.
  - `services/blockers.py`: `income_incomplete` and `income_evidence_missing` follow the type.
  - New "who supports the household and roughly how much" clarify ask for no-earner households (replaces the EPF and
    unemployment asks there).
  - New member code `relative` (8 chars; fits `household_member` max_length 10; "grandparent" does not) in
    `models/documents.py` choices (state-only migration) and `incomeWizard.ts`.
  - `family.py`: #84 conflict check retired for applications that use the new step (old ones keep it).
  - Messages en/ms/ta; Guide/FAQ; `VERDICT_ENGINE_VERSION` bump if the engine reads the type.
- **Acceptance:** each of the five household types (formal, informal, pension, no earner, STR) can finish on fixtures
  with only the proof that fits; old in-progress applications keep working; adversarial review passed; phone check
  on each household type.
- **Complexity:** high. ~30-35 files (split into 12a wizard and 12b blockers + asks if the builder's split plan says so).
- **Flags:** **Eligibility yes.** **Stitch yes (first).** Migration yes (state-only choice). **Guide/FAQ yes.**
- **Depends on:** Sprints 4, 5, 6, 11.

### Phase F: measure

#### INC-15 [Sprint 13]. Did it work? LL7 round, #84 re-check, findings register
> **17 Dec 2026 ruling: MERGED into LRN-08. Gate by ONE verdict-engine version, not by date.**

- **Goal:** measure every target in section 2 and keep the findings for AI training.
- **Scope:**
  - LL7 AI-vs-reviewer round (round 4) with the existing lens tools (`eval/replay/lens_gap.py`, `report_lens.py`,
    `lens_score.py`) on cases decided after Sprints 9-10 are live (40+ cases); hand counts as in round 3.
  - Re-check request #84 after 10 Dec on 40-60 post-#84 applications (`income_followup.md` Check 3 queries; SELECT counts only).
  - Ask-volume re-measure (asks per family, utility share, doc-answer rate, STR re-uploads, officer free-form share).
  - Income Fail reason mix (from Sprint 7).
  - A findings register (one file under `docs/`, appended each round): case pattern, AI band, reviewer reason, lesson.
    No personal data.
  - Re-plan: revisit D1-B (drop bills), D4-B (pension amount in the figure), and whether the engine should read the
    per-person declared amounts.
- **Acceptance:** a report with each section-2 target, baseline vs now; register committed; re-plan items listed.
- **Complexity:** low-medium. ~5 files (reports and docs).
- **Flags:** Eligibility no. Stitch no. Migration no. Owner reads the report.
- **Timing:** after 10 Dec and once 40+ post-change cases are decided (owner's "round 4 only when the owner asks"
  rule applies: this sprint IS that ask, once approved here).

---

## 6. Dependencies

```
S1 ──> S2 (S2 reuses the spec file split in S1)       S3 independent (after S1, same file)
S4 ──> S5 ──┐
S6 ─────────┼──> S12
S11 ────────┘
S8 ──> S10 (signals.py)     S9 ──> S10 (both touch the verdict engine; S9 splits it)
S7 any time; best before S10 so new Fails carry reasons for the replay
S9, S10, S12 live ──> S13 (also needs 10 Dec + 40 decided cases)
```
Parallel lanes (two HalaTuju builder lanes, when free): S1 then S3 in one lane while S2's Stitch step runs; S4 and S7
can run side by side (different files); S8 and S9 side by side (S8 is display, S9 is engine). Never two lanes on
`check2_queries.py` / `check2_specs.py` or `verdict_engine.py` at once.

## 7. Risks

| Risk | Where | Mitigation |
|---|---|---|
| A bill or EPF ask is quietly counted by a gate, so removing it changes a status | S1 | S1 step 1 reads the gates first and stops if one counts it |
| Optional asks hidden, so families skip ones that later matter | S2 | Only spec-marked optional asks fold; reviewer can still raise a needed ask |
| A stale STR hides a raised income once `str_not_current` goes | S9 | D7 relies on S10's declared-income signal; S9 replay lists every Fail that moves up |
| New AI signals harm honest families (the replay showed 'all' would flag 5 passes to catch 2 Fails) | S10 | Cap at Unsure, never Rule not met; per-intake thresholds; replay gate with a 15% harm bar |
| Families learn to under-declare once the declared figure matters | S10, S12 | Signals compare declared with documented (a low declaration against a high slip is itself flagged); measure in S13 |
| Reviewers anchor on the "said vs shown" box | S8 | Labelled as a prompt; Guide says so; S13 checks the Fail reason mix |
| Pension reader judges too few papers genuine (no training set yet) | S4 | Evidence-only (D4-A); reviewer sees the amount; findings register collects samples |
| Edge-size files push a sprint over 600 lines | S1, S5, S7, S9, S11 | Split first, own commit, no behaviour change |
| In-progress applications break when the wizard changes | S5, S12 | Old route data keeps working; new step only for new or untouched drafts; fixtures for both |
| Translation length breaks the phone layout | S2, S5, S11, S12 | Stitch at phone width with the longest of en/ms/ta; mobile check |
| Small numbers make the targets noisy (benefit 14 decided, #84 n = 13) | S13 | Report counts with n; treat small cells as hints |
| Two cohorts with different per-person lines blend the signals | S10, S13 | Thresholds and results per intake |

## 8. Why 13 sprints, split this way

- **Safe, high-volume wins first.** Sprints 1-3 change who is asked, not who passes. They aim at about a third of all
  income asks (bills alone are 33.5%) and need no adversarial review, so they can ship quickly.
- **Blockers before the AI.** A family that cannot finish never reaches a reviewer; pension and sibling names
  (Sprints 4-6) fix real stalls and also clean the data the AI learns from.
- **Reasons before rules.** Sprint 7 makes every new income Fail explain itself, and Sprint 8 builds the signal
  calculation as display only. Sprint 10 then turns the same signals into an AI prompt, with real reasons to check against.
- **One money-touching change per sprint.** Pension proof, wizard card, names, STR proof and AI signals each change
  who passes or what counts as proof, so each gets its own Opus build, adversarial review and phone check.
- **The big redesign last, designed first.** The per-person step (Sprints 11-12) is the largest change. Capture is split
  from use, so the new data is visible and checked before any rule reads it.
- **Measure at the end, then re-plan.** Sprint 13 decides whether to go further (drop bills, count pension amounts,
  let the engine read per-person amounts).
- Merging is possible but not advised: S1 + S3 (both Check 2 text and triggers, ~30 files) would save one handoff;
  S4 + S5 would put a migration, a new reader and a new wizard card behind one review, which is too much.

## 9. Open items to confirm (not decisions)

- Request **#117**: the follow-up report found no November #117; the July #117 pension fix has been live since July.
  Confirm the number, or Sprint 13 reports #84 (and #85) only.
- Whether `scholarship_cohorts` will add intakes with new per-person lines before Sprint 10 (thresholds read live values).
- The reviewer FAQ (`faq-reviewer.tsx`, 458 lines) will pass 600 lines across Sprints 1-12; split it in the first
  sprint that would push it over.
