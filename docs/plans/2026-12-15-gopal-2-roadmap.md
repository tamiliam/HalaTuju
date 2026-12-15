# Gopal 2.0: the roadmap (DRAFT, waits for owner yes)

**Status: DRAFT, 15 December 2026.** Nothing is built. No AI calls were run to write it.
It replaces `docs/plans/2026-12-11-gopal-coach-plan.md`; every item of that plan is placed in a phase below.
Owner rulings it rests on: `docs/decisions.md`, 15 Dec 2026 "Gopal 2.0" (1A, 2A).

## Why

A student uploaded the back of their MyKad. The IC read took the card print "PENDAFTARAN NEGARA" as the name.
The code gave `name_mismatch`, and Gopal told the student to edit their profile name. That advice was wrong and harmful.

The cause is how Gopal works today:
- One shared prompt for every slot (`help_engine.HELP_PROMPT`).
- Gopal gets only the slot name, a problem code, a fix hint and the first name. It never sees the page or what was read.
- So Gopal cannot say "this is the back of the card". It can only repeat what the code guessed.

## What Gopal 2.0 does (the owner's picture: a teacher sitting with the student)

For every upload on the Documents page and in the Action Centre, Gopal does three things:

1. **"What is this page?"** It picks one kind from a closed list for that slot, for example
   `mykad_front`, `mykad_back`, `spm_slip`, `str_semakan_status`, `payslip`. If no kind fits, the answer is `unknown`.
2. **Compare with the slot card.** A slot card is a short, owner-approved file for one slot:
   - what a good document looks like, in plain words;
   - what must show on it (for example, the photo side, the name, the IC number);
   - the usual mistakes, each with one cause and one action;
   - the sample file for the slot (`halatuju-web/public/samples/*.svg`).
3. **One cause, one action.** Gopal says the cause in one sentence and gives one action.
   The action comes from the slot card. Gopal only puts it into friendly words, in the student's language (en, ms, ta).

**Unknown pages (owner, 15 Dec):** Gopal says it does not recognise the page. It says what this slot needs and what must show,
and it links to the sample. It stays helpful. The page goes to a staff list so that staff can teach Gopal later (G5).

Example for the MyKad back:
> "This is the back of your MyKad. I need the front: the side with your photo and your name. The number on the back matches your profile, so you have the right card. Turn the card over, lay it flat, take the photo with no glare, and upload it again."

## Fixed rules (from the owner's rulings)

- **What Gopal may see (1A):** the student's own uploaded page, what was read from it (fields and the stored OCR text), and the student's own profile.
  - Gopal never sees card bands, points, scores, reviewer notes or another person's data.
  - The stored OCR text (`ApplicantDocumentOcrText`, private table) gets one new reader: the Gopal seam. A pinned test names it, like the other allowed readers in `ocr_keep.py`.
- **Code decides, Gopal advises (2A):** the card colour and the submit gate stay in the code (`help_verdict.py`, `card_points*.py`, the gates).
  - `unknown` never blocks on its own.
  - Gopal's output cannot change any colour, field or score.
- **Gopal cannot invent an action.** A check after the AI reply makes sure the action is one of the slot card's actions.
  If not, the student gets the slot card's own words (the fallback). "Edit your profile" actions are allowed only when the code proves the page is right and the profile is wrong.
- **Text first, image only when needed.** Gopal gets the read fields and the OCR text. The page image goes to the AI only when the reads cannot settle "what is this page". At most one paid call per upload; replies are cached per document.
- **Providers:** Gemini only (Google). No MyKad or income page goes to any other host.
- **Logs:** one row per served reply: slot, kind, code, cause id, action id, language, cache hit, time, and "fixed on the next try" (yes/no). No reply text, no names, no IC numbers, no amounts, no page text.
- **Builders run no paid calls.** The AI seam is mocked in tests. Each phase ends with a paid test run that needs the owner's yes at the time.

## Phases

The project is in a freeze until v3.2.0 (about 21 Dec 2026). G1 starts after v3.2.0.
No hotfix for the MyKad back-of-card bug: it is fixed in G1 (owner "1b", 16 Dec 2026).

### G0: facts and slot cards (no code)

- **Goal:** know where students get stuck, and have owner-approved words before any build.
- **Scope:**
  - Slot inventory (done 15 Dec, see "Facts" below): 19 slots, their readers, codes and samples.
  - Read-only live counts of the most common problems per slot (see "Facts").
  - Slot cards for the first slots, by where students get stuck: IC and parent IC (one card), STR, payslip, water bill, electricity bill. Each card is a short table: kinds, must-show items, causes, one action each, sample.
- **Acceptance:** the owner approves each card's table, as with the STR table of 10 Dec.
- **Complexity:** small. Lead session plus one read-only helper.

### G1: the engine, plus the IC slot (Opus build, adversarial review)

- **Goal:** Gopal 2.0 runs for the IC and parent IC slots. The MyKad-back case gets the right advice.
- **Scope:**
  - Slot-card loader and format (one data file per slot, versioned like `MODEL_VERSION`).
  - Kind list per slot. For the IC: `mykad_front`, `mykad_back`, `other_card`, `unknown`.
    - Back-of-card check in code first: the card print "KETUA PENGARAH / PENDAFTARAN NEGARA" with no name line means `mykad_back`.
    - Card-print words (PENDAFTARAN, NEGARA, KETUA, PENGARAH) can never be read as a name (`vision/mykad.py`, `_MYKAD_HEADER_TOKENS`).
    - New code `ic_back_side`: amber, never red; one action, "upload the front".
  - New Gopal prompt: slot card + kind + code + own read + own profile. The action check and the fallback.
  - Unknown path: "I don't recognise this page", what the slot needs, and the sample link.
  - Serve log (no PII), with "fixed on the next try".
  - Tamil plumbing for every slot (the language map gains `ta`; Malay says "anda"). From old plan Sprint A items 1 and 3.
  - One action per code: replaces the old plan's `VERDICT_ACTION` idea (Sprint A item 7). The slot card holds the action.
- **Acceptance:**
  - Tests: MyKad front, back, other card, unknown, blurred, wrong person; each gives the right cause and action.
  - The action check rejects an invented action.
  - No band, score or note reaches the prompt (pinned test).
  - Paid test (owner yes): about 20 calls on test images.
  - Owner phone check: the MyKad back gives "upload the front" in en, ms and ta.
- **Complexity:** large.

### G2: income slots (Opus build, adversarial review)

Most students get stuck here (see "Facts"), so this phase comes first after the engine.

- **Slots:** STR, payslip, EPF, income support document, birth certificate, guardianship letter, and the parent IC income advice.
- **Absorbs** old Sprint B: the STR table by cause (owner "table yes", 10 Dec), and the income-route table that goes to the owner before the build.
- **Payslip name mismatch (212 cases):** the card says whose payslip the slot needs (which earner), so Gopal can say "this payslip is in another name" or "this is the right person, the read is wrong".
- **Keeps** the rule "documents decide the route" and STR precedence. Gopal advises; it never sets the route.
- **Acceptance:** tests per cause; paid test with owner yes; owner phone check before live (money advice).
- **Complexity:** large. May split into G2a (STR) and G2b (payslip, EPF and the rest).

### G3: bills and the slots with no read (Sonnet build, fresh Sonnet review)

- **Slots:** water bill, electricity bill, bank statement, photo, statement of intent, reference letter, and `other`.
  - Photo, statement of intent, reference letter and `other` have no read today. Their kinds come from one AI look at the page; their cards say what is expected.
  - `other` has no sample. Gopal says what the student was asked for (the request text) instead.
- **Acceptance:** tests; paid test with owner yes; owner phone check.
- **Complexity:** medium.

### G4: academic slots (Opus build, adversarial review)

- **Slots:** results slip, higher results (STPM, matriculation), semester result, school leaving certificate, offer letter.
- **Absorbs** old Sprint A items 2, 4, 5, 6: the Tamil term நுழைவுக் கடிதம், `slip_grade_uncertain` naming the one subject, the extra subject, and course vs offer letter.
- **Acceptance:** slot cards approved; tests per kind and cause; paid test with owner yes; owner phone check.
- **Complexity:** large.

### G5: the teach loop (Sonnet build, fresh Sonnet review)

- **Goal:** Gopal learns new kinds over time.
- **Scope:**
  - A staff list of `unknown` pages, by slot, with counts. Staff can open the page and pick or name its kind.
  - A new kind becomes a slot-card change that the owner approves. Nothing changes Gopal on its own.
  - A monthly report: per slot, how often the student fixed it on the next try.
  - If students stay stuck on the same code, the guided follow-up buttons (old plan, "chat 1": fixed buttons, no free chat) are proposed as a TD.
- **Complexity:** medium.

## Facts (G0)

### Slots in the code (survey, 15 Dec)

- 19 slots in `ApplicantDocument.DOC_TYPES` (`models/documents.py:22-64`). The Action Centre uses the same slots.
- Every slot except `other` has a sample in `halatuju-web/public/samples/` (STR has two).
- A "right kind of page" check exists for most read slots (genuineness `not_<type>`, `wrong_doc`). None for guardianship letter and bank statement. None for photo, statement of intent, reference letter and `other`, which have no read at all.
- The closest thing to a kind list today is `semester_doc_kind` (`vision/schemas.py:112-138`) and the STR `source_type`.
- No front/back detection for the MyKad. The name filter `_MYKAD_HEADER_TOKENS` (`vision/mykad.py:23-26`) lacks PENDAFTARAN, NEGARA, KETUA and PENGARAH.
- Raw OCR text is stored (`ApplicantDocumentOcrText`), but best effort: not every document is sure to have a row.
- No staff list of unrecognised uploads exists. `needs_officer_eye` is set after repeated failed tries on a request item (`views/document_attempts.py:68-83`).

### Live problem counts (read-only, 15 Dec 2026)

Production, through `BEGIN READ ONLY ... ROLLBACK`. Counts only.

| Slot | Uploads | Replaced rows | Wrong kind | Main stored problem |
|---|---|---|---|---|
| str | 897 | 530 | 44 | 38 of 43 open "needs officer eye" tickets are `str_not_current` |
| salary_slip | 1030 | 369 | 77 | `name_mismatch` 212; genuineness `suspect` 317 |
| water_bill | 633 | 245 | 75 | `name_mismatch` 65, `wrong_doc` 31 |
| electricity_bill | 653 | 241 | 56 | `name_mismatch` 47, `address_mismatch` 25 |
| parent_ic | 955 | 166 | 24 | card print read as a name: 10 |
| offer_letter | 841 | 138 | 84 | `name_mismatch` 12 |
| results_slip | 754 | 85 | 17 | 741 of 754 `ok` |
| higher_results | 575 | 83 | 6 | mostly `ok` |
| ic | 803 | 76 | 7 | card print read as a name: 3 |
| epf | 284 | 45 | 101 | `name_mismatch` 58 |

What this tells us:
- Students get stuck most on **income pages**: STR, payslip, the two bills, parent IC, EPF.
- Academic slots mostly pass.
- The MyKad card-print bug is real but small: 13 cases (3 student IC, 10 parent IC), all in the last 90 days.
- So the phase order puts income before academic.

## Old plan open questions: defaults taken

- Log retention: 180 days (the old plan's recommendation).
- SALINAN two-step route: build for the live genuineness path (the old plan's recommendation).
- Paid re-test: one run per phase, as each phase changes different slots.

## Rules for the builders

- Use they/them for every person. No student, parent or staff names, ICs, emails or phone numbers in code, tests or commits. Test data is made up.
- No paid calls. The AI seam is mocked.
- Do not touch the lead-owned files (rulings.py, adapters.py, eval/replay/settings.py, prediction_metrics.py, ai_score.py, verdict_context.py).
- Never re-extract live documents from a local checkout.
