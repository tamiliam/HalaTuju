# HalaTuju — the Income step: an evidence-based investigation

Date: 28 Nov 2026. Read-only. Live database (Supabase `pbrrlyoyyiftckqvzvvo`), code at `d507fe832`.
Counts only: no names, NRICs, contact details or free text were read out. Free text (employer field,
reviewer notes) was sorted into categories inside SQL; only the category counts left the database.

Labels: **MEASURED** = a count straight from a query (the query idea is given). **INFERRED** = my
reading of measured numbers; it could be wrong.

---

## 0. Method

**Where things live (read from the code first).**

| What | Where |
|---|---|
| Household roster | `scholarship_applications.father_occupation`, `mother_occupation`, `other_family_members[].occupation` (codes from `family.PROFESSION_CHOICES`) |
| Occupation groups | `family.py`: formal = the 16 "Employed" codes; informal = `INFORMAL_OCC` (17 codes); benefit = `BENEFIT_OCC` (retired, unable); `NON_EARNING` = homemaker, retired, unemployed, unable, deceased, no_contact |
| Route / ticks | `income_route` (str / salary / blank), `income_working_members` (salary ticks), `income_declared` (declared informal amount) |
| Apply-time claims | `intake_snapshot.profile`: `household_income`, `household_size`, `receives_str`, `receives_jkm` (`form_data` is empty for every row) |
| AI prediction | `ai_verdict_snapshot` (list of 4 fact dicts: `fact`, `status`, `evidence`, `unresolved`). Band computed exactly as `fact_bands.fact_band` (Certain / Probable / Unsure / Can't verify / Rule not met) |
| Human answer | `officer_verdict.income` = pass / fail; `officer_verdict.fail_reasons.income` |
| Score | `ai_score.POINTS` (Certain +2/-10, Probable +1/-3, Unsure 0/0, Can't verify -1/+1, Rule not met -10/+2), score = points / (2 x facts) |
| Check-2 / system / officer queries | `resolution_items` (fact, code, status open/resolved/waived, created_at, resolved_at, resolution_doc_id) |
| Documents | `applicant_documents` (live = `superseded_at is null`); reader output in `vision_fields`: `student_verdict` (ok / name_mismatch / unreadable / wrong_doc), `authenticity.status` (genuine / suspect / ...), `fields.employer` |
| Re-uploads | `document_slot_replaces.uploads` per slot |

**Populations.**
- All applications: 1,068. Every row has `submitted_at` (the apply form). "Step 4 done"
  (`profile_completed_at` set) = **421**. Not yet step 4: `shortlisted` 389 (in progress) + `expired` 30.
- Decided on income (`officer_verdict.income` pass/fail): **238** (226 carry `verdict_decided_at`, the
  set the official AI score uses; 12 are pre-interview rejects without the stamp).
- **Test exclusion:** there is no test flag in the schema. I excluded rows whose `notify_email` looks like
  a test/staff address (example., test, tamilfoundation, halatuju, mailinator, `+` tags) — **2 rows**
  (1 rejected in cohort 1, 1 shortlisted in cohort 5), neither in the decided set. Other sandbox rows may
  remain undetected (data gap).

---

## 1. Who are these households? (step-4 done, n = 421)

**MEASURED** (roster codes grouped by `family.py` sets; household class = best earner present: formal >
informal > pension/benefit > "other" > none).

| Household class | n | share | STR route | salary route | says STR at apply | JKM | median declared income (RM) | income decided: pass / fail |
|---|---|---|---|---|---|---|---|---|
| Has a formal earner | 192 | 46% | 85 | 107 | 145 | 7 | 2,500 | 79 / 23 |
| Informal only (no formal) | 145 | 34% | 70 | 75 | 112 | 5 | 1,800 | 81 / 7 |
| Pension / benefit only (retired or unable) | 29 | 7% | 9 | 20 | 18 | 3 | 2,000 | 13 / 1 |
| "Other" occupation only | 30 | 7% | 13 | 17 | 22 | 1 | 1,600 | 13 / 2 |
| No earner listed (homemaker / unemployed / deceased / no contact) | 15 | 4% | 10 | 5 | 13 | 2 | 1,800 | 9 / 0 |
| Roster empty | 10 | 2% | 4 | 6 | 7 | 0 | 3,209 | 10 / 0 |
| **All** | **421** | | **191** | **230** | **317** | **18** | **2,000** | **205 / 33** |

- **54% of households (229 / 421) have NO formal earner.** MEASURED.
- Parent occupations (step-4 done): fathers — informal 153, formal 86, deceased 42, retired 37,
  other 33, unemployed 32, no contact 19, unable 7. Mothers — homemaker 161, formal 95, unemployed 61,
  informal 42, other 19, retired 13, unable 9, deceased 8. MEASURED.
- **Retired / unable parents: 66** (father 44, mother 22) in 421 households; they are the *only*
  earner type in 29. MEASURED.
- Household size: average 5.1 in every class. MEASURED.
- STR: 317 (75%) said "I receive STR" at apply, but only 191 took the STR route. **126 STR claimers
  (40%) went down the salary route.** MEASURED. INFERRED: they hold STR but not a document the engine
  accepts as approved (the SALINAN problem, see `str_not_current` below).
- JKM: 18 (4%). PTPTN: not held in any column I found (data gap).

---

## 2. Where do students get stuck?

### 2a. Before submitting step 4 (n = 419 shortlisted + expired)

Blockers are computed live (`services/blockers.py`) and **never stored**, so "blocked at submit" cannot
be counted directly. This is the current state of unsubmitted forms. MEASURED.

| State | shortlisted | expired |
|---|---|---|
| No documents at all yet | 279 | 18 |
| Salary route, nobody ticked (= `income_incomplete`) | 4 | 0 |
| Route chosen, **no income document yet** | 51 (31 already uploaded the offer letter) | 6 |
| Income documents uploaded | 55 | 6 |

- **Of the 122 students who have started documents but not submitted, 61 (50%) chose a route and have
  no income document.** 31 of them did upload the offer letter. MEASURED. INFERRED: income is where
  started forms wait longest; I have no timestamps per step, so I cannot prove it is the *last* step
  they touched.
- Of those 57 stalled (route chosen, no income doc, excluding 4 nobody-ticked): STR route 32
  (18 with an informal parent), salary route 29 (9 informal parent, **7 retired/unable parent**). MEASURED.
- Salary-route ticks that disagree with the roster (the #84 rule, recomputed in SQL on saved ticks),
  step-4 done: retired/unable ticked 17 (father 13, mother 4), other non-earning ticked 20, member not
  listed 22 — **59 of ~330 ticks (18%)**. MEASURED (ticks, not households). The #84 warning went live
  25 Nov, so nearly all of these predate it. INFERRED: families tick the retired parent "working" because
  that is the only way to upload the pension statement — exactly the trigger case.

### 2b. After submitting: income queries (`resolution_items`, fact = income) — MEASURED

| Query family | items | apps | resolved | waived | still open | answered with a document | median days | 90th pct days |
|---|---|---|---|---|---|---|---|---|
| Utility bills (recheck, holder, address, high use) | 872 | 396 | 633 | 27 | 212 | 318 | 0.0 | 6.1 |
| Household / siblings | 667 | 392 | 534 | 14 | 119 | 0 | 0.0 | 4.1 |
| **EPF missing (per member)** | 301 | 231 | 174 | 36 | 91 | **82 (27%)** | 0.3 | 9.0 |
| Officer free-form (`officer_N`) | 168 | 87 | 83 | 33 | 52 | 82 | 0.3 | 7.6 |
| **Salary slip / income proof missing** | 150 | 130 | 87 | 17 | 46 | **56 (37%)** | 0.4 | 5.2 |
| **STR not current / no doc** | 123 | 118 | 52 | 13 | **58 (47%)** | 11 | 0.6 | 8.7 |
| Informal income / work detail | 102 | 98 | 75 | 0 | 27 | 0 | 0.0 | 3.2 |
| Income document stale | 100 | 100 | 44 | 15 | 41 | 40 | 1.0 | 9.3 |
| Pension amount / proof (#117) | 44 | 33 | 39 | 0 | 5 | 7 | 0.0 | 4.1 |
| Earner identity / relationship | 42 | 32 | 25 | 4 | 13 | 2 | 1.7 | 12.3 |
| Unemployment detail / EPF | 31 | 31 | 17 | 9 | 5 | 0 | 0.4 | 2.0 |

- Questions answered in words (household, informal, pension amount) close fast and fully (median 0 days,
  75-95% resolved). **Questions that demand a document (EPF, salary slip, STR) close slowly and rarely
  with the document asked for.** MEASURED.
- Who the EPF / salary-slip asks hit (father/mother asks joined to that parent's occupation):

| Ask | member's occupation | n | doc given | answered without doc | waived | open |
|---|---|---|---|---|---|---|
| EPF missing | formal | 113 | 34 | 32 | 9 | 38 |
| EPF missing | unemployed | 78 | 16 | 24 | 7 | 31 |
| EPF missing | informal | 22 | 11 | 6 | 1 | 4 |
| EPF missing | retired / unable | 9 | 1 | 6 | 0 | 2 |
| Salary slip missing | formal | 47 | 25 | 6 | 5 | 11 |
| Salary slip missing | informal | 16 | 4 | 3 | 9 | 0 |
| Pension proof missing | retired / unable | 10 | 7 | 1 | 0 | 2 |

  MEASURED. Even formal earners give the EPF statement only 30% of the time when asked.
- Officers wrote their own income queries in **87 applications (21% of step-4)**. MEASURED. INFERRED:
  the auto-queries miss something officers need often.
- Re-uploads (`document_slot_replaces`): **STR slots are re-uploaded more than any other slot: 57 of 105
  slots (54%) re-uploaded, 38 (36%) three or more times.** Salary slip 37/145 (26%), EPF 3/36 (8%).
  The STR table holds 634 uploads for 264 live documents. MEASURED.

---

## 3. AI prediction vs the human verdict on Income

**MEASURED** (band from `ai_verdict_snapshot` exactly as `fact_band`; human = `officer_verdict.income`).

### 3a. The matrix (all 238 decided)

| AI band | human Pass | human Fail | of which STR route (P / F) |
|---|---|---|---|
| Certain | 104 | **10** | 53 / 1 |
| Probable | 56 | **9** | 37 / 4 |
| Unsure | 33 | 7 | 6 / 1 |
| Can't verify | 7 | 0 | 2 / 0 |
| Rule not met | **5** | 7 | 0 / 0 |
| **Total** | 205 | 33 | 98 / 6 |

- **The owner's "25%" is the official AI score, not an agreement rate.** Income score on the 226 stamped
  cases = **22%** (100 points of 452); on the 53 decided since 19 Nov = **25%**; before = 21%. Identity
  82%, Academic 69%, Pathway 65%. Income is the weakest fact by far. MEASURED.
- Plain agreement is higher: AI pointing the same way as the human (Certain/Probable + Pass, or Rule not
  met/Can't verify + Fail) = **167 / 238 = 70%**; AI on the fence (Unsure) 40 (17%); AI pointing the
  wrong way 31 (13%). MEASURED.
- **The AI almost never catches an income Fail.** Of 33 human Fails, the AI said Rule not met / Can't
  verify for only **7 (21%)**; it said Certain or Probable for **19 (58%)** ("generous-wrong"). Each
  Certain-Fail costs 10 points, so the 10 Certain-Fails alone wipe out 100 points — half of all income
  points. MEASURED.
- When the AI says Certain it is right 91% of the time (104/114). When it says Rule not met it is right
  58% (7/12). MEASURED.
- Fail reasons are mostly missing: of 33 income Fails, 25 have no reason, 5 "other", 2 "proof missing",
  1 "interview differs". MEASURED. So we cannot tell from the data *why* a reviewer failed income.
- 28 of the 33 income Fails ended `rejected`. MEASURED. INFERRED: an income Fail is effectively
  "this family is not poor enough", a level judgement, not "the proof is weak".

### 3b. What drives the disagreement (route x household class)

| Household | route | n | human fails | AI right | AI unsure | generous-wrong | harsh-wrong | points |
|---|---|---|---|---|---|---|---|---|
| **Formal earner** | **salary** | **62** | **21 (34%)** | 37 | 9 | 10 | 6 | **-59** |
| Formal earner | STR | 40 | 2 | 35 | 2 | 2 | 1 | +50 |
| Informal | salary | 45 | 4 | 21 | **18 (40%)** | 4 | 2 | +14 |
| Informal | STR | 43 | 3 | 36 | 4 | 2 | 1 | +41 |
| Benefit | salary / STR | 9 / 5 | 1 / 0 | 6 / 4 | 3 / 1 | 0 | 0 | +11 / +6 |
| None / other | salary / STR | 18 / 16 | 1 / 1 | 13 / 15 | 3 / 0 | 0 / 1 | 2 / 0 | +9 / +22 |

MEASURED. Two clear drivers:
1. **Formal earner on the salary route** (26% of decided cases) holds 64% of all income Fails and drags
   the score below zero. Without this group the income score would be about 39% (153 of 352 points).
2. **Informal earner on the salary route**: the AI sits on the fence 40% of the time (0 points each).

**STR route overall: 104 cases, 6 Fails, +119 points = 57%.** Salary route: 134 cases, 27 Fails,
-25 points = -9%. MEASURED.

Noise in the AI's doubt codes (`unresolved` on the income fact, decided cases) — MEASURED:

| Doubt code | with Pass | with Fail |
|---|---|---|
| `str_not_current` | **42** | 3 |
| `income_unverified_needs_interview` | 29 | 7 |
| `income_declared_probable` | 16 | 6 |
| `income_above_b40_line` | 5 | 7 |
| `document_not_genuine` | 3 | 2 |

`str_not_current` fires on 45 decided cases and the human passed 93% of them. INFERRED: it lowers the
band on families the reviewer is happy with — it costs points without adding information.

---

## 4. What documents arrive as income proof (live documents) — MEASURED

| Slot | live docs | reader "ok" | name mismatch | unreadable | wrong doc | genuine | suspect |
|---|---|---|---|---|---|---|---|
| Salary slip | 508 | 381 | **112 (22%)** | 14 | 1 | 231 | **177 (41% of judged)** |
| STR | 264 | 248 | 15 | 1 | 0 | 218 | 17 |
| Electricity bill | 308 | 247 | 39 | 2 | 2 | 225 | 5 |
| Water bill | 287 | 239 | 34 | 2 | 3 | 203 | 4 |
| EPF | 190 | 146 | 36 | 4 | 4 | 88 | 3 (86 other: likely_genuine / low_confidence / wrong_type) |
| Income support letter | 49 | 48 | 0 | 1 | 0 | 0 | **38 (all judged)** |
| Bank statement | 9 | 7 | 1 | 0 | 0 | — | — |

No penghulu / employer letter slot exists apart from `income_support_doc`; no pension slot exists.

**What is really in the "salary slip" slot** (employer text sorted in SQL into issuer categories, joined
to the tagged member's occupation) — MEASURED:

| Member who "earns" | slips | judged genuine | judged suspect |
|---|---|---|---|
| Formal worker | 195 | 137 (70%) | 23 (12%) |
| **Informal worker** | **135** | **23 (17%)** | **89 (66%)** |
| **Retired / unable** | **34** | 10 | 15 |
| Non-earning (homemaker, unemployed ...) | 35 | 11 | 16 |
| Sibling / guardian / untagged | 56 | 39 | 7 (but **40 name mismatches, 71%**) |

- **74% of informal-only households (107 / 145) uploaded something into the salary-slip slot; 83% of
  pension-only households (24 / 29) did too.** Only 12% of informal households used the support letter.
  MEASURED. INFERRED: the mould pushes self-made or non-payslip papers into a payslip slot, where the
  reader then calls two-thirds of them suspect.
- Siblings' slips fail the name check 71% of the time. INFERRED: the name match is checked against the
  wrong reference for siblings (worth a look; not verified in code).

**Did officers accept income anyway when the documents were weak?** Each decided case put in one bucket
by its best income document — MEASURED:

| Best income document on file | n | Pass | Fail | fail rate |
|---|---|---|---|---|
| A genuine STR | 105 | 100 | 5 | 5% |
| An STR not judged genuine | 22 | 20 | 2 | 9% |
| **A good salary slip (genuine + name ok)** | 39 | 24 | **15** | **38%** |
| A genuine EPF, no good slip | 14 | 12 | 2 | 14% |
| **Only weak slips (suspect / name mismatch)** | 50 | **41** | 9 | 18% |
| Only an income support letter | 8 | 8 | 0 | 0% |

**The strongest proof (a clean payslip) has the highest Fail rate; weak proof is passed 82% of the
time.** MEASURED. INFERRED: reviewers judge the *level* of income, and a clean payslip is what reveals a
level above the line. Weak paper from a poor-looking household is accepted. The engine treats proof
quality as the question; the human treats need as the question.

---

## 5. Informal income — MEASURED unless marked

- Informal-only households: 145 of 421 (34%); with an informal earner at all (incl. mixed): more (father
  informal alone is 153).
- Proof they gave: salary-slip slot 107, STR 79, EPF 32, support letter 18, bank statement 4, declared
  amount (`income_declared`) 21.
- Check-2 informal questions: `informal_income_detail` 63, `informal_work_detail` 39 — 75 of 102
  resolved, all in words, median 0 days.
- Outcome: 88 decided, **7 Fails (8%)** — the lowest Fail rate of any earner class. Median time from
  step-4 submit to decision 11.2 days (formal 13.0, benefit 17.1, none/other 15.1).
- `income_declared` used in 21 decided cases; 5 failed (24%). Small n.
- INFERRED: informal families are not where the risk is. The pain for them is the paperwork (suspect
  slips, the 40% "Unsure"), not the outcome.

---

## 6. Unused signals, ranked by how well they predict the human income decision

Base rate: 33 Fails in 238 (14%). All MEASURED as cross-tabs on the 238 decided cases.

| Rank | Signal (already held) | Fail rate, low vs high | Notes |
|---|---|---|---|
| 1 | **Declared household income at apply** (`intake_snapshot.profile.household_income`) | <3,500: 16/185 (9%) vs **≥3,500: 17/53 (32%)**; ≥5,000: 38% | Not used by the AI band. Used as a flag alone it catches **17 of 33 Fails (52%)** vs the AI's 7 (21%), at 36 false alarms |
| 2 | **Route x STR claim** | STR route 6% · claims STR but took salary 15% · no STR claim, salary route **27%** | Free; known before any document |
| 3 | **Household has a formal earner** | informal 8%, benefit 7%, formal **23%** (salary route formal 34%) | Already in the roster |
| 4 | Declared per-capita (income / size) | <500: 9% · 750+: 27% | Weaker than raw income (size is noisy) |
| 5 | Best income document type (section 4) | genuine STR 5% · clean payslip 38% | Tells you level, not risk of fraud |
| 6 | JKM | yes 3/10 (30%) vs 13% | Tiny n; counter-intuitive; ignore for now |
| 7 | Household size | ≤5: 11-13% · 6+: 19% | Weak |
| 8 | Siblings in tertiary | 0: 17% · 1: 13% · 2+: 12% | Weak, right direction |
| 9 | First in family | 17% vs 12% | Weak |
| 10 | **Utility bills** (engine's soft codes) | `utility_hardship` 6/76 (8%), `utility_percapita_b40` 11/105 (10%), `utility_percapita_high` **3/35 (9%)** | **No signal.** A "high" bill does not predict a Fail. 872 bill queries across 396 apps buy almost nothing for the income decision |
| — | Reviewer notes | 97 notes; 75 did not fall in any category | Too sparse to use (data gap) |
| — | PTPTN, location | not held / not tested | Data gap |

A simple combined flag "declared ≥3,500 OR (salary route and no STR claim)" catches 20 of 33 Fails
(61%) with 65 false alarms. MEASURED. INFERRED: as a *prompt to look harder* (not a verdict) it beats
the current AI on Fails, which is where the AI loses its points.

---

## 7. Candidate moulds for the income step

### Mould A — "Who brings money in, and how?" (per-person income type)

For each roster member, one question: **Works for an employer / Works for themselves or daily wage /
Gets a pension or benefit / No income.** Proof options follow the type:
- Employer: payslip OR EPF OR employer letter (any one).
- Self / daily wage: a declared monthly amount + one of: support letter (penghulu / ketua kampung /
  temple / employer), bank statement, or nothing extra if a genuine STR is on file.
- Pension / benefit: a pension or benefit statement (its own slot, its own reader label), amount asked.
- No income: one line why (the existing `income_nonearning`).

Numbers for it: 54% of households have no formal earner; 135 informal and 34 retired/unable members
pushed papers into the payslip slot (66% / 44% judged suspect); 17 retired parents ticked "working";
`income_incomplete` and #84 both disappear because "pension" and "no income" are real answers.
Risks: more branches to build and translate; the reader needs a pension label; informal amounts are
self-declared (but informal Fails are only 8%).

### Mould B — "STR first, then only what is missing"

Ask STR first and treat a genuine, current STR as enough for the means test (as today), but **fix the
STR path** so it holds: accept the approval screen in more forms, stop `str_not_current` lowering the
band when the reviewer has nothing against the case, and route STR claimers without a good copy to
"upload what you have" rather than to the salary route. Everyone else goes to Mould A.

Numbers: STR route Fail rate 6%, AI score 57% on it; 126 STR claimers (40%) went to the salary route;
STR slots are re-uploaded 54% of the time (36% three or more times); 58 of 123 STR-not-current queries
are still open; `str_not_current` fires on 45 decided cases, 93% passed.
Risks: STR is a government list, not proof of today's income; a stale STR may hide a raised income.
Needs owner policy on "how current".

### Mould C — "Declare first, prove where it matters" (risk-led)

Ask every family the monthly income per earner and type (cheap, words only — those questions close in 0
days). Then ask for documents **only where the case is near or over the line**: declared ≥ RM3,500, a
formal earner on the salary route, or no STR. Others get light proof (any one document or a letter).

Numbers: declared income ≥3,500 already flags 52% of Fails (AI: 21%); formal-salary cases hold 64% of
Fails; document-demanding queries convert to a document only 27-37% of the time, so asking fewer, sharper
ones is cheap; weak documents are passed 82% of the time anyway.
Risks: families may learn to under-declare (the declared figure drives the ask); needs a spot-check rate
and the "declared vs documented gap" measured (not measured here, see gaps); touches eligibility /
money, so the adversarial review and owner sign-off rules apply.

These can combine: A as the form, B as the STR shortcut, C as the rule for how much proof each case needs.

---

## 8. Open questions and data gaps

1. **Why do reviewers fail income?** 25 of 33 Fails carry no reason. Make the income Fail reason
   required (e.g. "over the line", "proof missing", "story does not add up") before any rule change.
2. **Declared vs documented income gap** not measured: the documented amount sits inside the verdict
   evidence / reader fields (`net_income`, `gross_income`); comparing it with the apply-time figure per
   case is the next query (split plan step 1).
3. Blockers are not logged, so "blocked at submit" can only be approximated from current state.
   A counter on the blocker would settle it.
4. No per-step timestamps for the draft; "stalled at income" is inferred from what is missing.
5. QC second looks (`officer_verdict.qc_fact_checks`) exist on only 3 cases; I did not apply the lens's
   QC turn-over (it would move at most a few Fails to Pass).
6. Test rows: no flag; 2 excluded by email pattern; there may be more.
7. PTPTN and location (state) not tested against the decision.
8. The sibling-slip name mismatch (71%) needs a code check: is the sibling compared with the right name?
9. Occupation codes are read today, not as they were when a query was raised (a small drift risk).
10. Small cells: benefit (14 decided), JKM (10), declared amount (21). Treat those rates as hints.
