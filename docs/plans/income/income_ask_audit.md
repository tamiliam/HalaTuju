# Income ask audit: what we ask, how we ask it, and whether it fits the need (28 Nov 2026, read-only)

Live DB pbrrlyoyyiftckqvzvvo, SELECT only, counts/codes only. Code read at d507fe832 (origin/main) in the g_cos worktree.
Paths below are relative to the repo root. MEASURED = a query count. INFERRED = my reading of code or numbers.
No student or officer free text appears in this file; officer queries are shown as theme counts only.

## 0. The need (from the earlier reports, MEASURED there)

Reviewers judge the LEVEL of household income, not the quality of the paper.
- A clean payslip still fails 38%. Weak papers pass 82%. A genuine STR fails 5%.
- Strong signals: declared income >= RM3,500 (c3/c5); salary route with no STR claim; a formal earner.
- Utility bills carry no signal (utility codes fail 8-10%, close to the base rate).
- 54% of households have no payslip-type earner. Informal-only households fail only 8%.
- When an ask demands a document, families answer with the document only 27-37% of the time.
- The STR slot is re-uploaded most (54%).
- Informal and pension papers are pushed into the salary-slip slot, where 66% are judged suspect.
- Officers wrote their own income queries in 21% of applications.

Base income fail rate among decided apps: about 14% (33 of 240, MEASURED in income_replay.md).

---

## 1. Inventory, in the order a family meets the asks

### 1a. Apply / profile time
| # | Ask | Required? | Where | Notes |
|---|---|---|---|---|
| A1 | Household size | Required | halatuju-web/src/app/scholarship/apply/page.tsx:483 | Used for the per-person line |
| A2 | "Combined monthly household income (RM)" | Required | apply/page.tsx:488 | Tip says to include salaries, business, pensions and government aid. **The engine does not use this figure** (amounts.py:118-137 sums document amounts instead; INFERRED from code) |
| A3 | "My family receives STR" toggle | Optional | apply/page.tsx:498-499 | Self-claim |
| A4 | JKM toggle | Optional | apply/page.tsx:502-503 | Self-claim |
| A5 | Father / mother: name + coded profession | Required per parent | halatuju-web/src/components/FamilyRosterFields.tsx | Professions are grouped employed / informal / "Not working / other". "Retired" sits under "Not working / other" |
| A6 | Other members (brother / sister / guardian): role + occupation | Optional | FamilyRosterFields.tsx | **No name field**, so a later document cannot be name-matched to them |
| A7 | Unemployed panel: since when + reason (+ EPF nudge) | Shown for a non-working parent | FamilyRosterFields.tsx:49-73 | |
| A8 | "Anything else about your family..." | Optional free text | FamilyRosterFields.tsx | |
| — | Per-person income type or amount | **Not asked** | — | No pension / benefit field anywhere in the roster |

### 1b. Document slots (income wizard)
Wizard logic: halatuju-web/src/lib/incomeWizard.ts. Screen: halatuju-web/src/components/ScholarshipDocuments/IncomeWizard.tsx. English strings: halatuju-web/src/messages/en.json.

| # | Step / slot | Route | Required? | Exact English wording (en.json) | Where |
|---|---|---|---|---|---|
| D0 | Intro | both | — | "Tell us about your family's situation. The more you can share, the faster we can approve..." | IncomeWizard.tsx:389-391 |
| D1 | Q1 | both | Required | "Do you have an STR (Sumbangan Tunai Rahmah) document?" Yes leads to the STR route, No to the salary route | IncomeWizard.tsx:394-398 |
| D2 | STR route: pick one earner | STR | Required | (q2Str) | IncomeWizard.tsx:401-406 |
| D3 | STR document | STR | **Required** (red *) | help: "A MySTR app screenshot (Semakan Status or Dashboard) showing 'Lulus', or ... STR approval letter — with the recipient's name and IC number." | incomeWizard.ts:146-180 |
| D4 | Earner IC + relationship doc (BC for mother, guardianship letter for guardian) | both | **Required** | — | incomeWizard.ts:118-139, 146-180 |
| D5 | "More income documents": salary slip / EPF | STR | Optional, folded away | "Optional — a salary slip or EPF statement adds detail..." | IncomeWizard.tsx:431-492 |
| D6 | Salary route: "Select all household members who are currently working..." | salary | Required (at least one) | (q2Multi), with a tick check (#84) | IncomeWizard.tsx:408-423 |
| D7 | Per working member: three equal cards: payslip, EPF, or declared amount + letter | salary | **Required: any one of the three** | "Show it any one way — a payslip, an EPF (KWSP) statement, or (if paid in cash)..."; slip help: "A photo/PDF of your father's latest salary slip."; EPF help: "Optional — ... EPF (KWSP) statement."; cash card: "Paid in cash or works informally?" then "That's completely fine. Tell us roughly how much... and add one simple letter" "from your school, your ketua kampung or penghulu, or employer" | IncomeWizard.tsx:495-547; incomeWizard.ts:118-139 |
| D8 | Water bill, electricity bill | both | Optional; panel closed by default | "Optional — a recent electricity or water bill helps show your household situation." | IncomeWizard.tsx:552-578; incomeWizard.ts:146-180 |
| D9 | Done state | both | — | Folds to "Your income is documented" + "...nothing more is required." | IncomeWizard.tsx:583-595 |
| D10 | Footer | both | — | "Upload what you can — a reviewer will look at your situation personally." | en.json |

Submit-time blockers (halatuju_api/apps/scholarship/services/blockers.py:82-230):
- no route or no earner → `income_incomplete`;
- STR route → `str_missing` / `str_not_household` / `str_pending_our_read`, plus the earner's IC;
- salary route → `income_evidence_missing:<member>` for each ticked member (payslip / EPF / declared+letter / STR);
- a dispositive household STR settles income on either route (~line 165);
- only a COMPULSORY salary slip blocks on a person mismatch (397-402). EPF never blocks (403).

Members can only be father / mother / guardian / brother / sister (incomeWizard.ts). There is **no grandparent and no pension or benefit income type**. Doc types include "Salary slip", "STR document", "Income support document", "Bank statement". **There is no pension doc type.**

### 1c. Check 2 auto-queries (after submit)
Specs: halatuju_api/apps/scholarship/check2_queries.py (CLARIFY_SPECS 41-94, DOC_SPECS 100-143, `_CLARIFY_ORDER` 166-188, GOVERNED_BY 229-279, triggers in `_gap_sets` 292-419). Clarify asks are capped at 3 open (constants.py:37, org_config `max_clarify_open`); doc requests have **no cap**.

Volume (MEASURED): **2,602 income items across 421 apps, mean 6.2 per app (median 6, max 15)**. Other facts average 1.2-1.4 per app.

Counts are MEASURED (items, which equal apps per code). "Fail %" is the income fail rate among decided apps that got an ask in that family (MEASURED), against a base of about 14%.

| Code (family) | Kind | Trigger (file:line) | Targets | Student wording (title) | Items | Resolved / waived / open | With doc |
|---|---|---|---|---|---|---|---|
| water_bill_recheck | doc, optional | `_bill_needs_upload`: missing / address or amount unreadable / >6 months / undated (bill_followups.py:24-50, 74-90); check2_queries.py:410-414 | Every household without a usable bill | "Upload a clear, recent water bill (optional)" / "We couldn't use your water bill — it may be missing, more than three months old, or hard to read..." | 325 | 206 / 16 / 103 | 163 |
| electricity_bill_recheck | doc, optional | same | same | same, for electricity | 299 | 190 / 10 / 99 | 156 |
| utility_holder_unknown | clarify | utilities.py:268/281 | bill holder not matched | — | 181 | 172 resolved | — |
| utility_address_mismatch | clarify | utilities.py | bill address differs | — | 25 | — | — |
| high_utility_expense (+ _str) | clarify | followups.py:17-75 (`utility_reasonable` 'high') | high bill vs income | Quotes the RM amount against income | 22 + 20 | — | — |
| father / mother / sister / brother _epf_missing | doc, optional | epf_evidence.py:88+ (slip shows a KWSP line, no EPF) ∪ unemployment EPF members (check2_queries.py:391-394) | Employed members AND unemployed members | "Upload your father's EPF statement (optional)" / "...upload it alongside his payslip. It would help confirm his income." | 135 / 119 / 16 / 11 | father 78 / 11 / 46; mother 70 / 10 / 39 | father 34; mother 36 |
| unemployment_epf_missing | doc (deprecated) | — | unemployed | — | 13 | 11 waived | — |
| str_not_current (system) | doc | gaps.py:120-140 | STR route | "Confirm your STR is approved and being paid" (Semakan Status with Lulus + Maklumat Pembayaran tab) | 112 | 44 / 13 / **55** | **10** |
| str_claimed_no_doc | doc | — | STR toggle, no doc | — | 6 | — | — |
| income_doc_stale | doc | freshness.py:42-61 (every slip > ~3 months) | salary members | "Upload a recent salary slip" | 100 | 44 / 15 / 41 | 40 |
| father / mother / sister / brother _income_proof_missing | doc | occupation.py:21/30/95/102; check2_queries.py:377-379 (also fires for a **formal STR-recipient parent**) | working member with no proof | "Your father is working, but we don't have his income document yet... latest salary slip or EPF" | 58 / 38 / 26 / 17 | father 35 / 13 / —; sister 10 / — / 15 | father 23; mother 18; sister 9 |
| income_proof_missing | doc | STR route | STR route, extra proof | "...a salary slip or EPF statement won't replace it" | 9 | — | — |
| earner_ic_missing | doc | — | earner | — | 16 | — | — |
| informal_income_detail | clarify | informal.py:20/24/115; check2_queries.py:360-370 (no slip demand) | informal earners | "You have stated that your {members} does self-employed or informal work — {jobs}. Roughly how much...? Do they get a payslip, or contribute to EPF?" | 63 | 49 resolved | — |
| informal_work_detail | clarify | informal.py | informal earners | own account vs employer, average monthly earnings | 39 | — | — |
| pension_amount_unknown | clarify | pension.py:39/51/85 | "retired / unable to work" | "...Do they receive a pension or a regular benefit...? Roughly how much a month? If they do, we will ask for the statement" | 33 | 30 resolved | — |
| father / mother _pension_proof_missing | doc | check2_queries.py:108-112, 398-400 (only after a "yes") | pensioners | "Upload your father's pension statement" — **lands in the salary_slip slot** | 6 / 5 | — | 3 / 4 |
| declared_income_evidence_missing | doc | — | declared amount without a letter | any one of employer letter / bank statements / penghulu letter | 4 | — | — |
| household_roster_undercount | clarify | followups.py (gap >= 1) | roster smaller than size | — | 137 | 117 resolved | — |
| household_size_confirm | clarify | — | — | — | 101 | 69 / — / 32 | — |
| sibling_tertiary_funding | clarify | — | siblings in tertiary study | institution, funding, PTPTN, or earnings if working | 240 | 184 resolved | — |
| sibling_school_detail | clarify | — | school-age siblings | — | 178 | 153 resolved | — |
| other_scholarships_followup | clarify | followups.py | — | — | 97 | 70 resolved | — |
| deceased_parent_detail | clarify | — | deceased parent | — | 46 | — | — |
| unemployment_detail_unknown | clarify | — | non-working parent | — | 31 | — | — |

Asks grouped by family (MEASURED counts, % of 2,602 is arithmetic):
| Family | Items | % of all income items |
|---|---|---|
| Utility (rechecks 624 + holder/address 206 + high-bill 42) | **872** | **33.5%** |
| Siblings (tertiary 240 + school 178) | 418 | 16.1% |
| EPF (all members + deprecated) | 294 | 11.3% |
| Slip / income proof (proof_missing x4 + stale + STR-route proof) | 248 | 9.5% |
| Household size / roster | 238 | 9.1% |
| STR (not_current + claimed_no_doc) | 118 | 4.5% |
| Informal detail | 102 | 3.9% |
| Other scholarships | 97 | 3.7% |
| Parent status (deceased + unemployment) | 77 | 3.0% |
| Pension (amount + proof) | 44 | 1.7% |
| Earner IC + declared-letter | 20 | 0.8% |
| Small codes (each under 6), not split | about 74 | 2.8% |

Bill rechecks hit families who never sent a bill (MEASURED): electricity 268 of 299, water 287 of 325, **together 555 of 624 (89%) had no bill uploaded before the ask**. They still read "We couldn't use your water bill" under a title marked "(optional)".

Decline reason codes (MEASURED, codes only):
- water: no_water_bill 15, landlord_pays 8, other 8, lost_bill 5, shared_meter 2;
- electricity: landlord_pays 18, lost_bill 8, other 4, shared_meter 1;
- father EPF: cannot_get_now 16, no_epf_job 10, not_with_us 3, abroad 1, other 1;
- mother EPF: no_epf_job 14, cannot_get_now 8, not_with_us 3, other 3, abroad 1.

INFERRED: 26 bill declines say the landlord pays and 24 EPF declines say the job has no EPF. These asks reach families who cannot answer them.

### 1d. Officer free-form income queries (code `officer_N`)
168 items in total (MEASURED). Themes come from a keyword match on the prompt, first match wins; only counts are shown.

| Theme | Doc slot asked | Items | Apps | With doc | Open |
|---|---|---|---|---|---|
| STR / aid | str | **52** | **38** | 25 | 17 |
| Utility bill | electricity 18 / water 17 | 35 | 23 (13 + 15, with overlap) | 13 | 13 |
| EPF | epf | 32 | 24 | 18 | 8 |
| Salary slip | salary_slip | 26 | 20 | 14 | 7 |
| Parent status / whereabouts | birth_certificate 11 / parent_ic 9 | 20 | 16 | 11 | 6 |
| Pension | salary_slip (no pension slot) | 2 | 2 | 0 | 1 |
| Support letter | guardianship_letter | 1 | 1 | 1 | 0 |

All 168 officer items are doc requests. There are none for an income amount, informal work, siblings or a bank statement (MEASURED: 0 in those themes).

INFERRED: officers mostly re-ask the STR proof by hand (38 apps). On top of that come 112 automatic str_not_current asks (55 still open, 10 with a doc). The STR proof step is the one families most often get wrong, and the system's own wording does not fix it.

---

## 2. Judgement table

Signal: strong = it moves the fail rate a lot; some = a weak or engagement-only effect; none = close to the 14% base. "Doc→fail vs none→fail" is MEASURED for asks raised before the decision.

| Ask | Who gets it | Signal (number) | Cost to family | Emphasis today | Verdict |
|---|---|---|---|---|---|
| A2 declared household income | everyone | **Strong**: >= RM3,500 is the sharpest single signal (earlier report, MEASURED) | Low (one number) | **Low**: asked, then unused by the engine and not shown against the documents | **SHARPEN** (use it: show declared vs documented; flag a high declared figure) |
| A1 household size | everyone | Some (drives the per-person line) | Low | Right; but 238 follow-ups on size/roster | KEEP; SOFTEN the roster follow-ups |
| A3/A4 STR / JKM toggles | self-claim | **Strong** as a negative: "salary route with no STR claim" fails more (earlier report) | Low | Low | KEEP; use it as a signal |
| A5 parent profession | parents | **Strong**: "a formal earner" (earlier report) | Low | Collected, but only used to trigger asks | SHARPEN (feed it to the reviewer as a signal) |
| A6 other members (no name) | siblings / guardian | Some | Low | Too thin: no name, so no match | SHARPEN (add a name) |
| — per-person income type + amount | — | Would carry the level directly (INFERRED) | Low | **Missing** | **MISSING** |
| D1 Q1 STR yes/no | everyone | Strong (route) | Low | Right | KEEP |
| D3 STR document | STR route | **Strong**: genuine STR fails 5% (MEASURED) | Medium-high: 54% re-upload; 112 auto + 52 officer re-asks | **Too high in friction**: the hardest step to get right, and the most re-asked | SHARPEN (accept more forms; clearer example) |
| D4 earner IC + relationship doc | every earner | None on level (identity) | Medium | Right (identity needs it) | KEEP |
| D5 slip/EPF extras on STR route | STR route | None (STR settles income) | Low (optional) | Fine; but check2_queries.py:377-379 still demands a slip from a formal STR parent | SOFTEN (drop the slip demand when a genuine STR is on file) |
| D7 payslip | formal earners | Some: a clean slip still fails 38% | Medium | **Too much**: the slip slot is the default home for every paper; 66% of off-type papers there are suspect | SHARPEN (one recent slip, formal earners only) |
| D7 EPF card | formal earners | Some | Medium | Equal weight to the slip | KEEP as a fallback only |
| D7 declared amount + letter | informal earners | Some: informal-only households fail only 8% | Low-medium | Hidden as the third card ("Paid in cash...?") although 54% of households have no payslip earner | **SHARPEN** (make it a first-class path) |
| D8 water / electricity bills | everyone (optional) | **None** (utility codes 8-10%; doc-answered 9/96 fail vs 18/85 without; only engagement) | Medium (landlord pays, shared meter) | Light at upload; **heavy later** (872 follow-ups) | **DROP** from the means test, or keep as optional with no follow-ups |
| water / electricity_bill_recheck | 89% never sent a bill | None (content); some (engagement) | Medium | **Far too much**: 624 items, the largest family, labelled "(optional)", worded as if the bill were rejected | **DROP** for never-uploaded; SOFTEN wording otherwise |
| utility_holder_unknown / address_mismatch | bill uploaders | None (7% fail, MEASURED) | Low-medium | Too much: 206 items | DROP or fold into one optional question |
| high_utility_expense (+ _str) | high bill | None-some (10%, n=21) | Low | Small | SOFTEN (reviewer note, not an ask) |
| *_epf_missing | employed members with a KWSP line on the slip, and unemployed members | Some: doc 3/34 fail vs none 15/71 (engagement) | Medium; 24 "no EPF job" declines | Too much, and wrong for the unemployed ("alongside his payslip") | SHARPEN (employed only, and only when no slip amount is readable); fix the wording |
| income_doc_stale | slip > ~3 months | Some (16%, n=50) | Medium | Medium | SOFTEN (accept an older slip plus a one-line "still the same job") |
| *_income_proof_missing | working member without proof | Some (14%, n=59) | Medium | Right for formal earners; wrong for a genuine STR household | KEEP; skip when a genuine STR is on file |
| str_not_current | STR route | **Strong**: fails 5% (MEASURED, n=64) | High (two screenshots) | **Too much**: 55 of 112 still open, only 10 with a doc | SOFTEN / SHARPEN (one screenshot; accept the letter) |
| informal_income_detail / informal_work_detail | informal earners | Some (17%, n=48) | Low (words) | Right in form (words, no slip demand) | KEEP; merge into one ask |
| pension_amount_unknown | retired / unable to work | Some (6%, n=17) | Low | Right in form | KEEP; move to apply time |
| *_pension_proof_missing | pension "yes" | n=7, 0 fails | Medium | Lands in the salary-slip slot | **SHARPEN** (own slot) |
| sibling_tertiary_funding / sibling_school_detail | families with siblings | Some (13%, n=188) | Low-medium | **Too much**: 418 items, 16% of all asks | SOFTEN (one combined roster question at apply) |
| household_roster_undercount / size_confirm | size vs roster gap | Some (13%, n=126) | Low | Too much: 238 items | SOFTEN (prevent at apply with a live count) |
| other_scholarships_followup | — | Some (13%, n=48) | Low | Medium | KEEP (money relevance: double funding) |
| deceased_parent_detail / unemployment_detail_unknown | parent status | Some (11%, n=53) | Low | Medium | KEEP; move to apply time |
| Officer free-form | 21% of apps | Some: doc 2/47 fail vs none 9/32 | Medium | Fills the STR and EPF gaps by hand | Reduce by fixing STR and EPF, not by capping officers |
| Fail reason on an income Fail | reviewers | — | — | **Missing**: no required reason | **MISSING** |

---

## 3. GAPS (asks we need but do not make, or make in the wrong place)

1. **No per-person income type or amount.** The roster gives a profession code but no "how is this person paid / roughly how much". The level the reviewer judges is never asked per person (code: FamilyRosterFields.tsx, no field; INFERRED).
2. **No pension or benefit path.** There is no pension doc type; pension proof is stored in the salary_slip slot (check2_queries.py:108-112, "no new doc type/migration"). "Retired" sits under "Not working / other". Pension, PERKESO and welfare income have nowhere honest to go, which is part of why off-type papers in the slip slot are judged suspect (66%, MEASURED earlier).
3. **The declared household income is collected but unused.** The engine sums document amounts (amounts.py:118-137) and never compares them with the declared figure at apply/page.tsx:488. Yet declared >= RM3,500 is the strongest signal (MEASURED earlier).
4. **No required reason on an income Fail.** So the system cannot learn what the reviewer saw (INFERRED from code; flagged in earlier reports).
5. **Siblings and guardians have no name**, so a sibling's slip or IC cannot be matched (FamilyRosterFields.tsx).
6. **Members are limited to father / mother / guardian / brother / sister.** There is no grandparent or other earner (incomeWizard.ts), though grandparents and other relatives appear in multi-generation households (INFERRED).
7. **The STR proof has one narrow form.** The help text wants a Semakan Status screenshot showing Lulus. str_not_current then wants a second tab. Officers re-ask STR by hand in 38 apps (MEASURED), and STR re-uploads are the highest (54%).
8. **"Who supports the household" is not asked when nobody works.** The no-earner household gets an EPF ask (wrong) and an unemployment detail ask, but not the question that matters: what money comes in, from whom, and how much (INFERRED).

## 4. EXCESS (asks that cost families effort and carry little or no signal)

1. **Utility follow-ups: 872 items, 33.5% of all income asks** (MEASURED). Bill content carries no signal. 555 of the 624 rechecks (89%) went to families who never uploaded a bill, in an ask titled "(optional)" whose body says "We couldn't use your water bill". Holder and address checks add 206 more items, at a 7% fail rate.
2. **Sibling detail: 418 items (16%).** Useful for household context but heavy as two separate clarify streams (MEASURED counts; fail 13%, near the base).
3. **Household size / roster confirmations: 238 items (9%).** Most could be prevented at apply with a live count against the roster (INFERRED).
4. **EPF asks to people who cannot comply:** 294 items; 24 decline as "no EPF job" and 24 as "cannot get now" (MEASURED). The unemployed get "upload it alongside his payslip" (wording, en.json).
5. **A slip demand from a formal earner in a genuine STR household** (check2_queries.py:377-379), although a genuine STR settles income on either route (blockers.py ~165; verdict_engine.py:295).
6. **str_not_current as a second STR hurdle:** 112 asks, 55 open, 10 answered with a doc (MEASURED), on the group that fails least (5%).
7. **Volume overall:** 6.2 income asks per app against 1.2-1.4 for other facts (MEASURED). The clarify cap of 3 does not limit doc requests, so bills and EPF pile up uncapped.

## 5. EMPHASIS

Too much emphasis:
- **Paper quality over level.** The wizard and Check 2 chase a better slip, a fresher slip, an EPF and a bill. The reviewer judges how much the household has. A clean slip still fails 38%.
- **The salary slip as the default slot.** Every route that is not STR leads to "payslip first" (three cards, payslip first). Informal, pension and benefit papers end up there and look suspect.
- **Bills.** Light at upload (optional, folded away), then the single biggest follow-up stream. Admin config says "Helps confirm where the family lives"; the student-facing "why" says "to confirm where your family lives". Neither is an income question.
- **STR proof format.** Two screenshots for the group that fails 5%.

Too little emphasis:
- **The declared household income** (strongest signal, unused).
- **The informal path.** It is the third card, behind "Paid in cash or works informally?", although 54% of households have no payslip-type earner and informal-only households fail only 8%.
- **Earner type** (formal vs informal vs pension vs none). It is collected as a profession code but never shown to the reviewer as a level signal.
- **The reason for a Fail.**

The Outstanding list (Check 2 action centre):
- Every item uses the same card style. Optional asks (bills, EPF, both marked "(optional)" only in the title) sit beside asks that block a decision (INFERRED from the shared item rendering; not checked screen by screen).
- With a mean of 6.2 income items and up to 15, a family cannot tell which one or two items matter. The clarify order puts utility asks last (`_CLARIFY_ORDER`, check2_queries.py:166-188), but doc requests are uncapped and unordered against clarifies, so bill and EPF doc asks still crowd the list (INFERRED from code).
- Fail rate is higher when an ask is left unanswered (bills 18/85 vs 9/96; EPF 15/71 vs 3/34; MEASURED). That is an engagement signal, not a content signal. An optional ask that families cannot meet (landlord pays, no EPF job) pushes honest families into the "did not answer" group (INFERRED).
- Wording that misleads: EPF "Why we ask: to see your parent's savings record" (the real purpose is to confirm income); "alongside his payslip" sent to unemployed members; "We couldn't use your water bill" sent to families who sent none.

---

## 6. Household types: ideal ask set vs today

The shares are INFERRED from the earlier reports (54% with no payslip earner); exact type counts per household were not re-measured here.

| Household type | Today (what they meet) | Ideal ask set | Change |
|---|---|---|---|
| **Formal earner** (payslip / EPF) | Size + declared income; IC; any one of payslip / EPF / declared; then Check 2: stale slip (100), EPF when the slip shows KWSP (up to 294), bill rechecks, holder/address, siblings, roster | Size + declared income; per-person type = employer + rough amount; IC; **one recent payslip** (EPF only when no slip exists); show declared vs slip to the reviewer | Fewer asks; the level made visible |
| **Informal / self-employed / daily** | Third card "Paid in cash...?"; amount + one letter; informal_income_detail (63) + informal_work_detail (39); slip slot often misused; bill rechecks | Per-person type = self / daily + rough amount at apply; one letter (penghulu / ketua kampung / employer) OR a bank statement; no slip or EPF ask | Promote to a first-class path; merge the two informal asks into one |
| **Pension / benefit** (pension, PERKESO, JKM, other aid) | Must say "retired" under "Not working / other"; pension_amount_unknown (33); pension proof (11) goes into the **salary_slip** slot | Per-person type = pension / benefit + amount at apply; **own pension / benefit slot** (pension slip, PERKESO letter, JKM letter) | New type and slot (needs a migration) |
| **No earner** | Unemployed panel; unemployment_detail_unknown (31); EPF ask with "alongside his payslip"; bills; possibly deceased_parent_detail (46) | "Who supports the household and roughly how much a month?"; one support letter or aid document if any; no EPF ask | Replace the EPF ask with a support question |
| **STR holder** | STR doc + earner IC + relationship doc; optional slip / EPF; str_not_current (112, 55 open); officer STR re-asks (38 apps); slip demand for a formal STR parent (377-379); bills | One STR proof in any accepted form (app screenshot, letter or payment record); earner IC; **no further income asks** when the STR is genuine; reviewer sees declared income | Fewer asks; clearer proof; skip slip demands |

---

## 7. Recommended ask set (PROPOSAL for the owner, not decided)

Changes are grouped by what they touch. **[ELIG/MONEY]** = it changes who passes, what counts as proof, a threshold or the STR shortcut. It needs the owner's sign-off, an adversarial review before the push, and the owner's phone check before going live (CLAUDE.md rule; feedback_adversarial_review_before_ship.md).

**A. Wording and emphasis only (no eligibility change)**
1. Bill rechecks: do not raise one when no bill was ever uploaded. Otherwise say "Optional — only if you have one" and drop "We couldn't use your..." for a missing bill. *(This changes who gets an ask, not who passes. Check that no gate counts an open recheck.)*
2. EPF wording: "to confirm your parent's income", not "savings record"; never "alongside his payslip" for an unemployed member; send no EPF ask to an unemployed member.
3. The Outstanding list: split "Needed for a decision" from "Optional — helps us" and show the optional group folded away.
4. The informal path: make "Paid in cash / own business / daily work" a visible equal choice, not the third card behind a question.
5. Merge informal_income_detail + informal_work_detail; merge sibling_tertiary_funding + sibling_school_detail into one roster question.

**B. New fields and slots (schema; no rule change on their own)**
6. A per-person income type (employer / self or daily / pension or benefit / none) and a rough monthly amount in the roster, plus a name for siblings and guardians and a "grandparent / other relative" member.
7. A pension / benefit doc type and slot, so pension, PERKESO and JKM papers stop going into the salary slip slot (needs a migration and a `MODEL_VERSION` bump if doc recognition changes; feedback_doc_recognition_versioning.md).
8. A required reason code on an income Fail (reviewer side).

**C. [ELIG/MONEY] — owner sign-off, adversarial review, phone check**
9. Show the reviewer declared vs documented income, and flag "declared >= about RM3,500" (c3/c5) or "documented well under declared" as **Unsure / look harder**, not as a hard Over. (This affects the verdict path, even as a prompt.)
10. Drop bills from the means test entirely (they would no longer count as proof of anything for income). Today they are optional, but rechecks and holder checks feed Check 2 status.
11. Widen what counts as STR proof (the approval letter or a payment record alone), and stop str_not_current as a second hurdle when a genuine STR is on file. **This changes what counts as proof and touches the STR shortcut.**
12. Skip the slip demand for a formal earner in a genuine STR household (check2_queries.py:377-379). **This touches the STR shortcut.**
13. Use earner type and "salary route with no STR claim" as reviewer-visible signals. Any use as an automatic gate would be an eligibility change.
14. Any switch of the income rule from 'any' to 'all' lines (see income_replay.md: +2 wrong passes caught, +5 reviewer-pass families flagged). Recommended only as an Unsure prompt.

Suggested order (INFERRED): A1-A3 first (cheap, no eligibility risk, cuts about a third of all income asks), then B6-B8 (they give the data for C), then C9 and C11 behind the owner's review.

---

## 8. What is MEASURED vs INFERRED (summary)
- MEASURED: all item counts, resolved / waived / open / with-doc counts, the bill "no prior upload" counts, decline reason codes, fail rates by ask family, officer theme counts, and the 6.2 mean.
- From earlier reports (MEASURED there): 38% / 82% / 5%, RM3,500 signal, 54% no payslip earner, 8% informal fail, 27-37% doc answer rate, 54% STR re-upload, 66% suspect in the slip slot, 21% officer queries.
- INFERRED: every "too much / too little" judgement, the household-type ideal sets, the reading that non-response (not content) explains the bill and EPF fail gaps, and how the Outstanding list looks on screen.

## 9. Split plan (stopped well under 120k)
1. **Measure fail rate by household type** (roster profession codes → formal / informal / pension / none / STR), so section 6 has its own numbers. Small; one Haiku agent; SELECT only.
2. **Check the Outstanding list on screen** (required vs optional styling, order) on a staging account. Small; Playwright, no live student data.
3. **Check whether any gate or status counts an open bill recheck or EPF ask** before change A1 / C10. Small code read (check2_confirms.py:77-84, anomaly_engine.py:324/333, verdict_engine.py).
4. **Design note for B6-B8** (roster income type, pension slot, Fail reason), with a Stitch screen first (UI rule). Medium; sprint-sized.
