# Income Sprint 2, step 0: the tier table (APPROVED)

**Approval:** Approved by the owner on 2 Dec 2026 as proposed (incl. the 5 unsure rows); reviewer screen e33359bf approved; student phone screen pending.

Date: 2 Dec 2026. Built on `income-s1b` (`30c14194c`). Roadmap: `income_roadmap.md`, owner amendment point 6.
Nothing is built yet. The owner approves this table and the two Stitch screens below, then the build starts.

## Look at these first (the rows I am unsure about)

1. **`officer_<n>` (an officer's document request).** Proposed Important for every one. The other way: the
   tier follows the document type (an officer asking for a water bill would be Useful). Your call.
2. **`income_doc_stale` (the payslip on file is over 3 months old).** Proposed Useful: the old slip still shows the
   income level, which is what reviewers judge. Important if you want a current slip chased firmly.
3. **`father_pension_proof_missing` / `mother_pension_proof_missing`.** Proposed Important: the family said "yes, he
   draws a pension", and this is the only proof of that money. Useful if you see it as background (D4 = A: the
   amount is shown, not added to the income figure).
4. **`semester_result_missing` (a student already studying).** Proposed Important: it is the only current academic
   record. Useful if the SPM / higher results are enough for you.
5. **`school_leaving_cert_missing`.** Proposed Useful (it is a fall-back when the SPM slip is missing, and is
   optional today). Important if you want it chased firmly.

## Summary

- **53 rows**: **41 Important, 12 Useful.** Bills and EPF start as Useful, as the roadmap says.
- Every row can be declined ("I don't have this", Sprint 1b). The tier changes only the tone, the order and the
  fold. It never changes a verdict, a stage or a score.
- **Progress bar: Useful items do not count** (left out of both "done" and "total"), so an unanswered bill or EPF
  ask never lowers the bar.

## The two tones

| Tier | Where it shows | Tone | Pattern |
|---|---|---|---|
| **Important** | First, full colour, open | Firm | Title says what to upload. Body ends: "This helps your case a lot." |
| **Useful** | Below, muted, folded (shows a count) | Light | Title starts "Optional:" and ends "only if you have one". Body ends: "If you don't have one, that is fine." |

Group headings (en): **"Important: these help your case a lot"** and **"Useful: optional, only if you have one"**
(folded row: "{count} optional items"). Reviewer tag on the Outstanding panel: **"Useful"** (Important has no tag).

## The table

`{members}`, `{kind}` are filled in by the system as today. "Retired code" = no longer raised; an old open one can
still show, so it needs a tier.

### A. Assistant (Check 2) document asks: `DOC_SPECS` in `check2_specs.py`

| Code | What it is | Tier | Why | en wording (title / body) |
|---|---|---|---|---|
| `father_income_proof_missing` | Father works; no payslip on file | Important | The household income figure needs it | Upload your father's latest payslip / He is working, and his payslip shows us the household income. This helps your case a lot. |
| `mother_income_proof_missing` | Mother works; no payslip on file | Important | Same | Upload your mother's latest payslip / She is working, and her payslip shows us the household income. This helps your case a lot. |
| `guardian_income_proof_missing` | Guardian works; no payslip | Important | Same | Upload your guardian's latest payslip / Your guardian is working, and the payslip shows us the household income. This helps your case a lot. |
| `brother_income_proof_missing` | Elder brother works; no payslip | Important | Same; we count the whole household | Upload your elder brother's latest payslip / He is working, and we count the whole household's income. This helps your case a lot. |
| `sister_income_proof_missing` | Elder sister works; no payslip | Important | Same | Upload your elder sister's latest payslip / She is working, and we count the whole household's income. This helps your case a lot. |
| `father_pension_proof_missing` | Father draws a pension (family said yes) | Important (unsure 3) | Only proof of that money | Upload your father's pension statement / You told us he draws a pension or benefit. His latest statement helps your case a lot. |
| `mother_pension_proof_missing` | Mother draws a pension | Important (unsure 3) | Same | Upload your mother's pension statement / You told us she draws a pension or benefit. Her latest statement helps your case a lot. |
| `income_doc_stale` | Payslip on file is over 3 months old | Useful (unsure 2) | Old slip still shows the income level | Optional: a newer payslip, only if you have one / The one we have is over three months old. If you don't have a newer one, that is fine. |
| `recent_letter_needed` | Confirmation letter on file is too old | Important | Confirms the study place is still current | Upload your offer letter or a recent confirmation letter / The letter we have is too old. A recent one helps your case a lot. |
| `declared_income_evidence_missing` | Informal wage declared; no STR, no proof | Important | The only proof of that income | Upload one proof of the informal income / An employer letter, recent bank statements, or a penghulu or ketua kampung letter. This helps your case a lot. |
| `str_needs_recipient_ic` | STR name is close but not sure whose | Important | Settles whose STR it is | Upload the STR page with the IC number / The MySTR "Semakan Status" page shows whose STR it is. This helps your case a lot. |
| `father_ic_for_str_missing` | STR matches nobody; father's MyKad needed | Important | Links the STR to the family | Upload your father's MyKad / We need it to confirm the STR is your household's. This helps your case a lot. |
| `mother_ic_for_str_missing` | Same, mother | Important | Same | Upload your mother's MyKad / (same body) |
| `guardian_ic_for_str_missing` | Same, guardian | Important | Same | Upload your guardian's MyKad / (same body) |
| `brother_ic_for_str_missing` | Same, elder brother | Important | Same | Upload your elder brother's MyKad / (same body) |
| `sister_ic_for_str_missing` | Same, elder sister | Important | Same | Upload your elder sister's MyKad / (same body) |
| `father_ic_for_str_unreadable` | Father's MyKad on file but unreadable for the STR check | Important | Same | Upload a clearer photo of your father's MyKad / We could not read it well enough to check your STR. This helps your case a lot. |
| `mother_ic_for_str_unreadable` | Same, mother | Important | Same | (as above, mother) |
| `guardian_ic_for_str_unreadable` | Same, guardian | Important | Same | (as above, guardian) |
| `brother_ic_for_str_unreadable` | Same, elder brother | Important | Same | (as above, elder brother) |
| `sister_ic_for_str_unreadable` | Same, elder sister | Important | Same | (as above, elder sister) |
| `father_epf_missing` | Father has a payslip; no EPF | Useful | Payslip already shows the income | Optional: your father's EPF statement, only if you have one / It helps confirm his income. If he doesn't have one, that is fine. |
| `mother_epf_missing` | Same, mother | Useful | Same | Optional: your mother's EPF statement, only if you have one / (same body, her) |
| `guardian_epf_missing` | Same, guardian | Useful | Same | Optional: your guardian's EPF statement, only if you have one / (same body) |
| `brother_epf_missing` | Same, elder brother | Useful | Same | Optional: your elder brother's EPF statement, only if you have one / (same body) |
| `sister_epf_missing` | Same, elder sister | Useful | Same | Optional: your elder sister's EPF statement, only if you have one / (same body) |
| `unemployment_epf_missing` | Retired code: EPF for a member not working | Useful | Retired; low signal | Optional: their EPF statement, only if you have one / If they don't have one, that is fine. |
| `epf_statement_missing` | Retired code: a parent's EPF, no member named | Useful | Retired; low signal | Optional: your parent's EPF statement, only if you have one / If they don't have one, that is fine. |
| `school_leaving_cert_missing` | No SPM slip; school-leaving cert as fall-back | Useful (unsure 5) | Fall-back proof; optional today | Optional: your school-leaving certificate, only if you have one / Or a testimonial from your school. If you don't have one, that is fine. |
| `semester_result_missing` | Already studying; latest semester result | Important (unsure 4) | Only current academic record | Upload your latest semester result / It shows your current CGPA. This helps your case a lot. |
| `higher_results_requested` | Final STPM / Matric / Asasi / Diploma results owed | Important | A degree place rests on these results | Upload your final {kind} results / The official result with your name and CGPA. This helps your case a lot. |
| `higher_results_declare_requested` | Degree place, but only SPM results entered | Important | Same | Enter and upload your STPM, Matriculation, Asasi or Diploma results / Enter them on your results page, then upload the official result. This helps your case a lot. |
| `water_bill_recheck` | Water bill (re-ask) | Useful | Bills carry no income signal | Optional: a recent water bill, only if you have one / If you don't have one, that is fine. (today's wording kept) |
| `electricity_bill_recheck` | Electricity bill (re-ask) | Useful | Same | Optional: a recent electricity bill, only if you have one / If you don't have one, that is fine. (today's wording kept) |
| `utility_bill_missing` | Retired code: either bill | Useful | Retired; bills carry no signal | Optional: a recent water or electricity bill, only if you have one / If you don't have one, that is fine. |

### B. System re-asks of a Check 1 document: `CODE_TO_TICKET` in `resolution.py` (only the ones a student sees)

These chase a document Check 1 requires (it was missing, unreadable or out of date after Submit). They stay
Important: a gap here weighs on the verdict.

| Code | What it is | Tier | Why | en wording (title / body) |
|---|---|---|---|---|
| `ic_missing` | Student's MyKad not on file | Important | Identity | Upload your MyKad / Name and IC number clearly visible. This helps your case a lot. |
| `ic_unreadable` | Student's MyKad unreadable | Important | Identity | Upload a clearer photo of your MyKad / This helps your case a lot. |
| `results_slip_missing` | SPM / STPM slip not on file | Important | Academic | Upload your results slip / The full official slip. This helps your case a lot. |
| `results_slip_unreadable` | Slip unreadable | Important | Academic | Upload a clearer copy of your results slip / This helps your case a lot. |
| `higher_results_missing` | Higher results not on file | Important | Academic | Upload your STPM, Matriculation, Asasi or Diploma results / This helps your case a lot. |
| `higher_results_unreadable` | Higher results unreadable | Important | Academic | Upload a clearer copy of your results / This helps your case a lot. |
| `income_proof_missing` | STR route, no STR on file | Important | Income proof | Upload your STR document / It is the income proof for the STR route. This helps your case a lot. |
| `str_not_current` | STR does not show current payment | Important | Income proof (Sprint 9 revisits) | Upload a current MySTR "Semakan Status" screenshot / This helps your case a lot. |
| `earner_ic_missing` | Earner's MyKad not on file | Important | Links income papers to the family | Upload the MyKad for {members} / This helps your case a lot. |
| `earner_ic_unreadable` | Earner's MyKad unreadable | Important | Same | Upload a clearer MyKad photo for {members} / This helps your case a lot. |
| `birth_cert_missing` | Birth certificate not on file | Important | Links mother / father to student | Upload your birth certificate / This helps your case a lot. |
| `birth_cert_unreadable` | Birth certificate unreadable | Important | Same | Send your birth certificate again / All four corners, good light. This helps your case a lot. |
| `guardianship_letter_missing` | Guardianship letter not on file | Important | Links guardian to student | Upload your guardianship letter / This helps your case a lot. |
| `guardianship_letter_unreadable` | Guardianship letter unreadable | Important | Same | Send your guardianship letter again / This helps your case a lot. |
| `offer_letter_missing` | Offer letter not on file | Important | Confirms the place | Upload your offer letter / This helps your case a lot. |
| `offer_unreadable` | Offer letter unreadable | Important | Same | Upload a clearer copy of your offer letter / This helps your case a lot. |
| `offer_no_identity` | Offer letter shows no name / IC | Important | Same | Upload your personal offer letter / The one addressed to you. This helps your case a lot. |

### C. Officer requests

| Code | What it is | Tier | Why | en wording |
|---|---|---|---|---|
| `officer_<n>` (kind doc) | A reviewer asked for a document by hand | Important (unsure 1) | A person chose to ask | The officer's own words, plus "This helps your case a lot." |

## Not in scope (no tier needed now)

- **Check 1 required documents on the Documents step** (before Submit): they block Submit and are not on the
  Outstanding list. Unchanged.
- **System document tickets a student never sees** (`results_slip_name_mismatch`, `higher_results_name_mismatch`,
  `offer_name_mismatch`, `offer_not_official`, `birth_cert_not_genuine`, `guardianship_letter_not_genuine`):
  reviewer-only; they sort as Important with no tag.
- **Questions, not documents** (the 22 `CLARIFY_SPECS` asks, the confirm tickets, `pathway_confirm` /
  `pathway_undeclared`): they keep today's place in the main list. Note for later: the 5 bill questions
  (`utility_holder_unknown`, `utility_address_mismatch`, `high_utility_expense`, `_noincome`, `_str`) could move to
  Useful in a later sprint if you want; not proposed now.
- **Post-award tasks** (`bank_details_missing`, `vircle_setup_pending`): not Check 2 asks; unchanged.

## Stitch screens

Project: HalaTuju B40 Assistance, `10844973747787673276`.

- (a) Student Action Centre, phone width, two groups (Important first; Useful muted and folded with a count;
  "I don't have this" on every item). Sent twice (the cap); both calls timed out and the screen has not yet
  shown up in the project's screen list, which is lagging. Re-listed once more on 2 Dec 2026 after waiting:
  still NOT FOUND (the listing is stale; it also omits the approved reviewer screen e33359bf42bf43dab9e3bcb2fbe0cb67).
  Owner: find it in the Stitch UI as the newest phone-width screen in the project and paste its node-id link
  here (https://stitch.withgoogle.com/preview/10844973747787673276?node-id=<id>). Student UI code waits for
  this screen's visual yes.
- (b) Reviewer Outstanding panel with the "Useful" tag: screen `e33359bf42bf43dab9e3bcb2fbe0cb67`
  ("Outstanding (5 open) - HalaTuju Admin Reviewer Panel"),
  https://stitch.withgoogle.com/preview/10844973747787673276?node-id=e33359bf42bf43dab9e3bcb2fbe0cb67
