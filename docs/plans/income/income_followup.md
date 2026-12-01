# HalaTuju Income step: follow-up checks (28 Nov 2026, read-only)

Live DB (Supabase `pbrrlyoyyiftckqvzvvo`), SELECT only. No names, NRICs or contact details were written. Code cites are
at commit `d507fe832` (the main worktree on disk is older, so I read via `git show d507fe832:<path>`).
MEASURED = a count from a query. INFERRED = my reading. Population = the 238 applications with an income Pass/Fail
(`officer_verdict.income`), same as the first report.

## Check 1. Declared vs documented income

### 1a. How the two figures are built
- Declared = `intake_snapshot.profile.household_income` (what the student typed at apply; the whole household).
- Documented = for each member with a live salary slip, the largest `gross_income` (else `net_income`) read by the reader,
  summed over members. It only covers members who uploaded a slip (so it is a floor, not the full household).
- 184 of 238 decided cases have a documented slip amount (MEASURED). The other 54 have none (STR-only, EPF-only,
  informal, declaration).

### 1b. Gap distribution (n = 184), and the reviewer's income Fail rate
| Documented vs declared | n | Pass | Fail | Fail % | avg declared | avg documented | median gap (RM) |
|---|---|---|---|---|---|---|---|
| Documented below 50% of declared | 19 | 14 | 5 | 26% | 3,984 | 1,333 | -2,400 |
| 50-90% | 18 | 14 | 4 | 22% | 2,840 | 1,969 | -517 |
| Within +-10% | 62 | 58 | 4 | **6%** | 1,937 | 1,951 | 0 |
| Documented 110-150% of declared | 52 | 43 | 9 | 17% | 2,697 | 3,340 | +488 |
| Documented above 150% | 33 | 25 | 8 | 24% | 2,771 | 6,193 | +3,034 |

- Only **34% (62 of 184)** match within 10%. 46% (85) show MORE on paper than the family declared; 20% (37) show less.
  MEASURED.
- When the two agree, the reviewer fails 6%. When they disagree in either direction, 17-26%. Fail rate overall for
  disagreeing cases = 30/122 = 25% vs 4/62 = 6%. MEASURED.
- INFERRED: a mismatch between what was said and what was shown is a stronger predictor of an income Fail than the
  amount itself. Note the declared figure is the whole household while the slip total covers only members who
  uploaded one, so "documented below declared" mostly means "not every earner is documented".

### 1c. The level, by the documented amount alone (n = 184)
| Documented monthly total | n | Fail | Fail % |
|---|---|---|---|
| under 1,500 | 38 | 4 | 11% |
| 1,500-2,499 | 67 | 9 | 13% |
| 2,500-3,499 | 28 | 4 | 14% |
| 3,500-4,999 | 17 | 2 | 12% |
| 5,000 to the engine line | 14 | 3 | 21% |
| Over the engine line (see 2a) | 20 | 8 | **40%** |

MEASURED. The documented amount is flat at 11-14% until RM5,000. Only above the engine line does it climb, and even
there 12 of 20 were passed by the reviewer. So the documented slip total is a weak guide to the reviewer's decision.
The DECLARED figure was far sharper (first report: >=3,500 fails 32% vs 9%).

### 1d. The declared line is a cohort effect (new finding)
| Cohort (per-person line) | decided | Fail % | declared < 3,500: fail | declared >= 3,500: fail |
|---|---|---|---|---|
| 1 (RM1,584) | 88 | 7% | 3 of 62 (5%) | 3 of 26 (12%) |
| 3 (RM1,180) | 120 | 19% | 12 of 98 (12%) | **11 of 22 (50%)** |
| 5 (RM900) | 30 | 13% | 1 of 25 (4%) | 3 of 5 (60%) |

MEASURED. The "declared >= 3,500" signal lives almost entirely in cohorts 3 and 5 (14 of 27 = 52% fail) and hardly at
all in cohort 1 (12%). Income Fail rate by decision date follows: decided before Nov 6% (6 of 98), 1-24 Nov 19% (19 of
102), since 25 Nov 15% (4 of 26). INFERRED: the reviewers' practical cut-off tightened with the lower per-person lines of
cohorts 3 and 5 (or the reviewers changed); any rule built from all 238 pooled blends two different lines.

### 1e. The 19 "wrong passes"
Definition used: the AI income fact was Certain (`verified`, 10 cases) or Probable (`review`, 9 cases) and the reviewer
failed income. (Unsure = `recommend`, 7 cases, is not a wrong pass.) 19 of 33 income Fails.

| Feature | 19 wrong passes | 141 other Certain/Probable passes |
|---|---|---|
| Salary route | **14 (74%)** | 70 of 160 (44%) in the whole right-pass group |
| Only ONE earner's slip documented | 14 of 17 with a slip amount | 99 of 119 |
| A parent listed as an earner | all 19 | 24 of 160 have no earning parent |
| Father absent / idle / deceased | 8 (42%) | 38 (24%) |
| Declared per person (avg) | RM564 | RM508 |
| Documented per person (avg) | RM630 | RM644 |
| Documented per person over the cohort line | 3 | 7 |
| Declared per person over the cohort line | 0 | 3 |
| Cohort 3 / 1 / 5 | 11 / 5 / 3 | |
| Ended rejected | 14 | |
| Fail reason recorded | 6 of 19 (5 "other", 1 "proof missing"); 13 blank | |

MEASURED. The numbers on file do NOT explain these Fails: per-person income, declared or documented, is the same as the
passes (RM564 vs RM508 declared; RM630 vs RM644 documented), and 16 of 19 are far under their cohort's per-person line.
What they share: salary route (74%), one slip for the whole household, a working parent present. Notable individual
patterns (counts only): one case declared RM7,000 against a single RM1,800 slip and was graded Certain; one case's slip
covered a household of 3 at RM5,262 (about RM1,754 per person, over the RM1,180 line) but passed the engine through the
RM5,860 household line (see 2a); two more were graded Certain with a document total just under the RM5,860 line in a
household of 5 (cohort 5, line RM900 per person, about RM1,171 per person).
INFERRED: the reviewer saw something the engine cannot (an unlisted earner, an interview answer, a lifestyle signal, or
a stricter line than the engine's). Because 13 of 19 have no reason recorded, this cannot be proven. The case for a
required Fail reason stands.

### SQL used (Check 1)
```sql
-- documented total per application (largest slip per member, summed)
with slips as (
 select application_id, coalesce(nullif(household_member,''),'untagged') hm,
  max(nullif(regexp_replace(coalesce(nullif(vision_fields->'fields'->>'gross_income',''),
      vision_fields->'fields'->>'net_income',''),'[^0-9.]','','g'),'')::numeric) amt
 from applicant_documents
 where superseded_at is null and doc_type='salary_slip' and vision_fields->'fields'->>'gross_income' ~ '[0-9]'
 group by 1,2),
doc as (select application_id, sum(amt) docinc, count(*) nmem from slips where amt>0 and amt<100000 group by 1)
-- join to scholarship_applications (officer_verdict->>'income' in ('pass','fail'),
-- intake_snapshot->'profile'->>'household_income') and bucket docinc/decl.
-- wrong passes: jsonb_array_elements(ai_verdict_snapshot) f where f->>'fact'='income'
--   and f->>'status' in ('verified','review') and officer_verdict->>'income'='fail'
```

## Check 2. Code reading (commit d507fe832)

### 2a. The income "line" rule
- The line is **per intake (cohort), not a fixed RM figure**. Live values (MEASURED, `scholarship_cohorts`): household
  line RM5,860 in every cohort; per-person line RM1,584 (cohort 1), RM1,180 (3), RM1,000 (4, no decided cases), RM900 (5).
- `halatuju_api/apps/scholarship/income_engine/amounts.py:172-235` (`income_headroom`). It reads the lines from
  `criteria_read.income_ceilings` (line 207 area) and, for `any` mode (the live setting), passes if EITHER
  - household total <= household line (`passes_household`, amounts.py:226, "at most", ON the line passes), OR
  - household total / size < per-person line (`passes_per_person`, amounts.py:227, strictly UNDER).
  Ceiling for the margin = `max(household line, per-person line x size)` (amounts.py:214, `lines`), `breach_room = ceiling - gross` (amounts.py:215).
  "Over" only when BOTH tests fail; thin margin (`breach_room` < one per-person line) gives Unsure (amounts.py:230).
- The gate's own copy is `criteria.income_ok` (same sprint, TD-771 / ruling A, commit `24f674828`, 27 Nov).
- The per-household figure fed in is `income_per_capita` (amounts.py:~118-137): the SUM of each working member's income
  from `earner_monthly_income` (amounts.py:~64-100: slip gross first, then EPF-derived salary, then a declared informal
  amount that only counts if a valid STR or a support document backs it) divided by the household size. A member whose
  income cannot be read makes `all_known` false and the band at most Unsure.
- Where "Certain / Probable" comes from on the salary route: `verdict_income_salary.py` lines ~201-235: `band == 'over'`
  gives `gap` (red, `income_above_b40_line`); `probable`/`unsure` with `any_financial` gives `income_per_capita_ok`,
  and a declared amount is held at Probable (`income_declared_probable`, owner ruling 27 Oct, #374).
- **Consequence (MEASURED + code):** with a household line of RM5,860 as the primary test, a household passes the engine
  on total income alone up to RM5,860 whatever its size. Three of the 19 wrong passes are over their per-person line yet
  under RM5,860 (household of 3 at ~RM1,754 each against RM1,180). In `any` mode the per-person line only matters when
  size x per-person line > RM5,860 and there is no ... i.e. it rescues big households, it never tightens small ones.
  Whether `any` is what the owner intends for cohorts 3 and 5 is a policy question (INFERRED: the reviewers behave as if
  the stricter per-person line were the real test).
- Apply time: the profile asks `household_income` but I found no apply-time rejection by amount in the code I read.

### 2b. The STR route spec in code
- Spec: `docs/scholarship/str-proof-spec.md` (section 3 chip table, section 5 states, section 8 route seam).
- Precedence: `verdict_engine.py:295` `_str_precedence_verdict`. A genuine, approved, not-breached STR whose recipient
  matches (name OR NRIC) a parent/guardian with a CONFIRMED relationship settles income BEFORE the route split:
  `current` gives Certain (`verified`), `unconfirmed` (approved, no date) gives Probable (`review`, `str_not_current`).
  If there is no such STR the salary route runs.
- Who qualifies: `income_engine/evidence.py:63-95` `household_str_status` (genuine guard line ~84, status must be
  `current`/`unconfirmed`, then name or NRIC match). `evidence.py:30-60` `has_valid_str` lets a declared informal amount
  count and requires the STR is not provably a stranger's (TD-285).
- States and breach list: `income_engine/str_route.py:59` (`STR_COACH_STATES`), `str_route.py:282` `student_str_check`.
  Rejected / wrong_type / not_approved / stale / unreadable are "breached" and fall through to the salary route.
- Relevance: `str_not_current` is the doubt code firing on 45 decided cases (93% passed); it comes from the
  `unconfirmed` branch (no date on the page, a dashboard or collapsed status page) at `_str_precedence_verdict`'s last line.
- Note the STR route verifies WHO has STR; it does not use any amount. So amount-based gaps (Check 1) are invisible on
  that route: 5 of the 19 wrong passes are STR-route households.

### 2c. Sibling payslip name match: it IS compared with the wrong names
- The stored verdict `name_mismatch` for a salary slip comes from `vision/judge.py:66-101` `doc_student_verdict`: the
  extracted name must match ANY name in the `names` list (judge.py:97-100). Only bank statements, support letters, bills
  and STR are exempt (judge.py:85-96).
- The list is `vision/names.py:231-251` `reference_names`: the student, the guardians, `father_name`, `mother_name`, and
  `other_family_members[].name` (names.py line with `m.get('name')`).
- **`other_family_members` never holds a name.** The model help text (`models/applications.py:720-723`) says each entry is
  `{role, occupation, occupation_other}`. In the live table the keys are exactly `occupation, occupation_other, role`;
  all 154 entries have no name (MEASURED). So a sibling's own name is never in the reference list, and a sibling's slip
  can only match by luck (shared surname tokens). The sibling is compared with the student, guardian and parents, not
  with the sibling.
- The wrongly-compared outcome (MEASURED, live slips tagged to a sibling): brother 14 name_mismatch / 2 ok / 2 unreadable
  / 1 wrong_doc; sister 22 name_mismatch / 4 ok / 1 unreadable. **36 of 43 readable sibling slips (84%) read
  `name_mismatch`.** Parents' slips mismatch 50 of 272 father (18%), 22 of 169 mother (13%): background rate when the
  parent's name is in the list.
- Reach: this verdict is display and coaching only (`help_verdict.py:~199-203` `_help_other_document`, `doc_chips.py:285`),
  it does not feed the income band. The real identity check for a working member is the tagged member's own IC
  (`income_engine/identity_checks.py`). So the cost is a false "this is not your document" prompt to the student and a red chip for
  the reviewer, which fits the 21% re-upload loop. It also explains the first report's 71%: 40 of the 56
  "sibling / guardian / untagged" slips.
- Fix would be to give the roster a sibling name field (needs a form change and migration, so a sprint), or to skip the
  name test for tagged sibling slips and rely on the member's own IC.

## Check 3. Requests #84 and #117, effect since 25 Nov

### What was shipped
- **#84** (sprint "a working tick the family details disagree with", decided 25 Nov, CHANGELOG
  `### fix: sprint #84 ... (2026-11-25)`, `docs/decisions.md` 25 Nov): the student is ASKED before a disagreeing "working"
  tick is saved; the officer page WARNS. **Nothing owed and no verdict logic changes** ("blockers and the verdict do not
  read the rule", no version bump). It merged to main on 26 Nov (the first main commit holding it is dated 26 Nov); the
  exact publish hour was not confirmed.
- **#117**: I found NO request #117 in the November log, CHANGELOG or decisions. `#117` in the repo is applicant #117 of
  July (pension ask for a retired STR earner, CHANGELOG 2026-07-16; decisions "The pension is ask-and-evidence, NOT
  re-band", 14 Jul). That fix has been live since July, so it cannot be compared before/after 25 Nov. The nearest
  25 Nov income change is **#85** ("a payslip with two statutory deductions counts as a payslip", 25 Nov, `5a7228599`).
  Please confirm which request you mean; I report on #84 and note #85.

### Effect measured (tiny numbers; read as a hint only)
| | Oct 2026 | 1-24 Nov | 25 Nov | 26-28 Nov |
|---|---|---|---|---|
| Salary-route step-4 completions with ticks | 54 | 116 | 6 | 13 |
| Applications with a tick the details disagree with (saved) | 11 (20%) | 22 (19%) | 1 (17%) | 5 (38%) |
| Disagreeing ticks of all ticks | 11 of 66 | 27 of 154 | 1 of 7 | 6 of 14 |

- Expected effect of #84 is that a saved disagreeing tick is a CONFIRMED one. The rate did not fall in 26-28 Nov (5 of 13,
  38%), but n is 13, and confirmed ticks are the ones that stay. INFERRED: no measurable effect yet; too early.
- Income queries in the first 3 days after step-4 (all income-fact items): 25 Oct-24 Nov 254 apps, 6.4 per app; 25 Nov 11
  apps, 6.8 per app (slip asks 87 vs 7, pension asks 34 vs 0, EPF asks 192 vs 10). No change visible; n = 11.
- Outcomes: income decided since 25 Nov = 26 cases (4 Fail, 15%) against 102 in 1-24 Nov (19 Fail, 19%) and 98 before
  Nov (6 Fail, 6%). Only 3 of the 26 were completed after 25 Nov; the rest were mostly already in the pipeline, so none of
  the 26 could have been shaped by #84. The Fail rate moves with cohort and reviewer era (Check 1d), not with these
  requests.
- Bottom line: **small numbers, no detectable effect of #84 on income outcomes, and by design none was intended**
  (display and a question only). #117's pension rule is not testable as a recent change.

### SQL used (Check 3)
```sql
-- disagreeing ticks, per application, using the #84 rule (family.earner_tick_conflicts), recomputed in SQL
-- father/mother: occupation in (homemaker, retired, unemployed, unable, deceased, no_contact) or no name and no occupation
-- brother/sister/guardian: no other_family_members entry of that role, or every such entry non-earning
select ... from scholarship_applications a cross join lateral jsonb_array_elements_text(a.income_working_members) tick
where a.income_route='salary' and a.profile_completed_at >= '2026-10-01';
-- income queries: resolution_items where fact='income' and created_at within 3 days of profile_completed_at
-- decided: verdict_decided_at buckets, officer_verdict->>'income' in ('pass','fail')
```

## What this means for the moulds

**Mould A (per-person income type).** Supported, with a new reason: the roster has no sibling name field, so a sibling's
payslip is checked against the wrong people (84% mismatch, 2c). Mould A asks for each earner by person, so it can store
the name and test the slip against that name. It also takes care of tick/roster disagreements (#84 only warns). But A does
not touch the level problem: the 19 wrong passes are not about who earns but about household totals the engine reads
from one slip.

**Mould B (STR first).** The STR route never looks at an amount, so it cannot see any declared-vs-documented gap, and 5 of
the 19 wrong passes are STR-route. Keep STR as the shortcut, but do not treat a genuine STR as the end of the check when
the declared household income is at or above about RM3,500 in cohorts 3 and 5 (52% reviewer fail there). That is a policy
call, not a fix.

**Mould C (declare first, prove where near the line).** The strongest data point. A declared-vs-documented mismatch
(25% fail vs 6% when they agree) and a declared >=3,500 (50-60% fail in cohorts 3/5) are cheap prompts the engine
does not use. Two cautions: (1) the threshold is not stable across cohorts (12% fail at >=3,500 in cohort 1), so the
"line" must be tied to each intake's own per-person line, not a flat RM3,500; (2) the engine's own line passes small
households up to RM5,860 whatever the per-person line says (2a), which is the loosest place and a likely reason for the
Certain-but-failed cases. Decide whether `any` mode (either line passes) is intended for cohorts 3 and 5 BEFORE building C;
if the reviewers are applying the stricter per-person line, the engine is simply grading against a different rule.

**Do first regardless:** require a reason on an income Fail (13 of the 19 wrong passes have none), and fix the sibling
name reference. Both are small and neither changes a verdict.

## Open gaps
- Documented income covers slips only (not EPF-derived, STR or support letters).
- Declared household income may include income the family does not document; I did not split it by earner.
- Request #117 not found for November; confirm the number.
- Publish hour for #84 not confirmed; 26 Nov used as the cut.
- n for since-25-Nov is 6-13 applications. Treat as a direction check only.

## Split plan (if more work is wanted; this run stopped well under 120k)
1. Owner decision on `any` vs `all` income mode for cohorts 3 and 5 (policy; read-only replay of the 238 under `all`
   would show how many wrong passes it catches). One agent, read-only, small.
2. Required income Fail reason (small-change lane, web + api, tests).
3. Sibling name: either a roster name field (sprint, migration) or skip the name test for tagged sibling slips (small).
4. Re-run Check 3 after 10 Dec with 40-60 post-#84 applications.
