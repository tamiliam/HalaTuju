# Contract Activation - Implementation Plan

> **DRAFT for owner review - nothing built; build starts after the release and the monthly audit.**

**Date:** 2026-12-11 · **Base:** origin/main d9f1193e2 · **Earlier plans:** `archive/2026-07-18-contract-module-plan.md`,
`archive/2026-07-19-contract-golive-transition-plan.md`

## 1. Goal

Turn the bursary contract on, one gift at a time, with the lawyer's own Word document as the contract.
Each student gets one sealed PDF: the lawyer's text with their details filled in, a signature page and a
record page. A paid student who has not signed gets no more payments until they sign.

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
- **Admin page.** `halatuju-web/src/app/admin/contracts/[id]/page.tsx`, tabs: config, clauses, quiz,
  schedule, preview, deploy.
- **Student page.** Award page with review -> quiz -> sign (`views/award.py` `StudentAwardView`).
  Accept and decline are refused by the server while acceptance is switched off (urgent fix, 10 Dec).

## 3. Gap list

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
| G13 | TD-NEW contract-signer-org: the signer is picked from the signer org's admins (Q1), not "any super" | M | [IDENTITY] |
| G14 | Parties = org + student (Q5); today the parent signs for every student as guarantor | M | [IDENTITY] |
| G15 | Tamil PDF clamp: say plainly the contract is English; key points + quiz in en/ms/ta | S | - |
| G16 | Retire the clauses tab, the clause model and the clause-splitting import (delete replaced code) | M | - |
| G17 | Cloud Scheduler jobs: signing reminders; the lapse job stays off until the cohort has signed | S | [MONEY] |
| G18 | Lawyer items TD-140 (wording + e-signature) and TD-152 (who the party is) | - | legal |

## 4. Owner decisions (final)

| When | Decision | Words (verbatim where quoted) |
|------|----------|------------------------------|
| 10 Dec 22:55 | New admin flow (slug contract-upload-final-version) | "We don't want to use the clauses tab. So there will be config, where you fill in the signatory details. Upload the final contract version. Upload key points for which quiz needs to be generated and then a preview and deploy. The schedule tab is fine." |
| 10 Dec 23:58 | Tags | "tags yes" - the lawyer's Word file uses tags from a FIXED system list; the system fills them from the checked profile, converts to PDF, adds a signature page and a record page; one sealed PDF per student; an upload with an unknown tag is refused. |
| Q1 | Signer | A dropdown of admins of the organisation that gives the scholarship (signer org); the chosen person signs for the org. |
| Q2 | Paid, unsigned | A paid student with no contract gets no more payments until they sign. |
| Q3 | Scope | The contract is turned on per gift. |
| Q4 | Deadline | The signing deadline starts at the offer email. |
| Q5 | Parties | Org + student; the org name is in the config; the lawyer must agree. |
| 10 Dec 16:10 | Identity gate (slug contract-identity-gate) | Before signing, the profile name + IC (and for under-18 the parent's name + IC) must match the documents. Worked example: application 731 (name on record wrong). |
| - | Timing | Build only after the current release and the monthly audit. |

Template source: HalaTuju Google Drive, "01 Administration and Legal / 01 BPB Donor-Student Agreement".
Master = "2026 June - BPB Student Agreement Final 280726.docx". Key points = the summary in
"... Final 280726 with Summary.docx".

## 5. The new admin flow

1. **Config.** Org name (the party), the gift, version, the signer (dropdown of the signer org's
   admins), notify emails, deadline days.
2. **Upload final contract.** The lawyer's .docx. The system lists every tag found; any tag not on the
   fixed list refuses the upload with the tag named. The file is kept, with its hash, and becomes
   read-only once submitted.
3. **Upload key points.** The summary (.docx or pasted text). Stored with the template.
4. **Quiz.** Gemini drafts questions from the key points (en/ms/ta); the author reviews, edits or
   regenerates. Same checks as today (3 options, one right answer, same in every language).
5. **Schedule.** Unchanged.
6. **Preview.** The real PDF, filled with sample data (never a real student), with the signature and
   record pages, so the admin sees exactly what a student gets.
7. **Deploy.** Checklist (contract uploaded, no unknown tags, key points, quiz, schedule, signer,
   lawyer vetting recorded), submit, a super deploys. Turning the gift's contract switch on is a
   separate, later step (the go-live runbook, Sprint C9).

**Fixed tag list (first proposal, lawyer to confirm):** student name, student IC, student address,
parent name, parent IC (under-18 only), institution, course, start date, award amount, payment
schedule, org name, signer name, signer title, agreement date, agreement number.

## 6. The student flow

1. **Offer email** (gift switch on) - "your award is ready to sign"; the deadline starts now (Q4).
   No email if the gift has no live contract (G4).
2. **Identity gate** - profile name + IC must match their IC document; under-18: parent's name + IC
   must match the parent IC document. A mismatch stops them with a plain reason and puts the case on
   the admin's list to fix (e.g. application 731: correct the record first).
3. **Read the contract** - their own filled-in PDF (English), with the key points in their language.
4. **Quiz** - from the key points, in their language.
5. **Sign** - student (and parent for under-18, see question O1), typed name + PIN.
6. **Org signer countersigns** - only the signer named in the template (a super as fallback, logged).
7. **Sealed PDF** - contract + signature page + record page (who, when, IP, PIN check, quiz pass,
   template version and hash); emailed and filed in Drive.
8. **Payments unblock** - the next run includes them (Q2).

## 7. Sprint roadmap (9 sprints, plus one check before C4)

Every sprint: one deliverable, under ~40 files, CHANGELOG + decisions entry, targeted tests while
building, the full suite once before push. "Owner yes" = a step only the owner can say yes to.

| Sprint | Deliverable | Files area | Model / review | Owner steps | Tests | Migration |
|--------|-------------|------------|----------------|-------------|-------|-----------|
| **C1 Safety fixes** | G1-G5: TD-534 email with the new date (en/ms/ta); paid-money guard on every award path; friendly text for the 403; no sign email without a live contract; every accept/decline path refuses when off | `sponsorship/`, `parent_call.py`, `emails/signing.py`, `views/award.py`, student award page + i18n | Opus / fresh Opus, max 3 rounds | Phone check: the 403 text | Guard matrix: paid app cannot decline, withdraw or re-accept by direct call; email waits for a template | No |
| **C2 Per-gift switch + payments gate** | G6, G7: a contract switch on the gift; payments D4-7 reads the gift; the platform switch stays as a master off-switch; deadline arms at the offer email | gift model, `payments.py`, `sponsorship/offers.py`, `signing_window.py`, gift admin toggle | Opus / fresh Opus | Owner yes to the migration; phone check of the toggle | Gift on/off matrix; payment run with one gift on, one off; 65-paid case simulated with no real data | Yes |
| **C3 Identity gate** | G12: one gate before signing - student name + IC vs their IC doc; under-18 parent vs parent IC doc (reuses `guarantor_identity_check`, `identity.compare`); admin worklist row | `identity.py`, `bursary.py`, new `contract_identity.py`, award view, admin list | Opus / fresh Opus | Phone check on application 731's case (read only) | Match / mismatch / missing-doc / minor / adult; 731-shaped fixture | No |
| **Check before C4** | Short-lived Sonnet agent reads the two .docx files: does the contract text match in both? Lists every field the text needs -> the tag list | Drive (read only), report back only | Sonnet, no review | Owner reads the report; lawyer tags the Word file | - | - |
| **C4 Converter spike + document engine** | G8 (back end), G9, G10: fill the tagged .docx (docxtpl), convert to PDF, add the signature + record pages (pypdf), hash; unknown tag refused | new `contracts/document.py`, `Dockerfile` or a small converter service, storage | Opus / fresh Opus | Owner picks O2 after the spike numbers; owner yes to any new service | Golden test with a dummy .docx (no real data); unknown tag; Tamil/Malay names on the record page; size and time measured | Yes (template keeps the file, its hash, key points) |
| **C5 Admin back end** | New flow end to end by API: config + signer dropdown (G13), upload final, upload key points, quiz from key points (G11), preview PDF, deploy checks | `contracts/` package, `views_admin` contracts, serializers | Opus / fresh Opus | Owner yes to the migration | Lifecycle by API; signer must be an admin of the signer org; cross-org 404 | Yes |
| **C6 Admin screens** | Stitch screens first (config, upload final, key points, quiz, preview, deploy), then the page; clauses tab gone | `admin/contracts/[id]/`, `lib/admin-api.ts`, i18n en/ms/ta | Sonnet build / fresh Opus review | Approve Stitch screens; phone check | jest per tab; browser walk-through with a dummy contract | No |
| **C7 Student signing** | Student flow steps 1-5: identity gate screen, read their filled PDF, key-points quiz, sign (parent for minors per O1); English notice in place of the Tamil clamp (G14, G15) | `views/award.py`, `bursary.py`, award page + quiz component, i18n | Opus / fresh Opus | Approve Stitch for changed screens; phone check | Sign as adult, as minor, stale quiz, gate refusal; mobile check | Maybe (party fields) |
| **C8 Countersign + seal + pay** | Steps 6-8: the named signer countersigns (not super-only); sealed PDF emailed + filed; payments unblock; signing reminders job (G17) | `views_admin/graduation.py`, `bursary.py`, `payments.py`, cron | Opus / fresh Opus | Phone check as the signer; owner yes to the Scheduler job | Wrong admin refused; seal hash matches the stored file; paid-unsigned excluded then included | No |
| **C9 Retire clauses + go-live runbook** | G16: remove the clause model, clause editor, clause import (expand-contract: stop using first, drop after); runbook; dry run end to end on a test gift with no real data | `contracts/`, admin page, tests, `docs/` | Sonnet build / Opus review; Haiku runs gates | Owner yes to the drop migration; owner runs the runbook | grep proves the clause code is gone; `bursary_e2e` green | Yes (drop) |

**Why 9.** The money and identity fixes (C1-C3) come first because the 65 paid students make them
live the moment a gift is switched on. The document engine (C4) is the riskiest new technical piece,
so it comes before any screen. Back end and screens are split so each sprint stays reviewable. C9
is last because removing old code is only safe once nothing reads it. C1 and C3 can run side by side
(two builders) if wanted; they touch different files.

**Go-live runbook (C9, owner runs it).** Lawyer signs off (TD-140) -> the real template uploaded and
deployed on the gift -> a read-only count of how many of the 65 pass the identity gate (lead's query)
-> fix the records that fail -> complete a monthly payment run -> switch the gift on the same day ->
offer emails go, deadline starts -> the next run pays only signed students.

## 8. Open questions for the owner

**O1. Does a parent still sign for adult students?**
- A. Parent signs (consents) only for under-18; adults sign alone. Matches Q5 (parties = org + student).
- B. Keep today's rule: a parent signs as guarantor for every student.
- **Recommend A**, if the lawyer agrees. It also removes the phone PIN and parent call for adults.

**O2. Where does the Word -> PDF converter run?**
- A. Inside the API image (LibreOffice). One service, but the image grows by several hundred MB and every
  API start is slower.
- B. A small separate converter service that sleeps when idle (about RM0 a month at our volume).
- **Recommend B**; the C4 spike measures both first and reports the numbers before you choose.

**O3. How do the 65 paid students come in?**
- A. All at once: switch the gift on straight after a monthly run, all offer emails the same day.
- B. In batches of about 20, a week apart.
- **Recommend A** (the July go-live plan's choice): one clear date, and the next run shows who has not
  signed.

**O4. Who may countersign if the named signer is away?**
- A. Only the named signer; to change the signer, deploy a new version.
- B. The named signer, or any super, with the reason logged.
- **Recommend B**, so a holiday does not stop payments.

## 9. Lawyer asks

1. Agree the parties are the org and the student, with the org name from the config (Q5); does this
   close TD-152 (named personal donor), and must the org be a registered body first?
2. Approve the fixed tag list (Section 5) and tag the Word file with it.
3. Confirm a typed name + PIN is a valid signature for this contract (TD-140, Electronic Commerce Act
   2006), and approve the signature page and record page layout.
4. Under-18 students: what the parent signs (consent or guarantee) - see O1.
5. Confirm the summary ("key points") is a fair summary and may be shown to students beside the contract.
6. The open points from the v2 review (TD-152 notes): clawback, "no other aid", publicity, CGPA 3.0 vs
   2.0, one-sided changes, the donor data notice.
7. English only as the binding text; may ms/ta key points be shown as courtesy?

## 10. Risks

| Risk | Mitigation |
|------|------------|
| Switching a gift on stops payment for all 65 paid students at once | O3 timing after a run; read-only count first; reminders; the run shows who is unsigned |
| Identity gate fails many students (records wrong, like application 731) | Count before go-live; admin worklist; fix records before the switch |
| A paid student declines or is withdrawn by a direct call | C1 paid-money guard on every path, server side |
| Word -> PDF looks different from Word (fonts, page breaks) | Same fonts installed; preview is the real PDF; owner checks the preview before deploy |
| Converter makes the API slow or costly | O2 spike numbers first; separate service option |
| Lawyer's tags misspelt | Upload refused with the tag named; preview with sample data |
| Key points drift from the contract | Lawyer ask 5; the check before C4; quiz reviewed by the author |
| Sealed PDF changed later | Hash stored at sealing and shown on the record page; file read-only in storage |
| Signer leaves the org | O4; signer change = new template version |
| Real student data in an external e-sign trial | Not allowed; every test and dry run uses dummy data |
| Old July decisions now contradicted (clauses are the source; Word file not kept) | New decisions.md entries in C4/C5 name what they replace |

Translations (ms/ta) are drafted by agents and are never sent to the owner to check.
