> Replaced on 17 Dec 2026 by docs/plans/2026-12-15-gopal-2-roadmap.md. Do not build from this file.

# Cikgu Gopal coach: the plan (DRAFT)

**Status: DRAFT, 11 December 2026.** Nothing here is built. No AI calls were run to write it.
It brings together the owner's rulings of 9 and 10 December 2026, given in the lead session.
Owner go to write it: "gopal a", 11 December 2026.

**Test drafts.** Branch `gopal-sprintA-draft`, head `ac169fe2714ddf0719e1287048b78d83e81e9493`, on origin. It sits on main, not on side/laptop.
- `docs/plans/gopal_sprintA_tests_draft.py`: one cause and one action; the extra subject (b); course vs offer letter (c); the slip_grade_uncertain wording.
- `docs/plans/gopal_sprintB_str_tests_draft.py`: STR advice by cause.

These tests fail on main by design, because they describe the work. The builder moves them into
`halatuju_api/apps/scholarship/tests/` and may rename the proposed names.

## The rule behind all of it (owner, 9 December 2026)

Gopal names **one cause** and gives **one action**. The owner's principle: query the facts, learn the exact
problem, give the right advice. There is no catch-all message. Advice to upload a document again goes only to the codes whose
cause IS the image (skewed, unreadable, wrong document). It never goes to a slip or offer-letter
mismatch.

## Sprint A (Sonnet build, fresh Sonnet reviewer)

1. **Tamil replies** (`td-new-gopal-tamil-language`). A Tamil-language student gets Gopal in Tamil
   that follows `tamil-style-guide.md`. Malay: HELP_PROMPT addresses the student as "anda".
2. **The Tamil term for "offer letter"** = **நுழைவுக் கடிதம்** (the owner's word, 9 December 2026). Today ta.json
   uses three other words in about 56 strings: சேர்க்கைக் கடிதம் 34, சலுகைக் கடிதம் 18, வாய்ப்புக் கடிதம் 4.
   - Change only the keys whose en.json value says "offer letter", and keep each inflection (நுழைவுக் கடிதத்தை, ...).
   - Strings about other letters stay as they are.
   - The help prompt's Tamil line names the same term.
3. **Reply length and the slip hint.** Gopal's reply is short: the cause, then the one action. The slip hint
   carries no second action.
4. **slip_grade_uncertain names the one subject.** Name the subject, say what was typed and what the slip
   reads, and point to the Malay band word on the slip (for example, Cemerlang Tinggi = A). Change the Profile only if it differs; otherwise
   the student is done. Never advise an upload.
5. **Extra subject (b), `slip_subjects_extra`.** Name each extra subject and the grade typed for it, and say the slip does
   not list it. One action: make the Profile match the slip.
6. **Course vs offer letter (c), `offer_pathway_mismatch`.** Name both courses (Profile and offer letter). One
   action: make sure the Profile course matches the offer letter. No "leave it", no upload.
7. **One action per code.** `help_engine.VERDICT_ACTION` holds each code's single sentence.
   `VERDICT_FIX_HINT` keeps tone only. `str_not_current` is left to Sprint B.
8. **Coach serve audit log.** One row each time Gopal's advice is served: the code, the subcode,
   the language, a cache hit or a new answer, and the time. **No reply text and no PII** (no name, IC,
   amount or document text). This log is how we will later see whether students stay stuck.

Gates: the targeted help tests while building, then the full API suite and `npm run gates` once before the push.
Phone check by the owner: a Tamil reply, plus the Tamil offer-letter warning on a phone screen.

## Sprint B (Opus build plus an adversarial review)

**STR advice by cause** (`td-new-str-not-current-subcodes`), as in the owner's table ("table yes",
10 December 2026).
- The verdict code stays `str_not_current`, because six engines read it.
- Gopal picks a subcode from the STR state plus the genuineness status. No name, IC or amount goes into the prompt.

| STR state | Gopal's one action |
|---|---|
| not_approved (under process) | Not approved; take the salary route |
| unconfirmed (approved, no current date) | Upload the Semakan Status page with Maklumat Pembayaran open, like the sample |
| wrong_type + genuine (a real STR page with no approval) | Take the salary route |
| wrong_type + not_str (not an STR page) | Upload the Semakan Status page, like the sample |
| wrong_type + suspect or unscored | As not_str: upload the Semakan Status page (owner, "gap 1", 10 December 2026) |
| rejected | Take the salary route |
| stale (an earlier year) | This page is from that year; upload this year's page with Maklumat Pembayaran open |
| future (a later year) | Upload this year's page |
| unreadable | Upload a clear screenshot of Semakan Status |

- **January** gets no special wording (owner, option 2). Maklumat Pembayaran is asked for anyway.
- **Known limit, read off the running services on 10 December 2026:** live genuineness runs the 1.1.0 prompt, because `GENUINENESS_MODEL` is not set.
  - So a SALINAN can score not_str and get "upload the Semakan Status page".
  - That is a two-step route, not harm: the new page reads not_approved, and the salary advice follows.
- **Income advice.** The same one-cause, one-action rule is applied to the income-route codes. Each cause and its action goes to the owner as a table before the build, as the STR table did.

Gates: the full API suite, an adversarial review before the push (money and eligibility advice), and the owner's
phone check before it goes live.

## After both sprints: the paid re-test

- Re-run the 60-call Gopal test set against the new prompts and compare it with the last run.
- It costs Gemini credit, so it **needs the owner's yes in the lead session at the time of the run**.

## Later, only if the audit log shows students stay stuck

`td-new-gopal-guided-followups`: fixed follow-up buttons under Gopal's advice, with **no free chat** (owner, "chat 1").
- It is not scheduled.
- It starts only if the Sprint A audit log shows the same student getting the same code again and again.

## Open owner questions (recommendation first)

1. **How long to keep the coach audit log?**
   - (A, recommended) 180 days, enough to judge the guided follow-ups.
   - (B) For the whole intake year.
2. **The SALINAN two-step route:**
   - (A, recommended) Leave live genuineness as it is and build Sprint B for the live path.
   - (B) First move live genuineness to the newer prompt, as a separate change with its own yes, so a SALINAN goes straight to the salary route.
3. **The paid re-test:**
   - (A, recommended) One 60-call run after both sprints.
   - (B) A run after each sprint, 120 calls in all.

## Rules for the builders

- Use they/them for every person. No student, parent or staff names, ICs, emails or phone numbers in code, tests or commits. Test data is made up.
- Paid calls only on the owner's word. Builders run no Gemini calls; the help seam is mocked in tests.
- Do not touch the lead-owned files (rulings.py, adapters.py, eval/replay/settings.py,
  prediction_metrics.py, ai_score.py, verdict_context.py).
