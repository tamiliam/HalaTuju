# Student FAQ: the roadmap (owner yes 16 Dec 2026)

**Status: approved by the owner, 16 December 2026.** The questions in section 14 are answered in FAQ-00a, with the slot cards (Gopal GOP-00). Build starts after v3.2.0, scheduled by the HalaTuju lead. Nothing is built. No AI calls, test runs or database queries were made to write it.
Workflow followed: `Settings/_workflows/implementation-planning.md`.
Owner ruling it rests on: `docs/decisions.md`, 16 Dec 2026, "2A": the slot cards come first (Gopal 2.0, GOP-00), and the FAQ is written from them. The FAQ and Gopal share ONE source and never disagree.
Parent plan: `docs/plans/2026-12-15-gopal-2-roadmap.md` (slot-card format in its section 5, draft cards in its Appendix B).
Project rules read: `halatuju_api/CLAUDE.md` (there is no CLAUDE.md at the repo root or in `halatuju-web/`).

**The owner approves (1) the question list, then (2) the answers stage by stage, then (3) the Claude Design prototype. Nothing is coded before the prototype is approved.**

---

## Sprint IDs (standard of 17 Dec 2026)

Sprint IDs follow the Sprint naming standard (`Settings/_workflows/implementation-planning.md`). Plan code: `FAQ`. FAQ-00a and FAQ-00b are owner and design steps with no code; FAQ-01 to FAQ-08 are the 8 build sprints.

### Status

| ID | Goal | Status | Commit |
|---|---|---|---|
| FAQ-00a | The approved question list (owner step, no code) | planned |  |
| FAQ-00b | Claude Design prototype (owner step, no code) | planned |  |
| FAQ-01 | The facts endpoint | planned |  |
| FAQ-02 | The web consumes the slot-cards route | planned |  |
| FAQ-03 | Page shell, content loader, guards, stages 1 to 3 (en) | planned |  |
| FAQ-04 | Stages 4 to 6 (en) and the Documents section from the cards | planned |  |
| FAQ-05 | Stages 7 to 12 (en) | planned |  |
| FAQ-06 | Malay | planned |  |
| FAQ-07 | Tamil, by hand | planned |  |
| FAQ-08 | Links in, the landing swap, and close | planned |  |

### Old to new names

Records written before 17 Dec 2026 (decisions.md, technical-debt.md, CHANGELOG) use the old names.

| New ID | Old name |
|---|---|
| FAQ-00a | F0 |
| FAQ-00b | F1 |
| FAQ-01 | F2a |
| FAQ-02 | F2b |
| FAQ-03 | F3 |
| FAQ-04 | F4 |
| FAQ-05 | F5 |
| FAQ-06 | F6 |
| FAQ-07 | F7 |
| FAQ-08 | F8 |

## 1. Why, and what it is

Today a student has only a 9-question list on the landing page. They have no help for the rest of the life cycle: consent, what "Almost there" means, what happens after submit, the interview, the award, the agreement, results each semester.

The student FAQ is **one page, in three languages (en, ms, ta), that follows the student from "Can I apply?" to "I have finished my studies"**. "Uploading documents" is one section. It is not a second Gopal. Gopal stays the coach on one upload; the FAQ is the reference.

## 2. Fixed rules

| Rule | What it means |
|---|---|
| One source for documents | The Documents section is **read from the slot-card JSON** (`halatuju_api/apps/scholarship/gopal/cards/<card_id>.json`). No card text is copied into FAQ files. |
| No number typed into text | Anything that depends on an organisation setting, an intake round or the cohort criteria is a `{placeholder}` filled from the server (section 6). A test fails on a bare number in an answer. |
| Honest only | The FAQ never explains how a page is checked for being genuine (same line as Gopal; the FAQ test imports GOP-01's shared banned-word list). It only tells students what to upload and why. |
| No student data | Text is the same for everyone. No name, IC, amount, status or date of a person is ever in it. |
| British English, they/them | Plain, short sentences. Malay uses "anda". |
| Tamil by hand | Never machine-translated. Follows `tamil-style-guide.md` (memory). Offer letter = நுழைவுக் கடிதம். |
| Code decides | The FAQ describes what the code does. It never promises an outcome ("you will get the bursary"). |
| Delete replaced code | The landing's `scholarship.landing.faq` keys are removed once the new source feeds the landing (FAQ-08). |

## 3. Order and the freeze

**Hard dependency:** the FAQ needs Gopal GOP-01 and GOP-02 to land first for these card fields: `faq_id`, `purpose`, `must_show`, `actions`, `samples` and `version`. Until GOP-01 and GOP-02 merge, the Documents section shows only the generic entry.

- **Depends on Gopal 2.0 GOP-00** (cards approved) and, for the Documents section, **GOP-01 and GOP-02 onward** (the card files only exist once GOP-01 and GOP-02 build `gopal/cards/`).
- **Freeze until v3.2.0 (about 21 Dec 2026):** nothing ships before then. FAQ-00a and FAQ-00b are owner words and a design prototype, no code. OWNER: confirm they may run during the freeze (recommend yes).
- The Documents section lists whatever cards are approved. Adding a card later (GOP-03, GOP-04, GOP-05, GOP-06) needs **no FAQ code change**, only the card's `faq_id`.
- Sprints FAQ-01 onward start after v3.2.0; FAQ-02 waits for GOP-01 and GOP-02 to merge.

---

## 4. The question outline, stage by stage

Legend. **[S]** depends on an organisation setting (`org_config`, from `apps/courses/org_config_registry.py`, or `apps/scholarship/constants.py`). **[R]** depends on the intake round (`models/programmes.py` `ScholarshipCohort`, `intake_round.round_state`). **[C]** depends on the cohort criteria (`criteria.py` tree, stored per intake). **[CARD]** read from the slot card. **[STALE?]** the landing copy may be out of date. Paths are under `halatuju_api/apps/scholarship/` unless they start with `halatuju-web/`.

**Any answer marked [S], [R] or [C] must be filled from the facts endpoint (FAQ-01), never typed.**

### Stage 1. Eligibility ("Can I apply?")

| # | Question | True answer lives in | Flags |
|---|---|---|---|
| 1.1 | Who can apply? | `criteria.py` tree of the open cohort, read through `criteria_read.py`; landing `scholarship.landing.req` | [C] [STALE?] The landing hard-codes RM5,860, "5 A's in SPM", "PNGK 3.0". The real values are per intake. |
| 1.2 | What counts as household income? | `income_engine/` (amounts, evidence rules); `docs/domain-rules.md` | [C] The ceiling and any per-person line come from the tree. |
| 1.3 | Which courses and institutions count? | `catalogue_levels.py`, `shortlisting.evaluate` (IPTS disqualifier, D5 public-diploma gate) | Landing q6, q7. Public institutions only. |
| 1.4 | What if I am close but not exact? | Owner's wording; `landing.req.closeNote` | [STALE?] "Our bar is a little more generous" is a standing claim typed on the page. OWNER Q18. |
| 1.5 | Do I need a place at a course already? | Apply form: "offer received?" yes/no (`scholarship.apply.*`) | Not yet = can still apply; funded once an offer arrives. |
| 1.6 | Is this a loan? Is it guaranteed? | Landing q2, q3 (keep wording) | Static. |
| 1.7 | Can I apply twice, or after I was closed? | `services/apply_gate.py` (one at a time; an expired one never blocks) | [R] |
| 1.8 | Is there a deadline? When is the next round? | `ScholarshipCohort.opens_on/closes_on` (stated, descriptive only), `intake_round.round_state` | [R] [STALE?] The landing says "No fixed deadline". The code has four round states (draft, open, closed, finished) and a stated `closes_on`. A closed round lets those already started finish; a finished round refuses a late submit. |
| 1.9 | Does it cost anything? How long does applying take? | Landing q9 | Static ("5 to 10 minutes" is the owner's claim; keep it a plain word, not a setting). |

### Stage 2. Applying

| # | Question | Lives in | Flags |
|---|---|---|---|
| 2.1 | How do I start? Why Google sign-in? | `src/app/scholarship/apply/page.tsx` | Static. |
| 2.2 | I used HalaTuju before. Do I retype everything? | Landing q1; profile prefill | Static. |
| 2.3 | What do I need before I start (results, income, household)? | Apply form field list (to read in FAQ-03, survey gap) | Static. |
| 2.4 | I have not got my offer yet. Can I apply? | Apply form | Static. |
| 2.5 | What is the "gift" or programme chooser? | `scholarship.apply.*` gift chooser, `models/programmes.py` | [R] only if more than one programme is open. |
| 2.6 | What is the referral question for? | Apply form referral | Static. |
| 2.7 | Can I save and finish later? | `page.draft.test.tsx` shows a draft exists | Verify in FAQ-03. |
| 2.8 | What do I hear after I apply, and how soon? | `student_email_catalogue.py` (`submission_received` is env-gated, default off), landing step 2 | [S] [STALE?] Landing says "same-day acknowledgement" and "shortlisting aim 48 hours". The same-day email is env-gated and OFF by default. Do not promise it. Shortlist delay is `shortlist_email_delay_minutes` and `not_shortlisted_email_delay_hours` (org settings). |

### Stage 3. Consent

| # | Question | Lives in | Flags |
|---|---|---|---|
| 3.1 | Who sees my details? | Landing q4; `scholarship.consent.*`; sponsors never see IC, contact or address | Static. Keep identical to the consent screen. |
| 3.2 | What is the anonymised summary? | `scholarship.consent.*` | Static. |
| 3.3 | I am under 18. What does my parent or guardian do? | Consent flow; guardian name, NRIC, relationship; `parent_ic`, `guardianship_letter` | Links to the Documents section. |
| 3.4 | Can I take my consent back? | Consent flow (verify in FAQ-03) | Verify; do not answer from memory. |
| 3.5 | "Our ID check is down" (`ic_service_down`). What do I do? | `services/income_gate.py` and the identity gate: our fault, never the student's | Say: wait, nothing is wrong with your file. |

### Stage 4. Documents and Check 1

| # | Question | Lives in | Flags |
|---|---|---|---|
| 4.1 | What are the four checks (Identity, Academic, Pathway, Income)? | `fact_bands.py` | Static. |
| 4.2 | What do the colours mean (green, amber, red, grey)? | `doc_chips.py` (`CHIP_*`), key doc `halatuju_api/docs/card-points-system.html` | Static. Words, not points or bands. |
| 4.3 | When do I upload, and what happens if I am not shortlisted? | `shortlisting.py`, banner `banner.shortlistedTitle` | [C] |
| 4.4 | Why was my document not accepted? What do I do? | `doc_chips.py` `student_action` (none, reupload, fix_entry, add_doc, we_check) | Static, then per-slot [CARD]. |
| 4.5 | Which documents, and what must each one show? | **Generated: one entry per approved slot card.** `purpose`, speakable `must_show`, `actions`, `samples` | [CARD] See section 7. |
| 4.6 | Income: which proof is enough? | Owner 13 Dec 2026 (`decisions.md`): any ONE of the three options per earner; STR is preferred; `income_support_doc` = one of employer letter, bank statements, penghulu letter | [CARD] Must agree with the STR card (GOP-03) and income cluster card (GOP-04). |
| 4.7 | My STR says "Lulus". Why does it still ask for more? | STR card `no_payment_dates` | [CARD] Wait for GOP-03. |
| 4.8 | My IC photo was refused. | IC card (`back_side`, `unclear`, `number_misread`) | [CARD] |
| 4.9 | How big may a file be? How many may I upload? Which formats? | `org_config`: `max_doc_size_mb`, `max_docs_per_application`, `max_other_docs`; keys `docs.file_too_large`, `doc_limit_reached`, `unsupportedFormat` | [S] |
| 4.10 | What does Gopal do? Can I trust its advice? | Parent plan section 3 (role charter) | Static. Gopal helps you pick the right page; it does not decide. |
| 4.11 | Will you check that my documents are real? | Owner-supplied wording (OWNER Q14). Suggested: "Your documents are checked by people. Please upload only your own, unchanged pages." | Static. Say nothing about how. **No promise of an outcome:** the code sends a suspect page to a reviewer; it does not fail the application by itself. |
| 4.12 | Can I submit if a document is still amber or grey? | `services/document_gate.py`, `services/income_gate.py` | **Contradiction to settle (see section 10):** a red Income card blocks submit; a red chip alone does not; a page still being read never blocks. Read the gates in FAQ-03 before writing. |

### Stage 5. Details, the Action Centre and Check 2

| # | Question | Lives in | Flags |
|---|---|---|---|
| 5.1 | What is the Action Centre and "Almost there"? | `src/components/ActionCentre.tsx`, `actionCentre.*` | Static. |
| 5.2 | Why am I asked questions about my family? | `check2_queries.py` topics (parent status, informal income, pension, unemployment, deceased parent, household undercount, other scholarships, course, siblings, SPM year, reporting date, device, transport, utilities) | Static. Never answer a personal case. |
| 5.3 | How many questions can I be asked? | `constants.MAX_CLARIFY` (3), org `max_clarify_open` | [S] |
| 5.4 | How long do I have to answer? When is the reminder? | org `query_answer_days` (default 5), `query_reminder_lead_days` (2) | [S] |
| 5.5 | The question email came a bit late. Why? | `query_email_delay_hours` (org setting; platform default 2) | [S] OWNER Q8: do we publish hold times? Recommend no. |
| 5.6 | Why does my case wait before a reviewer sees it? | Cool-off rule (`decisions.md`, line about 38): waits while questions are open, reviewer-asked items or required uploads; optional uploads do not hold; the answer-time limit stays | Say it plainly; no number typed. |
| 5.7 | What is "optional upload" vs "required"? | Action Centre item kinds (upload, answer, confirm), `relevanceNudge` | Static. |
| 5.8 | What if I do not answer in time? | `REMINDER_THRESHOLDS_DAYS`, `FINAL_REMINDER_GRACE_DAYS`, expired status, email `application_expired` | [S] reminder days and grace come from org settings. |
| 5.9 | I am shortlisted but not complete. What reminders will I get? | `constants.py` ladder; org settings | [S] |

### Stage 6. Submit and lock

| # | Question | Lives in | Flags |
|---|---|---|---|
| 6.1 | What does "Review and submit" check? | `summary.*`; gates | Link to 4.12. |
| 6.2 | Can I change things after I submit? What is the lock? | `after_lock_read.py`, `refile_lock.py`, `open_asks.py` (survey gap: READ these) | Read in FAQ-03. |
| 6.3 | What does "Awaiting review" mean? | `student_status.py`; `nextSteps.confirmedIntro` | Static. |
| 6.4 | I can still add a document if I am asked. How? | `nextSteps.confirmedIntro` | Static. |
| 6.5 | How long will it take? | Parent landing "up to two months"; org `review_sla_days` | [S] [STALE?] Staff SLA is an internal number. OWNER Q8. |

### Stage 7. Review and interview

| # | Question | Lives in | Flags |
|---|---|---|---|
| 7.1 | What are the statuses I will see? | `student_status.py` (recommended is shown as interviewed; some stages masked) | Static. Never reveal masked stages. |
| 7.2 | How is the interview arranged? | `components/InterviewBookingPanel.tsx`, `scheduling.py` | Static. |
| 7.3 | How long is it, in which language, who may join? | org `interview_duration_min`; interview language en, ms or ta (`landing.req.item5`); under 18 with a parent or guardian | [S] |
| 7.4 | Which times can I choose? How much notice? | org `interview_window_start_min`, `interview_window_end_min`, `interview_slot_step_min`, `interview_min_lead_hours`, `interview_reschedule_cutoff_hours` | [S] (survey: 08:00 to 21:30, 30-minute steps, 24 hours; reviewer reschedule as little as 2 hours) |
| 7.5 | I cannot make any of the times. | Panel: ask for other times; reschedule | Static. |
| 7.6 | What reminders will I get (email, WhatsApp)? | `student_email_catalogue.py`, `whatsapp.py`, `send_interview_reminders.py` | Static. WhatsApp uses approved templates only. |
| 7.7 | What do I need for the call (camera, quiet place)? | `scholarship.interview.*` (verify) | Static. |

### Stage 8. Decision

| # | Question | Lives in | Flags |
|---|---|---|---|
| 8.1 | When will I hear the result, and how? | `student_status.py`, `student_email_catalogue.py` | Say "by email and on your page". |
| 8.2 | What if the answer is no? | Email `declined` (bucket-specific); terminal states rejected, withdrawn, closed | Static; kind wording. |
| 8.3 | Why can my page show an earlier stage for a few days? | `DECLINE_COOLOFF_DAYS`, org `decline_hold_days`, `qc_decline_hold_hours` | [S] OWNER Q8: do not publish; recommend a general sentence only. |
| 8.4 | Can I ask why, or appeal? | Not read yet | OWNER Q20: does an appeal path exist? Do not invent. |
| 8.5 | Can I apply again next round? | `services/apply_gate.py` | [R] |
| 8.6 | I want to withdraw. | Status `withdrawn` (verify the student action) | Verify. |

### Stage 9. Award and the agreement

| # | Question | Lives in | Flags |
|---|---|---|---|
| 9.1 | I have an award offer. What now? | `/scholarship/award`, `award.confirmed.*` | Static. |
| 9.2 | Who is my sponsor? | `award.confirmed.*`: sponsor stays private | Static. |
| 9.3 | By when must I accept? Can I come back? | org `award_confirm_hold_days`; accept-by date on the offer | [S] [R] Date is per award; show "the date on your offer". |
| 9.4 | Who holds the money? | `award.confirmed.*`: an independent trust foundation (landing: "currently being established") | [STALE?] Check the wording is still true at release. |
| 9.5 | Under 18: who accepts? | Guardian accepts | Static. |
| 9.6 | What is the bursary agreement? Who signs? | `award.bursary.*`, `signing_window.py`, `agreement_guard.py`: three parties, student signs, guardian signs as guarantor on the same device, phone PIN | Static. |
| 9.7 | How long do I have to sign? | org `sign_accept_deadline_days`, `sign_reminder_days` | [S] |
| 9.8 | What are the bank details and Vircle eWallet tasks? | `components/scholarship/PostAwardTasks.tsx`, email `vircle_setup` | Static. Bank statement upload is its own [CARD] entry (GOP-05, a money slot). |
| 9.9 | The offer was withdrawn. What does that mean? | `award_withdrawal.py`, email `award_withdrawn` | Static; kind wording. |

### Stage 10. Payments

**Survey gap: `payments.py`, `disbursement.py`, `default_schedule.py` were NOT read.** FAQ-05 must read them first.

| # | Question | Lives in | Flags |
|---|---|---|---|
| 10.1 | What does the bursary cover? | `default_schedule.py`, programme settings | [S] OWNER Q19: amounts public or not. |
| 10.2 | When is money paid, and to where? | `disbursement.py`, `payments.py` | [S] |
| 10.3 | What does "next payment on hold" mean? | `maintenance_substate` message in `/scholarship/in-programme` | Static. |
| 10.4 | How do I record what I spent? | `/scholarship/bursary` Spend tab: shop name and amount, never items | Static. |
| 10.5 | I have not received a payment. | Contact route (`supportEmail`) | Static; link only. |

### Stage 11. In the programme

| # | Question | Lives in | Flags |
|---|---|---|---|
| 11.1 | What must I send each semester? | `/scholarship/in-programme`, `inProgramme.*`: semester label and CGPA 0.00 to 4.00; final semester tick means Graduated | Static. |
| 11.2 | When are results due? | org `results_due_days_after_term`; emails `results_due`, `results_overdue`, `result_queried` (`MAINTENANCE_REMINDERS_ENABLED`) | [S] Overdue grace and reminder days are NOT published by default (OWNER Q13). |
| 11.3 | What CGPA must I keep? | org `maintenance_min_cgpa` only | [S] Never typed. The failing line (`maintenance_failing_cgpa`) is NOT published by default (OWNER Q13). |
| 11.4 | What do "On track", "Needs attention" mean? | `maintenance_substate`, progress labels | Static. |
| 11.5 | What are letters (warning, suspension)? Do I have to reply? | `/scholarship/bursary` Letters tab; `letter_response_days`; acknowledge by date (not agreement) | [S] |
| 11.6 | What is mentoring? Who is my mentor? How do I change? | Mentoring tab; change by `supportEmail` | Static. |
| 11.7 | What is "Growth"? Is it required? | Growth tab: optional, never affects the bursary; reflections up to 5000 characters; uploads PDF, JPEG or PNG up to 10 MB | Static ("10 MB" here is the Growth limit; check it is a constant, else [S]). |
| 11.8 | What surveys will I get? | Surveys tab | Static. |
| 11.9 | I changed course, college or phone. What do I do? | `contact_change.py`, `/scholarship/bursary` | Verify. |

### Stage 12. Closing

| # | Question | Lives in | Flags |
|---|---|---|---|
| 12.1 | What happens when I graduate? | `closure.py`; closed variants (graduated, completed, neutral); thank-you note to the sponsor | Static. |
| 12.2 | What if the bursary ends early? | Termination or close-out letter; `closure_reason` | Static; kind wording, no case detail. |
| 12.3 | Do I owe anything back? | Landing q2 and the agreement (`agreement_html.py`; read the text first) | **No repayment promise** is written until the owner confirms the agreement carries no repayment term (OWNER Q15). Until then the answer says "read your agreement" and links the Contract tab. |
| 12.4 | How do I keep my account or get my data? | Privacy page `/privacy` | Link only. |
| 12.5 | Can I help the next student? | Landing "support others tomorrow" line | Static; optional. |

**About 70 questions in all.** FAQ-00a is where the owner cuts, adds and re-orders them.

---

## 5. Where it lives for students

**Route: `/scholarship/help`** (OWNER Q1; recommend). Why: it sits beside `/scholarship`, `/scholarship/application`, `/scholarship/award`, `/scholarship/bursary`, so every student link is short and the path says what it is. `/faq` would sit next to the admin `/admin/faq` and invite confusion. No `/help` or `/faq` route exists for students today (checked in `halatuju-web/src/app/`).

**Deep links** use the question id as an anchor: `/scholarship/help#faq-upload-str`. The slot card's `faq_id` (parent plan, section 5.2) is that anchor, so the Documents page and Gopal link to exactly one entry.

**Links in (all NEW, small):**
- `src/app/scholarship/page.tsx` (landing): "More questions" link, and the 9 landing questions fed from the same source (FAQ-08).
- `src/app/scholarship/application/page.tsx` and `ScholarshipNextSteps`: a "Help" link in the stage banner, pointing to the stage section.
- `src/components/ScholarshipDocuments.tsx` (360 lines today, plus a folder of parts): a per-slot **"Read more"** link to `#faq-upload-<slot>`, through the small new `StudentHelpLink`. (The ledger in `code-standards.json:25-26` still lists 1942 lines; that entry is stale, see the TD idea in section 10.)
- `src/components/ActionCentre.tsx` (350 lines today; ledger says 990, stale): "Why am I asked this?" link to the Stage 5 anchor. Same rule.
- `src/app/scholarship/award/page.tsx` (697) and `bursary/page.tsx`, `in-programme/page.tsx`: a "Help" link to Stages 9 to 11, through one shared small component `StudentHelpLink` (NEW).
- Sandbox/oversize files: link components are NEW files so no ledger entry grows.

**Page shape (copy the reviewer FAQ):** a left list of stages (a top list on a phone), then `<details>` questions like `src/app/admin/faq/page.tsx`. A "Where am I?" chip highlights the student's current stage when they are signed in (reads only the application status; no data in the text). No search box and no question analytics in v1 (decided: no for v1, not asked).

**Prototype first (owner rule):** a private Claude Design prototype in the project's own look, phone first, three languages. See FAQ-00b. Nothing in section 5 is coded before the owner approves it.

## 6. The facts endpoint (settings, never typed)

NEW `GET /api/scholarship/faq-facts/?programme=<code>&lang=<en|ms|ta>` (public, read-only). Throttle scope `faq_public` (do NOT reuse `public_count`, line 120). `Cache-Control: public, max-age=300` (5 minutes), with `lang` in the cache key. No longer CDN cache.

**Facts are an allow-list of named keys, each read by name** (never "read the tree"). The response key set is exactly this list, and a test asserts the key set EQUALS it (a new key fails until the list and the test change together):

| Fact key | Read by name from |
|---|---|
| `round_state` (`open` / `closed` only), `opens_on`, `closes_on` | `intake_round.round_state`, `ScholarshipCohort.opens_on/closes_on` |
| `income_ceiling_rm`, `income_per_person_rm` | the criteria tree's `household_income_max.rm` and `income_per_person_under.rm` tests only (`criteria_read.py`) |
| `query_answer_days`, `query_reminder_lead_days`, `max_clarify_open` | org config |
| `interview_duration_min`, `interview_min_lead_hours`, `interview_window_start_min`, `interview_window_end_min`, `interview_slot_step_min` | org config |
| `sign_accept_deadline_days`, `award_confirm_hold_days`, `letter_response_days` | org config |
| `max_doc_size_mb`, `max_docs_per_application`, `max_other_docs` | org config |
| `maintenance_min_cgpa`, `results_due_days_after_term` | org config |

- **Not published by default (owner opt-in, OWNER Q13):** `maintenance_failing_cgpa`, `results_overdue_grace_days`, `results_reminder_lead_days`, `results_reminder_every_days`. Not published at all unless the owner says so (OWNER Q8): decline hold, award email delay, query email delay, QC hold, staff review SLA.
- **Draft rounds and private criteria (blocker fixed):** criteria and dates are served ONLY for a cohort whose `round_state` is `open` or `closed` (`intake_round.py:9`; `models/programmes.py:266,271` say the dates are descriptive). A `draft` cohort, a `finished` cohort, or no cohort returns `round_state: none` and NO figures (null, same shape). Default: a draft cohort's criteria never show (OWNER Q16).
- **Inputs (blocker fixed):** `lang` is checked against the fixed set `en, ms, ta`; anything else is treated as `en`, and the value is never echoed. `programme` is checked against a code pattern (letters, digits, hyphen, underscore; short; anchored). An unknown, inactive, malformed or alias code returns the DEFAULT programme's facts with the same status and shape (no 404 oracle). `Programme` has `is_active` but no "public" flag (`models/programmes.py:52,238`), so the endpoint uses `is_active` plus open or closed round state only, and `ProgrammeCodeAlias` is never followed (an alias must not widen the set). Tests: bad pattern, unknown, inactive, alias, each equal to the default response byte for byte.
- Which organisation's settings: one programme is open today, so the facts use the default programme (OWNER Q9).
- The web fills `{placeholder}` tokens in the answer text. If the endpoint is down, or a fact is null, the answer shows a plain sentence with no number ("your reviewer will tell you the date"), never a stale figure. Each placeholder has a `fallbackText` in the content file.
- **Guard test (FAQ-01/FAQ-03):** a digit in any answer text must sit inside a `{placeholder}` or be on a short allow-list file (for example "12-digit IC number", "under 18"). A bare "RM5,860" or "5 days" fails the build.

## 7. Single source for documents: pick one

**Choice: the read-only slot-cards API route that the Gopal plan (GOP-01) owns.** The FAQ does not build it. GOP-01 builds ONE route: a list at `/api/scholarship/slot-cards/` and a detail at `/api/scholarship/slot-cards/<id>/`, with its own throttle scope `faq_public`, a 5-minute cache, and `lang` in the cache key. FAQ-02 only **consumes** it from the web, on the FAQ route only.

**Why the API route, not a build-time copy:**
1. The card is approved and pinned **in the API** (`_pins.json`, `approved` date, version). A build-time copy in the web is a second copy; it needs a drift test and a web rebuild for every word change.
2. The web and API deploy separately. A card change would otherwise need a web deploy to reach students.
3. The web bundle budget (`halatuju-web/scripts/bundle-budget.js`, ceiling and median guards in `code-standards.json`) is not touched: the words never enter the JS bundle. A build-time copy of 19 slots x 3 languages would.
4. Gopal's server already serves every word it says (Gopal plan 5.3). The FAQ does the same.

**The allow-list (positive, owned by the Gopal plan's serialiser; the FAQ never widens it):** `{card_id, slots, version, purpose, must_show[{id, label}] (speakable items only), actions[{text}] (no cause ids, no kind ids, no action ids), samples[{path, shows}], faq_id}`. Nothing else. Everything not listed is absent, including `kinds`, `causes`, `codes`, `proof`, `how_known`, `speakable: false` items, the banned-word list and prompt parts. The marker test lives in GOP-01; FAQ-02 adds a web-side test that the FAQ page renders only these fields.

**The FAQ never reads Gopal's reply log** (`GopalServe`) or any served reply. It reads cards only.

**Fallback if the route is down:** the section shows the generic text "Open the Documents page and tap the sample for each document" and links there. No card text is cached in the web.

**Slots with no card yet:** one generic entry pointing at the sample on the Documents page. No invented text.

## 8. Languages

- **Where the words live:** NEW `halatuju-web/src/content/studentFaq/` with `types.ts`, `index.ts` (stage list, anchors), and per-stage, per-language files: `stage-01-eligibility.en.ts`, `.ms.ts`, `.ta.ts`, and so on, each under about 400 lines (the oversize ceiling in `code-standards.json` is 600).
- **Why not `messages/*.json`:** `scripts/check-i18n.js` and `messages-slice-loader.js` would put about 70 Q&A x 3 into `core` by default (core is "every other namespace"), which every route would pay for. A per-locale dynamic `import()` on `/scholarship/help` costs nothing elsewhere. The page's own small chrome (title, stage names, "Read more", "Help") goes in `messages/*.json` under `scholarship.help.*`, covered by the existing `npm run i18n` parity check.
- **Order:** en first, owner approves each stage; then ms; then ta by hand.
- **Parity test** `src/content/studentFaq/__tests__/parity.test.ts` (NEW): same question ids in en, ms, ta; same `{placeholder}` set per answer; same links; no empty values; no answer in ms or ta equal to its English text; Tamil strings contain Tamil script; each language has `approvedOn` per stage, and an entry without it is not shown (falls back to English with a line "this part is in English for now", OWNER Q6).
- **Banned words:** the shared banned-word list (one module or JSON created in Gopal GOP-01; the FAQ test imports it, never a copy) is run over every FAQ string, all three languages.
- **Tamil:** the owner writes or hand-checks every Tamil answer (they are the Tamil authority). A helper may only set up the files and the English; it never writes the Tamil. Malay: a Sonnet draft, a fresh reviewer, then a Malay-speaker check (OWNER Q7).

## 9. Privacy and access

- **Public page, no sign-in** (OWNER Q2; recommend). Why: the people who most need "Can I apply?" and "who sees my details?" are not signed in yet. The text is the same for everyone and holds no student data. The card endpoint serves only approved, speakable, made-up-sample content. The facts endpoint serves programme level values only.
- The signed-in extras are tiny and read nothing personal: the "Where am I?" chip uses the application status the page already has.
- Tests: a marker test (no student field name in the content files); the endpoint responses contain no key outside an allow-list; no free text from users is ever echoed.
- No analytics on which question a person opens in v1 (decided, not asked).

---

## 10. Where the code contradicted the survey or the landing copy

1. **Paths.** The survey wrote `api/...`. There is no `api/` folder: files are directly under `halatuju_api/apps/scholarship/`, and the gates are under `services/` (`services/apply_gate.py`, `document_gate.py`, `income_gate.py`, `confirmation.py`). The survey's "missing" gate files exist.
2. **"Income never hard-blocks"** (survey, citing `decisions.md` ~13693) is out of date. `services/income_gate.py` says: a red Income card (Cannot verify, or Rule not met) blocks; a red chip alone does not; a page still being read never blocks; nothing new blocks after submit (owner, 12 Dec 2026). The FAQ answer 4.12 must follow the gate, not the old note.
3. **"No fixed deadline"** on the landing (and `landing.faq.q8`) vs the code: `ScholarshipCohort` has `opens_on` and `closes_on` (stated, descriptive only) and four round states. A closed round lets those already started finish; a finished one refuses a late submit. So "no deadline" is true only while a round is open with no stated date.
4. **"Same-day acknowledgement"** (landing step 2, q8): the `submission_received` email is env-gated and off by default.
5. **Landing figures** (RM5,860, "5 A's in SPM", "PNGK 3.0", "20-minute interview", "48 hours") are typed text; the real values are per cohort (`criteria.py`) or per organisation (`interview_duration_min`, `not_shortlisted_email_delay_hours`).
6. **Landing q5 "documents": IC, results slip and income proof only.** The Documents page asks for more (offer letter, photo, statement of intent, parent IC, guardianship letter, bank statement and others).
7. **Interview emails are English and Malay only** (`student_email_catalogue.py:104-108`, `languages='en_ms'`); do not promise Tamil email. The landing item ("a short interview in English, Bahasa Malaysia, or Tamil") is about the language of the CALL, which is a separate thing and stays.
8. **File sizes in the ledger are stale.** `ScholarshipDocuments.tsx` is 360 lines (plus a folder) and `ActionCentre.tsx` is 350 lines today; `code-standards.json:25-26` still lists 1942 and 990. TD idea (separate, not in this plan): prune the stale oversize ledger entries.
9. Nothing at all in the survey was read for payments, amounts or the schedule (stage 10), the apply form's full field list, or `shortlisting.py` detail. FAQ-03 and FAQ-05 must read them.

---

## 11. Sprints

**Total: 2 owner and design steps (FAQ-00a, FAQ-00b) + 8 build sprints (FAQ-01, FAQ-02, FAQ-03 to FAQ-08) = 10.**
Why this many: owner words first, then the prototype (owner rule), then one reviewable deliverable at a time: the server read side, the page shell, English in two batches, Malay, Tamil by hand, then the links and the landing swap. Content is not money or eligibility logic, so builds use Sonnet and a fresh Sonnet review. The one risk, wrong facts, is covered by a fact-check step in each content sprint.

| Sprint | Deliverable | Builds | Review | Owner step | Size |
|---|---|---|---|---|---|
| FAQ-00a | The approved question list | lead + one read-only helper | owner | approve list, answer OWNER Qs | small |
| FAQ-00b | Claude Design prototype | helper (Sonnet) | owner | approve the look, on a phone | small |
| FAQ-01 | Facts endpoint | Sonnet | fresh Sonnet | none | small |
| FAQ-02 | Web consumes the slot-cards route (after GOP-01 and GOP-02 merge) | Sonnet | fresh Sonnet | none | small |
| FAQ-03 | Page shell, loader, guards, stages 1 to 3 (en) | Sonnet | fresh Sonnet | approve stages 1 to 3 | medium |
| FAQ-04 | Stages 4 to 6 (en), Documents section from cards | Sonnet | fresh Sonnet | approve stages 4 to 6 | medium |
| FAQ-05 | Stages 7 to 12 (en) | Sonnet | fresh Sonnet | approve stages 7 to 12 | medium |
| FAQ-06 | Malay | Sonnet draft | fresh Sonnet + Malay check | Malay check | medium |
| FAQ-07 | Tamil | the owner writes; helper sets up | fresh Sonnet checks structure | Tamil by owner | medium |
| FAQ-08 | Links in, landing swap, close | Sonnet | fresh Sonnet | phone check, then yes to go live | medium |

Paid test: none (no AI call anywhere in this plan). Builders mock nothing paid.

### FAQ-00a. The question list (owner step, no code)

- **Goal:** the owner approves which questions exist and in what order.
- **Scope:** section 4 of this file; the owner cuts, adds, re-orders. All OWNER questions in section 12 answered.
- **Acceptance:** a short owner reply (yes, or yes with changes). The final list is saved as `docs/plans/2026-12-16-student-faq-questions.md` (NEW) with each question's id and anchor, e.g. `faq-eligibility-income`.
- **Complexity:** small. **Needs:** Gopal GOP-00 approved first (cards decide the Documents list).

### FAQ-00b. Claude Design prototype (owner step, no code)

- **Goal:** the owner sees and approves the page before any code.
- **Scope:** a private Claude Design artifact in HalaTuju's look: the stage list, an open question with a placeholder filled, the Documents entry for one slot (sample image, "must show" list, action), the language switch, a phone view, and the link chips from the Documents page and Action Centre. Three states: loaded, endpoint down, Tamil not ready.
- **Acceptance:** the owner's visual yes. Nothing in FAQ-03 starts without it.
- **Complexity:** small.

### FAQ-01. The facts endpoint (no dependency; after v3.2.0)

- **Goal:** the server can say every setting-dependent fact, to anyone, and nothing private.
- **Scope:**
  - NEW `halatuju_api/apps/scholarship/views/student_faq.py` (one view), `halatuju_api/apps/scholarship/faq_facts.py` (reads each named key, section 6).
  - Uses the `faq_public` throttle. **One owner: whichever of FAQ-01 or GOP-01 ships first adds `FaqPublicRateThrottle` (scope `faq_public`, rate `120/min` set on the class) in `halatuju_api/halatuju/throttling.py`; the other reuses it and adds nothing. `settings/base.py` gains no line: it is at its size allowance.** GOP-01 is the planned owner; if FAQ-01 must ship before GOP-01, FAQ-01 adds it. Edit `halatuju_api/apps/scholarship/urls.py` (one route next to `sponsor/pool/count/`).
  - NEW test `tests/test_student_faq_facts.py`.
  - Edit `halatuju_api/CLAUDE.md` (new public endpoint), `CHANGELOG.md`.
- **Acceptance (tests):**
  1. The response key set EQUALS the allow-list in section 6.
  2. Each key equals the setting it names (change an org config value in the test, see it change).
  3. Draft, finished and no-cohort give `round_state: none` and null figures, same shape; open and closed give figures.
  4. `programme`: malformed, unknown, inactive and alias codes each return the default programme's response, same status, same shape. `lang`: a bad value is treated as `en` and never echoed.
  5. No hold-time key; no opt-in key unless the owner enabled it.
  6. Public, GET only, throttled on `faq_public`, `Cache-Control` 5 minutes, `lang` in the cache key. No student or application field.
- **Complexity:** small (about 6 files).
- **Risks:** a new fact leaking a private figure. Mitigation: the list is explicit and the test compares the key set.

### FAQ-02. The web consumes the slot-cards route

- **Goal:** the web can fetch approved cards for the FAQ.
- **Gate:** GOP-01 and GOP-02 have merged and its slot-cards route (list and detail, `faq_public`, 5-minute cache, `lang` in key) is live. Until then FAQ-04's Documents section shows only the generic entry.
- **Scope:** NEW `halatuju-web/src/lib/studentFaqApi.ts` (list call, `lang` from the page); NEW `src/components/scholarship/FaqCards.tsx` stub types; a test that the page renders only the allow-listed fields (section 7). No API change (the route is GOP-01's).
- **Acceptance:** with a mocked list response the web renders purpose, must-show labels, action text and samples, and ignores any extra field; route down gives the generic entry.
- **Complexity:** small (about 4 files).

### FAQ-03. The page shell, the content loader and the guards, with stages 1 to 3 in English

- **Goal:** `/scholarship/help` exists, loads English content for stages 1 to 3, fills placeholders from the facts endpoint, and the guards are live.
- **Scope:**
  - NEW `halatuju-web/src/app/scholarship/help/page.tsx` (and a `loading.tsx` if the route set uses one).
  - NEW `halatuju-web/src/content/studentFaq/{types.ts,index.ts,stage-01-eligibility.en.ts,stage-02-applying.en.ts,stage-03-consent.en.ts}`.
  - NEW `halatuju-web/src/lib/studentFaq.ts` (fills placeholders; falls back to the plain sentence).
  - Edit `halatuju-web/src/lib/api.ts` or a small NEW `src/lib/studentFaqApi.ts` for the two calls (api.ts is on the oversize ledger: do not grow it).
  - Edit `src/messages/en.json`, `ms.json`, `ta.json` (page chrome under `scholarship.help.*`).
  - NEW tests: `src/content/studentFaq/__tests__/{noBareNumbers,bannedWords,anchors}.test.ts`, `src/app/scholarship/help/page.test.tsx`.
  - The code checks `code-standards.json` (no file over its ceiling, no new `any` or `eslint-disable`).
- **Reads first (survey gaps):** the full apply form field list, `shortlisting.py`, consent flow (including withdrawing consent), `intake_round.py` copy.
- **Acceptance:** each answer's "lives in" source is ticked by the reviewer in the PR notes; the three guard tests pass; the page works with the endpoint down; `npm run gates`, `bundle-budget --gate` (the route stays under the ceiling and the median does not move), `mobile-check` all pass; the owner approves the stage 1 to 3 English.
- **Complexity:** medium (about 18 files).
- **Risks:** a new route nudges the median first-load budget. Mitigation: dynamic import of content, no new dependency.

### FAQ-04. Stages 4 to 6, and the Documents section built from the cards

- **Goal:** the middle of the journey, with the Documents section generated from the slot cards.
- **Scope:** NEW `stage-04-documents.en.ts` (the general answers 4.1 to 4.4, 4.9 to 4.12), `stage-05-details.en.ts`, `stage-06-submit.en.ts`; `FaqCards.tsx` (from FAQ-02; renders cards from the route, with the sample image from `public/samples/`, using `src/lib/docSamples.ts`); tests including a card-render test with a mocked endpoint and a test that a slot with no card shows the generic entry.
- **Reads first (survey gaps):** `services/apply_gate.py`, `document_gate.py`, `income_gate.py`, `confirmation.py`, `after_lock_read.py`, `refile_lock.py`, `open_asks.py`.
- **Acceptance:** 4.12 matches the gate (red Income card blocks; red chip alone does not); no card text is in the web repo (grep test); the cards shown equal the cards the endpoint holds; the STR and income entries match GOP-03 and GOP-04 cards when they exist; owner approves stages 4 to 6.
- **Gate:** FAQ-04's acceptance needs FAQ-02 done, which needs GOP-01 and GOP-02 merged (IC card minimum). GOP-03, GOP-04, GOP-05, GOP-06 add slots without code.
- **Complexity:** medium (about 14 files).

### FAQ-05. Stages 7 to 12 in English

- **Goal:** the rest of the journey.
- **Scope:** NEW `stage-07-interview.en.ts` to `stage-12-closing.en.ts` (six files); tests extended.
- **Reads first (survey gaps):** `payments.py`, `disbursement.py`, `default_schedule.py`, `signing_window.py`, the WhatsApp template list, the agreement text (no repayment term, question 12.3), the results reminder timing.
- **Acceptance:** each answer traced to code; setting-based values are placeholders; the owner approves stages 7 to 12 (and rules on amounts, OWNER Q19).
- **Complexity:** medium (about 12 files).

### FAQ-06. Malay

- **Goal:** the whole FAQ in Malay.
- **Scope:** NEW `stage-NN-*.ms.ts` (12 files); parity test turned on for ms; page chrome in `ms.json`.
- **Acceptance:** parity (ids, placeholders, links); banned-word test; a Malay speaker approves; mobile-check in ms.
- **Complexity:** medium (12 content files plus tests).

### FAQ-07. Tamil, by hand

- **Goal:** the whole FAQ in Tamil, written by the owner (or hand-checked line by line).
- **Scope:** NEW `stage-NN-*.ta.ts` (12 files); page chrome in `ta.json`.
- **Rules:** the Tamil style guide; "offer letter" = நுழைவுக் கடிதம்; no machine translation; a helper only sets up files and checks structure.
- **Acceptance:** the parity test passes in ta; an `approvedOn` date per stage; a phone check in Tamil (font and line breaks).
- **Complexity:** medium; the time is the owner's. Do not block FAQ-08 on it if OWNER Q10 allows English fallback.

### FAQ-08. Links in, the landing swap, and close

- **Goal:** students find the FAQ from every page they use, and the landing FAQ stops being a second copy.
- **Scope:** NEW `src/components/scholarship/StudentHelpLink.tsx`; small edits to `scholarship/page.tsx`, `application/page.tsx`, `ScholarshipNextSteps.tsx`, `ScholarshipDocuments.tsx` (one line), `ActionCentre.tsx` (one line), `award/page.tsx`, `bursary/page.tsx`, `in-programme/page.tsx` (each one line or a component); delete `scholarship.landing.faq.*` from the three message files and read the landing questions from the new source; the reviewer Guide and FAQ get a line where a reviewer-visible word changes (the manual's currency rule); `CHANGELOG.md`, `halatuju_api/CLAUDE.md` Next Sprint.
- **Acceptance:** no oversize file grew (ledger test); every anchor linked from a page exists (anchors test); the old landing keys are gone and `npm run i18n` is clean; `npm run gates`, `bundle-budget --gate`, `mobile-check` pass; the owner's phone check in all three languages; **then** the owner's yes to go live (a group deploy, not a solo one).
- **Complexity:** medium (about 14 files).
- **Risks:** the oversize ledger (`ScholarshipDocuments.tsx` 1942, `ActionCentre.tsx` 990) must not grow; links go in small new components.

---

## 12. Tests and gates (every build sprint)

- Targeted tests while building; the full suites once, before the push, through `python Settings/_tools/test_queue.py -- <command>`: `pytest -n auto`, `manage.py check`, `makemigrations --check` (none expected: no model change), `npm run gates` (typecheck, lint, i18n, jest), `npm run bundle-budget` (the gate form), `npm run mobile-check`.
- Guards that stay on forever: no bare number in an answer; banned-word list over all text; parity (ids, placeholders, links) across en, ms, ta; anchors exist; card endpoint never leaks a forbidden field; no student data.
- **Builder:** Sonnet (content, no money or eligibility logic). **Review:** a fresh Sonnet reads the diff and ticks every answer's source. Max 3 review rounds, then ask the owner. If a builder fails twice, Opus takes over.
- Every sprint appends `CHANGELOG.md`. Paid calls: none.
- **Currency rule:** when a rule, setting meaning or card changes, the FAQ entry changes in the same change (like the reviewer Guide and FAQ). A card version change shows in the endpoint, so a stale FAQ is visible, not silent.

## 13. Gopal and the FAQ

- Gopal reads **only the slot card** (parent plan 6.1). This plan does not change that.
- "Gopal may later read the FAQ part for the slot in hand": since the Documents section IS the card, nothing more is needed first. If the owner later wants Gopal to quote a non-document FAQ entry, that is a change to Gopal's input contract (ruling 1A) and needs its own decision. Not in this plan.
- The card's `faq_id` links the two both ways: Gopal's reply can point to `#faq-upload-<slot>`, and the FAQ shows the card's version.

## 14. Open questions for the owner

Short, each with a recommendation. The question numbers are stable ids; the gaps (for example no Q4 to Q7) are on purpose, because cross-references use them. Decided, not asked: no search box and no question analytics in v1; order against Gopal is settled by the 16 Dec "2A" ruling.

1. **OWNER Q1: route.** `/scholarship/help` or `/scholarship/faq`? Recommend help.
2. **OWNER Q2: public or signed-in?** Recommend public.
3. **OWNER Q3: the landing FAQ.** Replace or link? Recommend replace, fed from the same source.
4. **OWNER Q8: internal timings.** Publish decline hold, award email delay, query email delay, QC hold, staff SLA? Recommend no.
5. **OWNER Q9: whose settings.** Default programme with `?programme=`; one FAQ with a chooser or one per gift when gifts differ? Recommend default for now.
6. **OWNER Q10: Tamil not ready.** English per entry with a note, or hide Tamil? Recommend English with a note.
7. **OWNER Q11: Malay check.** Who checks the Malay? Recommend a named Malay speaker after a Sonnet draft.
8. **OWNER Q12: freeze.** One yes: may FAQ-00a and FAQ-00b (words, prototype) run before v3.2.0? Recommend yes.
9. **OWNER Q13: which CGPA and overdue figures may be public?** Default: only the minimum CGPA. Failing line, overdue grace days and reminder days stay private unless you say so.
10. **OWNER Q14: wording for 4.11 ("Will you check my documents?").** The code sends a suspect page to a reviewer; it does not fail the application. Suggested: "Your documents are checked by people. Please upload only your own, unchanged pages." Your words?
11. **OWNER Q15: repayment.** Confirm the agreement has no repayment term, so the FAQ may say so. Recommend: until confirmed, "read your agreement".
12. **OWNER Q16: draft cohort criteria.** May a draft round's criteria ever show before it opens? Recommend no (default).
14. **OWNER Q17: closed round.** What should "Can I apply?" say: the next date only if the cohort states one, else "not open now"? Recommend facts-driven.
15. **OWNER Q18: "our bar is a little more generous".** Keep? Recommend keep only if you still stand by it, in plain words with no numbers.
16. **OWNER Q19: payments.** Publish amounts and schedule, or only how and when? Recommend how and when.
17. **OWNER Q20: appeals.** Is there any route to ask why, or to appeal (8.4)? Do not invent one; otherwise the FAQ says who to write to.

## 15. Facts for the builders

- Reviewer manual pattern to copy: `halatuju-web/src/content/manual/` (`types.ts` has `QA = {q, a}`; chapters per file under 400 lines; `index.ts` registry; tests in `__tests__/manual.test.ts`), rendered by `src/app/admin/guide/page.tsx` and `src/app/admin/faq/page.tsx` (`<details>` accordion). The manual is English only; the student FAQ is not.
- UI locales are `en`, `ms`, `ta` (`src/lib/i18n.tsx`).
- The slice loader (`scripts/messages-slice-loader.js`) puts any new top-level message namespace in `core` by default. That is why the FAQ words are NOT message JSON (section 8).
- The student application page is `/scholarship/application`; the Documents page and Action Centre live inside it (`ScholarshipNextSteps`, `ScholarshipDocuments`, `ActionCentre`).
- Made-up sample drawings are in `halatuju-web/public/samples/`, mapped by `src/lib/docSamples.ts`.
- Builders: made-up test data only; they/them for every person; no real names, IC numbers, emails or phones; no paid calls; lead-owned files untouched (parent plan section 4).

---

## 16. Review log (round 1, 16 Dec 2026)

1. Draft round or private criteria leak: FIXED. Criteria served only for open or closed rounds; draft returns none; facts are a named allow-list; key-set equality test (section 6, FAQ-01).
2. `?programme=` and `?lang=`: FIXED. Fixed lang set, never echoed; programme pattern; unknown, inactive, malformed and alias codes return the default's response; `ProgrammeCodeAlias` never followed; tests listed (section 6, FAQ-01). Checked `models/programmes.py:52,238`: `is_active` only, no public flag.
3. 4.11 overpromise: FIXED. The "fails the application" line is gone; wording is the owner's (Q14), with the suggested sentence.
4. Slot-cards route: FIXED. GOP-01 owns list and detail, `faq_public`, 5-minute cache, `lang` in key; the FAQ only consumes it (section 7, FAQ-02). "NEW" removed for the cards view.
5. Allow-list: FIXED. Restated as a positive list; the FAQ never reads Gopal's reply log (section 7).
6. Facts throttle and cache: FIXED. Scope `faq_public` (not `public_count`, checked `throttling.py:120`), 5-minute `Cache-Control`, `lang` in key; the 1-hour CDN line is removed.
7. CGPA and overdue figures: FIXED. Default publishes only `maintenance_min_cgpa` and `results_due_days_after_term`; the rest is opt-in (Q13); 11.2 and 11.3 changed.
8. File sizes: FIXED. 360 and 350 lines confirmed with `wc -l`; ledger stale (`code-standards.json:25-26`); TD idea noted (section 10, item 8).
9. The facts endpoint and the route consumer are two sprints: FIXED. FAQ-01 facts (no dependency, after v3.2.0); FAQ-02 consumes the route after GOP-01 and GOP-02 merge; FAQ-04 gated on FAQ-02.
10. Interview emails: FIXED. `student_email_catalogue.py:104-108` confirms `en_ms`; contradiction 7 rewritten.
11. No repayment promise at 12.3: FIXED (Q15).
Owner questions: Q15 (order) dropped; freeze folded into one yes (Q12); search box and analytics marked "no for v1", not asked; new Q13, Q14, Q16 added. None disputed.

### Round 2 (16 Dec 2026)
1. `faq_public` owner: FIXED. One owner, whichever of FAQ-01 or GOP-01 ships first adds it in `settings/base.py`; the other reuses it. FAQ-01 no longer defines a throttle class (FAQ-01 scope, section 6).
2. Banned words: FIXED. The FAQ test imports GOP-01's shared list; the "parent plan section 9" pointer is gone (sections 2 and 8).
3. Question numbers: FIXED. One line says the numbers are stable ids and the gaps are on purpose (section 14).
4. GOP-01 and GOP-02 dependency: FIXED. Section 3 states the FAQ needs GOP-01 and GOP-02 first for `faq_id`, `purpose`, `must_show`, `actions`, `samples`, `version`.

### Round 3 (16 Dec 2026, from the Gopal plan review)
1. `faq_public` rate: FIXED. `settings/base.py` is 631 lines against a ledger cap of 611 (0 room), so the rate now sits on the throttle class in `throttling.py`, not in `base.py`. Round 2 item 1 is superseded (FAQ-01 scope, section 6).
