# Contract Activation - Implementation Plan

> **DRAFT v2 for owner review (12 Dec 2026) - nothing built.** v2 folds in the owner's 12 Dec answers and
> the read of the contract files. Build runs on the side (laptop, Wipe Guard), on its own branch chain,
> once a laptop lane is free; it merges after the monthly audit.

**Date:** 2026-12-11, revised 2026-12-12 · **Base:** origin/main bb652c1ca · **Earlier plans:**
`archive/2026-07-18-contract-module-plan.md`, `archive/2026-07-19-contract-golive-transition-plan.md`

## 1. Goal

Turn the bursary contract on, one gift at a time, with the lawyer's own Word document as the contract.
The parties are **Willow Tree Berhad** and the student. Each student gets one sealed PDF: the lawyer's
English text with their details filled in, a signature page and a record page. A paid student who has
not signed gets no more payments until they sign.

## 2. What exists today (built in July, dark since)

- **Switch.** One platform switch, `BURSARY_AGREEMENT_ENABLED`, is OFF. There is no per-gift switch.
- **Live data (counts only, 10 Dec).** 3 draft templates, 0 active. 0 bursary agreements. 65 offered
  sponsorships, every one already has released money.
- **Templates** (`apps/scholarship/contracts/`, `contract_scope.py`). Versioned, one active per GIFT
  (TD-229). Lifecycle draft -> pending_deployment -> active -> archived; only a super deploys.
- **Clauses.** The contract is stored as typed clauses (`ContractClause`); a Word upload is split into
  clauses and then thrown away (`segment_docx`, decision 2026-07-21). Tokens like `{{student_name}}`
  come from a fixed list (`contracts/variables.py`); an unknown token is left visible, not refused.
- **Quiz.** Per clause, made by Gemini (`contracts.generate_quiz`), reviewed by the author. The pass is
  pinned to the template version (`comprehension_stale`).
- **PDF.** HTML -> PDF with `xhtml2pdf` (`bursary.generate_pdf`). Tamil is quietly turned into English
  (`bursary._locale`: 'ta' -> 'en') - the "Tamil PDF clamp".
- **Signing.** Accepting the award IS signing (`respond_to_award` -> `bursary.sign_agreement`). A parent
  signs as guarantor for EVERY student: name + IC checked against the parent IC document
  (`guarantor_identity_check`), phone PIN, parent call. The student's own name + IC are NOT checked
  against their IC at signing.
- **Countersign.** Super-admin only (`views_admin/graduation.py`, `AdminBursaryCountersignView`). The
  witness is optional. On countersign the case goes to 'active', the PDF is emailed and filed in Drive,
  and the Vircle setup is sent.
- **Payments.** `payments.py` D4-7 refuses `agreement_unsigned` - but for every gift at once, when the
  platform switch is on.
- **Emails and deadline.** With the switch on, the award email becomes a "review and sign" email with no
  check that the gift has a live contract (`sponsorship/offers.py`). The deadline arms at the separate
  sign-invitation command (which does check for a template), not at the offer email.
- **Permissions.** The Contracts row of the permission catalogue has two powers, `contracts.view` and
  `contracts.edit` (`courses/staff_permissions_v2.py`, `staff_tables.py` doors `contracts_read` /
  `contracts_write`). There is no countersign power.
- **Admin page.** `halatuju-web/src/app/admin/contracts/[id]/page.tsx`, tabs: config, clauses, quiz,
  schedule, preview, deploy.
- **Student page.** Award page with review -> quiz -> sign (`views/award.py` `StudentAwardView`).
  Accept and decline are refused by the server while acceptance is switched off (urgent fix, 10 Dec).

## 3. What the contract files show (read 12 Dec, short-lived agent, nothing kept)

Source: the owner's download of the HalaTuju Drive folder "01 Administration and Legal / 01 BPB
Donor-Student Agreement" (the laptop's Drive connector cannot see that Drive).

- **Master** = "2026 June - BPB Student Agreement Final 280726.docx". The "... with Summary.docx" has
  the SAME contract text plus a 14-point "Student Summary: Key Points to Keep in Mind" (about 435 words)
  at the end. The 8 Oct PDF matches the master. English only. No images (the file size is embedded fonts).
- **No tags today.** The fill-ins are typed text: `[Date]`, `[Student Full Name & NRIC]`,
  `[Student Address]`, Schedule 2 `Placeholder 1-3` (government institution, programme, programme start
  date), and Schedule 1 pre-filled (first month June 2026, 10 months, RM200 a month). No agreement
  number. Clause 1 says the student's particulars are in Schedule 1, but Schedule 1 has no such section.
- **Parties.** The Sponsor is an INDIVIDUAL donor, pre-filled with IC and home address; a "Successor
  Company" may take over later (clause 7). The parent/guardian is not a party; the role is defined for
  under-18 students. **This must change: Willow Tree Berhad is the Sponsor** (owner, 12 Dec).
- **Signature section.** Four blocks: Student, Parent/Guardian, one Witness, Sponsor/Successor Company;
  each a line plus Name and NRIC; no date or place.
- **Dates.** Clause 10: the agreement "shall begin on the date first written above" = the `[Date]` at
  the top. "Effective Date" (the date both sign) is defined in clause 1 and never used.

## 4. Gap list

Size: S small, M medium, L large. **[MONEY]** / **[IDENTITY]** = the money/identity rules apply
(Opus build, fresh Opus review, owner phone check before live).

| # | Gap | Size | Risk |
|---|-----|------|------|
| G1 | TD-534: the reopen-signing email does not state the new deadline (must land before the switch) | S | - |
| G2 | TD-NEW award-paths-no-paid-guard: no award path checks for released money before accept / decline / withdraw | M | [MONEY] |
| G3 | TD-NEW award-page-403-no-friendly-text: the student sees a bare 403 when acceptance is off | S | - |
| G4 | TD-NEW contract-sign-email-needs-template: the offer "sign" email goes even when the gift has no live contract | S | [MONEY] |
| G5 | Server-enforced accept/decline on every path (view done 10 Dec; check service, admin and cron callers) | S | [MONEY] |
| G6 | TD-NEW contract-per-gift-switch: the contract is on per gift (Q3); payments gate per gift (Q2) | M | [MONEY] |
| G7 | Deadline starts at the offer email (Q4), not at the sign-invitation command | S | [MONEY] |
| G8 | TD-NEW contract-upload-final-version: store the lawyer's Word file as THE contract; refuse unknown tags | L | - |
| G9 | Word -> PDF on the server (a converter; image size and cost to check) | M | - |
| G10 | Signature page + record page added to the PDF; one sealed PDF per student (hash recorded) | M | [IDENTITY] |
| G11 | Key points upload; quiz made from the key points, not from clauses | M | - |
| G12 | TD-NEW contract-identity-gate: student name + IC (and parent's for under-18) must match the documents before signing | M | [IDENTITY] |
| G13 | TD-NEW contract-countersign-key: a new `contracts.countersign` power decides who countersigns (D3), replacing super-only | M | [IDENTITY] |
| G14 | Parties = Willow Tree Berhad + student (D1); adults sign alone, a parent signs only for under-18 (D2); today the parent signs for every student as guarantor | M | [IDENTITY] |
| G15 | Tamil PDF clamp: say plainly the contract is English; key points + quiz in the student's chosen language (D5) | S | - |
| G16 | Retire the clauses tab, the clause model and the clause-splitting import (delete replaced code) | M | - |
| G17 | Cloud Scheduler jobs: signing reminders; the lapse job stays off until the cohort has signed | S | [MONEY] |
| G18 | Lawyer: Willow Tree as Sponsor, the tags, start date, e-signature, witness (Section 10); closes TD-140 and TD-152 | - | legal |
| G19 | TD-NEW contract-party-details: Willow Tree's legal name, registration number and address are config fields, filled into the contract (D1, D8) | S | - |
| G20 | TD-NEW contract-agreement-date: one agreement date per gift, typed in the config (D7); the record page keeps the real signing times (D4) | S | [MONEY] |

## 5. Owner decisions (final)

| When | Decision | Words (verbatim where quoted) |
|------|----------|------------------------------|
| 10 Dec 22:55 | New admin flow (slug contract-upload-final-version) | "We don't want to use the clauses tab. So there will be config, where you fill in the signatory details. Upload the final contract version. Upload key points for which quiz needs to be generated and then a preview and deploy. The schedule tab is fine." |
| 10 Dec 23:20 | **The DocuSign model** (the template style, not the service) | "I like the docusign model" - shown a Word template with merge tags filled per person. |
| 10 Dec 23:58 | Tags | "tags yes" - the lawyer's Word file uses tags from a FIXED system list; the system fills them from the checked profile, converts to PDF, adds a signature page and a record page; one sealed PDF per student; an upload with an unknown tag is refused. |
| Q1 | Signer | ~~A dropdown of admins of the signer org.~~ **Replaced by D3 (12 Dec).** |
| Q2 | Paid, unsigned | A paid student with no contract gets no more payments until they sign. |
| Q3 | Scope | The contract is turned on per gift. |
| Q4 | Deadline | The signing deadline starts at the offer email. |
| Q5 | Parties | Org + student; the org name is in the config; the lawyer must agree. **Named by D1.** |
| 10 Dec 16:10 | Identity gate (slug contract-identity-gate) | Before signing, the profile name + IC (and for under-18 the parent's name + IC) must match the documents. Worked example: application 731 (name on record wrong). |
| 12 Dec | **D1 Parties** | "The contract will be between willow tree and student." Willow Tree Berhad, 202601048836 (1710931-P), company limited by guarantee, incorporated 26 Nov 2026 (SSM notice). Registered address: not on the SSM papers; to come from the owner or lawyer. |
| 12 Dec | **D2 Adults** | "For adult students, students sign." A parent signs only for under-18 (was O1, option A). |
| 12 Dec | **D3 Countersign** | "This should be part of the permissions system under contract page." Who may countersign = a power on the Contracts row (was O4). |
| 12 Dec | **D4 Paid students** | "The contract will be backdated. Don't worry about the wording. The contract's wording is not our concern." |
| 12 Dec | **D5 Language** | "The test [text] is in English only. The quiz is there to assist students understand the text. That could be in the student's chosen language." |
| 12 Dec | **D6 Branches** | Contract work runs on its own branch chain, not side/laptop. |
| 1 Jul | Signing in-house, no e-signature service | `decisions.md` 2026-07-01: typed name + PIN + sealed PDF hash + times, defensible under the Electronic Commerce Act 2006; no DocuSign or Adobe Sign (cost, integration, a third party holding student data). Still stands: we copy DocuSign's template style, not its service. Revisit only if the lawyer requires a provider (lawyer ask 4). |
| 12 Dec | **D7 Agreement date** | "Fix the date for each gift. It could be date filled by the org in the config." One date per gift, typed in the config (was O5, option B). |
| 12 Dec | **D8 Party details** | "This address could also be a field in config." Willow Tree's name, registration number and address are config fields. |
| 12 Dec | **D9 Lawyer does not block** | "I'll pass the points to the lawyer. Let's not wait. They'll adjust the doc. We focus on the flow and design." The lawyer fits the Word file to our tag list; we build to the plan. |
| - | Timing | Build on the side once a laptop lane is free; merge after the monthly audit. |

## 6. The new admin flow

1. **Config.** The gift, version, notify emails, deadline days, the **agreement date** (one date for
   the gift, D7) and the **party block** (Willow Tree's legal name, registration number and registered
   address, D8). No signer is chosen here any more (D3).
2. **Upload final contract.** The lawyer's .docx. The system lists every tag found; any tag not on the
   fixed list refuses the upload with the tag named. The file is kept, with its hash, and becomes
   read-only once submitted.
3. **Upload key points.** The summary (.docx or pasted text). Stored with the template.
4. **Quiz.** Gemini drafts questions from the key points (en/ms/ta); the author reviews, edits or
   regenerates. Same checks as today (3 options, one right answer, same in every language).
5. **Schedule.** Unchanged.
6. **Preview.** The real PDF, filled with sample data (never a real student), with the signature and
   record pages, so the admin sees exactly what a student gets.
7. **Deploy.** Checklist (contract uploaded, no unknown tags, party details complete, key points, quiz,
   schedule, at least one holder of `contracts.countersign` in the organisation, lawyer vetting
   recorded), submit, a super deploys. Turning the gift's contract switch on is a separate, later step
   (the go-live runbook, Sprint C9).

**Fixed tag list (second proposal, lawyer to confirm; mapped to the spots in Section 3):**

| Tag | Replaces | Filled from |
|-----|----------|-------------|
| `agreement_date` | `[Date]` at the top | the config (D7) |
| `student_name`, `student_ic` | `[Student Full Name & NRIC]` | the checked profile (identity gate) |
| `student_address` | `[Student Address]` | the profile |
| `institution`, `programme`, `programme_start` | Schedule 2 Placeholder 1-3 | the award's course record |
| `first_month`, `months`, `monthly_amount` | Schedule 1 (today pre-filled) | the gift's payment schedule |
| `sponsor_name`, `sponsor_reg_no`, `sponsor_address` | the Sponsor's details | the config party block (D8) |
| `countersigner_name`, `countersigner_title` | Sponsor signature block | filled AT countersign from the person who countersigns |
| `parent_name`, `parent_ic` | Parent/Guardian block | under-18 only, the checked parent IC |

The signature blocks themselves move to the system's signature page (one page, the same for every
version), unless the lawyer wants them kept in the Word file with tags.

## 7. The student flow

1. **Offer email** (gift switch on) - "your award is ready to sign"; the deadline starts now (Q4).
   No email if the gift has no live contract (G4).
2. **Identity gate** - profile name + IC must match their IC document; under-18: parent's name + IC
   must match the parent IC document. A mismatch stops them with a plain reason and puts the case on
   the admin's list to fix (e.g. application 731: correct the record first).
3. **Read the contract** - their own filled-in PDF, in English, the binding text (D5).
4. **Quiz** - from the key points, in their chosen language (D5), to help them understand.
5. **Sign** - the student; a parent too only if the student is under 18 (D2). Typed name + PIN. Today the PIN goes to the parent's locked phone; for an adult it must go to the student's own phone, so C7 first checks that phone number is fixed and cannot be changed by the student just before signing.
6. **Countersign** - any member of the organisation who holds `contracts.countersign` (D3). Their name
   and title are filled in at that moment. No named signer, no super fallback: the power decides.
7. **Sealed PDF** - contract + signature page + record page (who, when - the REAL date and time of each
   signature - IP, PIN check, quiz pass, template version and hash); emailed and filed in Drive.
8. **Payments unblock** - the next run includes them (Q2).

## 8. Sprint roadmap (9 sprints)

Every sprint: one deliverable, under ~40 files, CHANGELOG + decisions entry, targeted tests while
building, the full suite once before push. "Owner yes" = a step only the owner can say yes to.

**Branches (D6).** `contract-c1` from origin/main; each later sprint branches from the one before
(`contract-c2` from `contract-c1`, ...). Pushed as backups only. At landing, after the audit, each is
merged by the release lead on its base with a merge commit (never rebased), migrations renumbered if
main took the number.

| Sprint | Deliverable | Files area | Model / review | Owner steps | Tests | Migration |
|--------|-------------|------------|----------------|-------------|-------|-----------|
| **C1 Safety fixes** | G1-G5: TD-534 email with the new date (en/ms/ta); paid-money guard on every award path; friendly text for the 403; no sign email without a live contract; every accept/decline path refuses when off | `sponsorship/`, `parent_call.py`, `emails/signing.py`, `views/award.py`, student award page + i18n | Opus / fresh Opus, max 3 rounds | Phone check: the 403 text | Guard matrix: paid app cannot decline, withdraw or re-accept by direct call; email waits for a template | No |
| **C2 Per-gift switch + payments gate** | G6, G7: a contract switch on the gift; payments D4-7 reads the gift; the platform switch stays as a master off-switch; deadline arms at the offer email | gift model, `payments.py`, `sponsorship/offers.py`, `signing_window.py`, gift admin toggle | Opus / fresh Opus | Owner yes to the migration; phone check of the toggle | Gift on/off matrix; payment run with one gift on, one off; 65-paid case simulated with no real data | Yes |
| **C3 Identity gate** | G12: one gate before signing - student name + IC vs their IC doc; under-18 parent vs parent IC doc (reuses `guarantor_identity_check`, `identity.compare`); admin worklist row | `identity.py`, `bursary.py`, new `contract_identity.py`, award view, admin list | Opus / fresh Opus | Phone check on application 731's case (read only) | Match / mismatch / missing-doc / minor / adult; 731-shaped fixture | No |
| ~~Check before C4~~ | **Done 12 Dec** (Section 3). | - | - | - | - | - |
| **C4 Converter spike + document engine** | G8 (back end), G9, G10, G20: fill the tagged .docx (docxtpl), convert to PDF, add the signature + record pages (pypdf), hash; unknown tag refused; agreement date from the config (D7) | new `contracts/document.py`, `Dockerfile` or a small converter service, storage | Opus / fresh Opus | Owner picks O2 after the spike numbers; owner yes to any new service | Golden test with a DUMMY .docx shaped like the real one (no real data); unknown tag; Tamil/Malay names on the record page; record page shows real times beside a backdated agreement date; size and time measured | Yes (template keeps the file, its hash, key points) |
| **C5 Admin back end** | New flow end to end by API: config, party block (G19), upload final, upload key points, quiz from key points (G11), preview PDF, deploy checks; the `contracts.countersign` power in the catalogue (G13) | `contracts/` package, `views_admin` contracts, serializers, `staff_permissions_v2.py`, `staff_tables.py` | Opus / fresh Opus | Owner yes to the migration | Lifecycle by API; cross-org 404; access matrix rows for the new power; deploy refused with no countersign holder | Yes |
| **C6 Admin screens** | Stitch screens first (config, upload final, key points, quiz, preview, deploy), then the page; clauses tab gone; the new power on the Team tables page | `admin/contracts/[id]/`, `lib/admin-api.ts`, i18n en/ms/ta | Sonnet build / fresh Opus review | Approve Stitch screens; phone check | jest per tab; browser walk-through with a dummy contract | No |
| **C7 Student signing** | Student flow steps 1-5: identity gate screen, read their filled PDF, key-points quiz in their language, sign (adult alone, parent for under-18, D2); English notice in place of the Tamil clamp (G14, G15) | `views/award.py`, `bursary.py`, award page + quiz component, i18n | Opus / fresh Opus | Approve Stitch for changed screens; phone check | Sign as adult (no parent asked), as minor, stale quiz, gate refusal; mobile check | Maybe (party fields) |
| **C8 Countersign + seal + pay** | Steps 6-8: countersign by `contracts.countersign` (D3), name + title filled then; sealed PDF emailed + filed; payments unblock; signing reminders job (G17) | `views_admin/graduation.py`, `bursary.py`, `payments.py`, cron | Opus / fresh Opus | Phone check as a countersigner; owner yes to the Scheduler job | Seat without the power refused; other-org holder 404; seal hash matches the stored file; paid-unsigned excluded then included | No |
| **C9 Retire clauses + go-live runbook** | G16: remove the clause model, clause editor, clause import (expand-contract: stop using first, drop after); runbook; dry run end to end on a test gift with no real data | `contracts/`, admin page, tests, `docs/` | Sonnet build / Opus review; Haiku runs gates | Owner yes to the drop migration; owner settles O3; owner runs the runbook | grep proves the clause code is gone; `bursary_e2e` green | Yes (drop) |

**Why 9.** The money and identity fixes (C1-C3) come first because the 65 paid students make them
live the moment a gift is switched on. The document engine (C4) is the riskiest new technical piece,
so it comes before any screen. Back end and screens are split so each sprint stays reviewable. C9
is last because removing old code is only safe once nothing reads it. C1 and C3 can run side by side
(two builders) if wanted; they touch different files.

**Nothing waits for the lawyer (D9).** The owner has passed Section 10 to the lawyer, who fits the
Word file to our tag list. C1-C8 are built and tested on a dummy .docx shaped like the real one. Only
the go-live (C9 runbook) needs the lawyer's tagged Word file and sign-off.

**Go-live runbook (C9, owner runs it).** Lawyer signs off (TD-140) and returns the tagged Word file with
Willow Tree as Sponsor -> Willow Tree's party details entered -> at least one countersign holder given
the power -> the real template uploaded and deployed on the gift -> a read-only count of how many of the
65 pass the identity gate (lead's query) -> fix the records that fail -> complete a monthly payment run
-> switch the gift on the same day -> offer emails go, deadline starts -> the next run pays only signed
students.

## 9. Open questions for the owner

**O2. Where does the Word -> PDF converter run?** (needed at C4)
- A. Inside the API image (LibreOffice). One service, but the image grows by several hundred MB and every
  API start is slower.
- B. A small separate converter service that sleeps when idle (about RM0 a month at our volume).
- **Recommend B**; the C4 spike measures both first and reports the numbers before you choose.

**O3. How do the 65 paid students come in?** (needed at C9; planned as A until then)
- A. All at once: switch the gift on straight after a monthly run, all offer emails the same day.
- B. In batches of about 20, a week apart.
- **Recommend A**: one clear date, and the next run shows who has not signed.

**O5. Settled 12 Dec (D7):** one agreement date per gift, typed in the config.

## 10. Lawyer asks (passed on by the owner 12 Dec; wording is the lawyer's, D4; nothing waits, D9)

1. **Parties.** Willow Tree Berhad (202601048836 (1710931-P)) as the Sponsor, not an individual donor;
   the registered address to print.
2. **Tags.** Agree the tag list (Section 6), or let us insert the tags for the lawyer to approve. Clause 1
   points to student particulars in Schedule 1, which has no such section.
3. **Start date.** Paid students' agreements carry an earlier `[Date]`; the real signing times are on the
   record page. Confirm acceptable. "Effective Date" is defined but unused.
4. **E-signature.** Typed name + one-time PIN, for the student and Willow Tree's countersigner, valid
   under the Electronic Commerce Act 2006 (TD-140).
5. **Who signs.** Adults alone, parent only for under-18; is a witness needed for an online signature
   (if not, the block is dropped)?
6. **Key points.** The 14-point summary shown beside the agreement with a quiz to aid understanding:
   confirm it is fair to show.

## 11. Risks

| Risk | Mitigation |
|------|------------|
| Switching a gift on stops payment for all 65 paid students at once | O3 timing after a run; read-only count first; reminders; the run shows who is unsigned |
| Identity gate fails many students (records wrong, like application 731) | Count before go-live; admin worklist; fix records before the switch |
| A paid student declines or is withdrawn by a direct call | C1 paid-money guard on every path, server side |
| Word -> PDF looks different from Word (fonts, page breaks) | The real file embeds its fonts; the converter must honour them; preview is the real PDF; owner checks the preview before deploy |
| Converter makes the API slow or costly | O2 spike numbers first; separate service option |
| Lawyer's tags misspelt | Upload refused with the tag named; preview with sample data |
| Key points drift from the contract | Lawyer ask 6; quiz reviewed by the author |
| Sealed PDF changed later | Hash stored at sealing and shown on the record page; file read-only in storage |
| Backdated date read as a false signing date | The record page carries the real time of every signature; the backdate is only the agreement's start (lawyer ask 3) |
| No one holds the countersign power when needed | Deploy refuses without a holder; more than one holder recommended |
| Old contract version with the individual donor's IC and home address | Never stored in the repo or a fixture; tests use a dummy .docx |
| Real student data in an external e-sign trial | Not allowed; every test and dry run uses dummy data |
| Old July decisions now contradicted (clauses are the source; Word file not kept) | New decisions.md entries in C4/C5 name what they replace |

Translations (ms/ta) are drafted by agents and are never sent to the owner to check.
