# Income replay: 'any' (today) vs 'all' (28 Nov 2026, read-only)

Live DB pbrrlyoyyiftckqvzvvo, SELECT only, counts/cohorts/amounts only. Code read at d507fe832.
MEASURED = query count. INFERRED = my reading.

## 0. Method and caveats

- Population: applications with `officer_verdict.income` pass/fail = **240** (the earlier reports said 238; 2 more were
  decided since, 228 carry `verdict_decided_at`). 19 wrong passes confirmed (AI income status verified/review + reviewer fail;
  cohort split 1/3/5 = 5/11/3). No test-email rows fell in the decided set.
- Lines per cohort (`scholarship_cohorts.income_ceiling` / `per_capita_ceiling`; criteria JSON income section is `any`): household RM5,860 everywhere;
  per-person RM1,584 (c1), RM1,180 (c3), RM900 (c5).
- Rules (amounts.py:172-235 `income_headroom`, at d507fe832): 'any' = over only when total > household line AND total/size >= per-person line.
  'all' (code already exists, amounts.py `both = mode == 'all'`, ceiling = min) = over when total > household line OR total/size >= per-person line.
  Household line passes ON the line; per-person line must be strictly UNDER (TD-771).
- The figure the engine uses: `income_per_capita` (amounts.py ~118-137) = SUM of each working member's `earner_monthly_income` (amounts.py:64-90):
  slip gross first, then EPF-derived salary, then a declared informal amount (only if STR or support doc backs it). It is NOT the apply-time
  `household_income`. Replay figure A (main) = my reconstruction: per member the largest live slip gross (else net), summed. It omits the EPF
  and declared-informal fallbacks, so it is a floor and slightly understates what the engine would see.
  Figure B (alternate) = declared apply-time `household_income` (whole household). The engine does NOT use B; shown because it was the sharper signal.
- STR route: a genuine STR settles income and ignores amounts (verdict_engine.py:295, evidence.py:63), so engine outcome = Pass for every `income_route='str'` case under 'any' and 'all'.
  So 'all' can only change salary-route cases.
- Engine outcome: P = not over, O = over, U = no figure (salary route, no slip amount: neither mode can decide).
- Variant V = 'all' + STR route is flagged O when declared household income > RM5,860 (the household line). Only 1 STR case has that (reviewer PASS).

## 1. Confusion tables, figure A (slip total). Rows = engine, cols = reviewer. n = 240

Overall (pass / fail):
| Engine | 'any' today | 'all' | Variant V |
|---|---|---|---|
| Pass (not over) | 180 / 24 | 175 / 21 | 174 / 21 |
| Over | 10 / 8 | 15 / 11 | 16 / 11 |
| Undecided (no figure) | 17 / 1 | 17 / 1 | 17 / 1 |
| n | 240 | 240 | 240 |

Per cohort (pass / fail):
| Cohort | Engine | 'any' | 'all' | V |
|---|---|---|---|---|
| 1 (n=88) | Pass | 72 / 6 | 68 / 6 | 68 / 6 |
| | Over | 5 / 0 | 9 / 0 | 9 / 0 |
| | Undecided | 5 / 0 | 5 / 0 | 5 / 0 |
| 3 (n=120) | Pass | 81 / 15 | 81 / 13 | 80 / 13 |
| | Over | 4 / 7 | 4 / 9 | 5 / 9 |
| | Undecided | 12 / 1 | 12 / 1 | 12 / 1 |
| 5 (n=32) | Pass | 27 / 3 | 26 / 2 | 26 / 2 |
| | Over | 1 / 1 | 2 / 2 | 2 / 2 |
| | Undecided | 0 / 0 | 0 / 0 | 0 / 0 |

(Over under 'all' vs 'any': cohort 1 adds 4 passes, 0 fails; cohort 3 adds 0 passes, 2 fails; cohort 5 adds 1 pass, 1 fail.)

Salary route only, by cohort (reviewer pass / fail / wrong-passes): c1 34 / 5 / 4; c3 64 / 18 / 7; c5 9 / 4 / 3 (STR route carries the other 5 wrong passes: c1 1, c3 4).

## 2. Wrong passes caught, and the harm

| | 'any' | 'all' | V |
|---|---|---|---|
| Wrong passes (19) flagged over | 1 | **3** (c3 2, c5 1) | 3 |
| Wrong passes still passing | 18 | 16 | 16 |
| Reviewer-PASS families flagged over (harm) | 10 | **15** | 16 |
| Reviewer-FAIL flagged over | 8 | 11 | 11 |

So going 'any' to 'all' catches **2 more** wrong passes (1 to 3 of 19) and newly flags **5** reviewer-pass families (and 3 reviewer fails, 2 of them wrong passes, 1 other).
Of the 19, 14 are salary route; 5 are STR route and none of them is touched by 'all' (STR ignores amounts).
Of the 16 wrong passes 'all' still misses: 5 are STR route, 11 salary route with a slip total under every line (or no total for the whole household; the per-person average is far under the line, see earlier report 1e).

Newly-flagged by 'all' (over under 'all', not under 'any'), figure A, all salary route:
| Household size | reviewer pass | reviewer fail | of which wrong pass |
|---|---|---|---|
| 1-3 | 1 | 1 | 1 |
| 4-5 | 4 | 1 | 1 |
| 6-7 | 0 | 0 | 0 |
| 8+ | 0 | 1 | 0 |
| total | **5** | 3 | 2 |
Total over under 'all' (reviewer-PASS, incl. those already over under 'any') by size: 1-3 = 6, 4-5 = 8, 6-7 = 1, 8+ = 0 (reviewer-fail: 1, 4, 4, 2).
By route: all harm is salary route (15 of 15 under 'all'). Under V one extra reviewer-pass STR family (size 1-3, cohort 3) is flagged: harm 16, route STR 1.
By cohort the 5 new passes flagged: cohort 1 = 4, cohort 5 = 1, cohort 3 = 0. INFERRED: the harm lands mostly in cohort 1 (4 of 5, from the per-cohort table) in small/mid households whose total is under RM5,860 but whose per-person share is at or above the per-person line.

Per-person line only becomes the binding test when size x per-person line < RM5,860: size under about 3.7 (c1), 5.0 (c3), 6.5 (c5). Above those sizes the household line RM5,860 is the tighter test and 'all' changes nothing.

## 3. Variant V (all + genuine STR does not end the check when declared household income > household line)
- Only **1** of 106 STR-route cases has declared income over RM5,860. It is a reviewer PASS, in cohort 3, size 1-3. So V = 'all' plus 1 more harmed family and **0** more wrong passes caught.
- The declared level that mattered in the earlier report (>= RM3,500 in c3/c5) is far below the RM5,860 line, so a rule keyed on the household line cannot reach those STR-route wrong passes. Declared per person for the 5 STR wrong passes is far under the per-person lines (earlier report 1e).

## 4. Figure missing (neither mode can decide)
- Salary route (134 cases): **18** have no slip-derived figure (17 reviewer pass, 1 fail). None has a missing household size.
  By cohort: c1 5, c3 13, c5 0. Under figure B (declared) none lacks a figure.
- These 18 are the cases where the engine uses EPF-derived or declared informal amounts in reality; my reconstruction has no figure for them, the real engine may have one. Treat 18 as an upper bound on "undecidable".
- STR route (106): not applicable, STR settles them.

## 5. Alternate figure B (declared household income, salary route only; not what the engine uses)
| | any | all | V |
|---|---|---|---|
| Over: reviewer pass / fail | 0 / 0 | 4 / 8 | 5 / 8 |
| Wrong passes caught | 0 | 1 | 1 |
Newly over under 'all' by size (pass/fail): 1-3 = 3/2, 4-5 = 1/3 (1 wrong pass), 6-7 = 0/1, 8+ = 0/2. By cohort: c1 3 pass / 2 fail; c3 0 / 5; c5 1 / 1.
Under 'any' nobody is over on declared income (declared figures never exceed RM5,860 and also clear the per-person line). So on the declared figure 'all' is a better filter (8 of 12 flagged are reviewer fails, 67%) but catches only 1 of the 19 wrong passes.

## 6. Plain-English conclusion
- 'all' (must be under BOTH lines) is a small change in effect: it catches 2 extra wrong passes (1 to 3 of 19) at the cost of 5 extra reviewer-pass families flagged over (and 3 reviewer fails flagged, so 3 of 8 newly flagged are right). That is roughly a 3-in-8 hit rate, vs the base fail rate 14%.
- It does not help where the wrong passes are: 5 of the 19 are STR route (amounts ignored) and 11 of the 14 salary ones sit far under both lines on the figures we hold. The variant (STR + declared > RM5,860) adds 1 harmed family and catches none.
- Harm sits in small and mid households (1-5 persons: all 5 newly flagged passes), mainly the cohort-1 line; none in households of 6+.
- INFERRED: the wrong passes are not a line-choice problem. The reviewer's level judgement is not recoverable from the income fields the engine reads; the declared-vs-documented gap and a required Fail reason (earlier reports) are better levers.
- Least harm for most catch: of these, plain 'all' (not V). Better than either: use 'all' only as a "look harder / Unsure" prompt, not a hard Over, and pair with the declared >= ~RM3,500 (c3/c5) flag.

## SQL used (shapes; run as SELECT via Supabase MCP)
```sql
with slips as (select application_id, coalesce(nullif(household_member,''),'untagged') hm,
  max(nullif(regexp_replace(coalesce(nullif(vision_fields->'fields'->>'gross_income',''),vision_fields->'fields'->>'net_income',''),'[^0-9.]','','g'),'')::numeric) amt
  from applicant_documents where superseded_at is null and doc_type='salary_slip' and vision_fields->'fields'->>'gross_income' ~ '[0-9]' group by 1,2),
doc as (select application_id, sum(amt) docinc from slips where amt>0 and amt<100000 group by 1),
base as (select a.cohort_id c, coalesce(a.income_route,'blank') route, a.officer_verdict->>'income' rev,
  (intake_snapshot->'profile'->>'household_size')::int sz, (intake_snapshot->'profile'->>'household_income')::numeric decl, d.docinc,
  co.income_ceiling hl, co.per_capita_ceiling pl,
  (select f->>'status' from jsonb_array_elements(a.ai_verdict_snapshot) f where f->>'fact'='income' limit 1) ai
  from scholarship_applications a join scholarship_cohorts co on co.id=a.cohort_id left join doc d on d.application_id=a.id
  where a.officer_verdict->>'income' in ('pass','fail'))
-- any_over: route<>'str' and docinc>hl and docinc/sz>=pl
-- all_over: route<>'str' and (docinc>hl or docinc/sz>=pl)
-- var_over: all_over, or route='str' and decl>hl
-- wrong pass: ai in ('verified','review') and rev='fail'
```
(Full query text with the grouping sets is in the session; the numeric digits above are from those runs.)

## Corrections to my own text
- The harm-by-cohort sentence in section 2 is read from the per-cohort table (c1 +4 pass, c5 +1 pass, c3 0). The explanation attached to it is INFERRED and not verified per case.
- Figure A omits EPF and declared-informal fallbacks; if the real engine's figures differ, the over/undecided counts could shift by a few cases.

## Split plan (stopped well under 120k)
1. Re-run with the true engine figure per case by calling `income_per_capita` against a read-only DB in a worktree (needs a local read connection; no extraction): small, one agent.
2. Add the declared-vs-documented gap as an Unsure prompt and test on the 240: small.
3. Required Fail reason (already proposed).
