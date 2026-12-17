Status: done / archived 17 Dec 2026 (moved from docs/plans/ by the old-plan sweep). Corrections: OCR-16 is DORMANT (`GENUINENESS_MODEL` unset on live, rolled back 30 Nov); OCR-18 is done and closed (UMS lane 29 Nov, TNB photo lane 6 Dec, EPF failed Gate 1 on 6 Dec at 89.8% against 98%); OCR-15 capture and census ran 29 Nov (94 of 94 checkable right); TD-1005 is fixed in code (the blocker is Gate 1).

Two follow-on owner steps (said by the owner in the station session, 17 Dec 2026):
- **OCR-21** (owner ruling OCR-1): a paid 34-doc re-check on the live default genuineness path after v3.2.0, before CK2-25 and TD-1162. Needs the owner's yes to spend.
- **OCR-22** (owner ruling OCR-2): after OCR-21, the owner spot-checks the 7 docs (free); then OCR-16 gets a prompt sprint or is dropped. No OCR-16 flip before CK2-25 and TD-1162 land. Retiring `FLASH_25_CASCADE` is a sprint (Opus build, paid eval, MODEL_VERSION bumps, phone check), not a small change, because it sits on the live default genuineness path.

# HalaTuju: OCR first, AI as the fallback, and retiring Gemini 2.5 (roadmap)

**Status:** APPROVED by the owner, 18 Nov 2026. The owner also said yes to **way C** (keep each new upload's OCR text from now on), to start at once as **S0b**. Q1(a) (the one-off live capture, way B) is still open.
**Format:** `Settings/_workflows/implementation-planning.md`.
**Read from:** main 1956e5866, plus the branches `reader-260` (offer reader 2.6.0, 9be194f1a) and `offer-course-proof` (7fee23c0e). The live database was read only, and only for counts.
**No personal data appears in this file.**

---

## 1. What the owner asked for, in one paragraph

Read documents with OCR text and fixed rules first, and use AI only when the rules cannot answer with confidence. Set a measured **threshold** that decides which way each document goes. Start with university offer letters: there are only about 20 public universities, and we now hold more than 400 letters. Match each letter's university and course against the catalogue, the way we already do for Poly, Matric and Form 6. The 2.6.0 reader (a stricter schema plus one 3.8 retry) is the **immediate fix**. Once rules are reliable, it becomes the fallback step. Gemini 2.5 has a retirement date, so nothing may rely on it in the long run.

**Owner rule on course codes (18 Nov):** "The course code is an additional information only, and could be used." A printed UPU code is **supporting evidence, never a requirement**. A letter that names the course without a code can still match.

---

## 2. Phase 0: the free dry run (Sprint 0)

### Is the OCR text of live documents stored? **No.**

- `applicant_documents` has no OCR-text column. It holds only `vision_fields` (JSON), `vision_nric`, `vision_name`, `vision_address` and `read_state`.
- `field_extraction._store_field_read` writes the answer fields. It never writes the text they came from.
- The only `text` key in `vision_fields` belongs to the 135 statements of intent, which are typed by students and are not scans.
- An SPM slip whose parse fails keeps its word boxes for diagnosis (`_slip_ocr_diag.capture`). That is a partial exception, and only for failures.
- The project memory already says so: "The OCR text of offers is NOT stored (only vision_fields.fields)."

So a dry run "on the stored OCR text of live docs" is not possible today. The cheapest ways to get the text, in order:

| Way | What it gives | Cost | Needs |
|---|---|---|---|
| **A. The local eval corpus (use first)** | **Offer letters:** 287 (286 with `ocr.txt`), 287 hand-checked expected answers (`offer_expect`), 287 stored replays, 216 fresh 2.6-era reads. **SPM slips:** 98 cached. **Electricity bills:** 90. **Salary slips:** 99. **Water bills:** 28. **STR / birth certificate:** 28. **EPF:** 13. | **Free.** No model call and no fetch. | Nothing |
| **B. Capture live text without AI (a read-only job)** | For live documents the corpus lacks: **parent ICs (none in the corpus)**, TNB bills beyond the 90, EPF beyond the 13. A digital PDF's own text layer is free. Photos and scans go through Cloud Vision OCR at one call per page (the same method as `capture_ocr.py`). This is **not a Gemini call**. | About 1,100 pages. The first 1,000 a month are free, then about US$1.50 per 1,000, so **US$0 to US$2**. | The owner's yes (it downloads stored files: **Q1**) |
| **C. Keep the text from now on** | On each new read, store the OCR text in a private column that is deleted with the document. Future dry runs then grow for free, and drift can be watched. | Free to run. One additive migration. | The owner's yes on keeping the data (**Q1**) |

### What Sprint 0 builds

- **The tool:** `halatuju_api/eval/ocr_first_dryrun.py`. It uses only the existing pieces: `offer_parse*`, the new university parsers as they arrive, `offer_course_match.match_offer_course`, `doc_parse` / `doc_parse_epf`, the slip parser and `offer_read_check`'s scorer.
- **Its input:** cached OCR text (way A, later B or C).
- **What it compares against:** two answers:
  1. the hand-checked expected answer (`offer_expect`), where one exists. **This is the truth.**
  2. the stored AI answer from the replay, which shows agreement only. The AI is not the truth.
- **Its output:** counts only, with no names or ICs.
  - **Agreement %** per document type and per issuer (offer letters: per university; bills: TNB format A or B; EPF layout).
  - **A per-field breakdown**, using the existing scorer's buckets: exact / blank_correct / missing / wrong / extra. The core offer fields are name, IC, institution, programme, intake and reporting date. The course match is scored separately: unique / none / refused.
  - **A lane table:** which (type, issuer) pairs pass the threshold below, which fail, and why.
- **It uses the held-out split** (`offer_split`, about 90 letters). Rules are tuned on the dev split and judged on the held-out split.
- **Complexity:** medium. **Paid calls:** none.

### The proposed THRESHOLD rule (two gates; both must pass)

**Gate 1, per lane: is this (doc type, issuer) allowed to use rules alone?** Run on the held-out dry run:
- **Sample size:** at least 20 documents in the lane. A smaller lane stays on AI until it grows. Sample size counts only documents the rules locked.
- **Core-field agreement:** at least 98% exact or blank-correct against the hand-checked answer.
- **Zero WRONG** on name, IC, institution and course. (A blank is acceptable, because the document then goes to AI. A wrong value is not acceptable.)
- **Course match:** never wrong. "A wrong course_id is worse than none" still holds: a course is set only when exactly one course qualifies.
- **Switch:** each lane has its own switch (a setting) and starts **off**. It is turned on only in a publish the owner has approved.

**Gate 2, per document: is THIS document trusted to rules alone?** Every condition must hold, or the document goes to the AI fallback (the 2.6.0 reader):
1. The parser recognises the layout (its markers lock).
2. Every required field is filled. For offers: name, IC, institution, programme, intake, and a reporting date or the "to be announced" wording.
3. The IC guard passes (`offer_ic.guard_nric` against the profile).
4. The catalogue match is **unique**, for both the institution and the course. A printed UPU code counts as extra evidence only.
5. The values make sense: dates fall in the intake window, and the issuer is one of the 20 public universities.

**Every read records** `capture: 'deterministic'` with a `rules_lane` and the reason it went to AI when it did. That lets LL1 (the learning loop) count each lane's later reviewer overturns. **A lane is switched off again** if reviewers overturn more than 2% of its facts in a month.

**Optional shadow check (Q2):** for the first month, every 10th rules-only document also gets the AI read, kept for comparison only. That is about 30 calls a month, roughly US$0.15.

---

## 3. Sprints in priority order

### Sprint names (owner, 21 Nov 2026)

Every sprint now has one name: **OCR-** and a number. The number is the run order, done sprints included. The old names stay in old commits, notes and CHANGELOG entries; this table matches them. The sections below keep their old order and carry both names.

| New | What it is | Old name | State (23 Nov) |
|---|---|---|---|
| OCR-1 | The dry-run harness | S0 | Live 19 Nov |
| OCR-2 | Keep the OCR text of each new upload | S0b | Live 19 Nov |
| OCR-3 | The SPM slip gate fix | S4 | Live 19 Nov |
| OCR-4 | The visible page judges | S-visible | Live |
| OCR-5 | TNB bills and EPF statements, rules first (switched off) | S6 | Live, lanes off (OCR-18 switches them on) |
| OCR-6 | PDF safety fixes: the render gate, the blank-page guard, the pdfium child timing, the pypdf 6.21.4 test fix and the install-pin check | D1 + fix-pypdf621 | Live 21 Nov 16:00 |
| OCR-7 | Small jobs after OCR-6: the synthetic hostile PDFs saved as tests, the hidden-object TD row brought up to date, the pin check's review notes | (none) | Live 23 Nov 21:00 |
| OCR-8 | UMS offer letters, rules first | S1 + S1c | Live 23 Nov 21:00, lane `ua:UMS` off (OCR-18 switches it on) |
| OCR-9 | The ink check (a matched word must show real ink) and the Asasi rule | S-visible 2 | Live 23 Nov 21:00 |
| OCR-10 | SPM slips off 2.5 | S5 | Live 23 Nov 21:00 |
| OCR-11 | An all-empty AI answer means "cannot read" | Blank-gap 1 | Live 23 Nov 21:00 (debt TD-701 follows) |
| OCR-12 | The hidden-object fix (a wrong object generation must not hide an object from the gate) | the gen fix | BUILT 24 Nov; 3 review rounds + owner-chosen fixes (0x80/0xff white space, '#' name escapes); census 12 of 870 to Vision; head 289953f4b, awaits landing |
| OCR-13 | The next four universities | S2 | Phase 1, the UiTM reader and the UUM reader BUILT 26 Nov (lanes off). UiTM held-out locks 1 of 9 (3 of 18 all splits, 0 wrong) against the 20 needed, so it stays AI. UUM (owner's 26 Nov decision "Lock without IC", UUM only): 0 held-out letters; all splits 4 of 4 lock, 0 wrong guarded fields (intake answers open, TD-761); owner sample 20 of 33 lock, 0 of 43 non-degree letters. UM reader BUILT 26 Nov (lane off, IC guard as usual): held-out 1 of 3 locked, all splits 2 of 9, 0 wrong; owner sample um/ 2 lock, 2 UM Asasi letters refuse. UPSI reader BUILT 26 Nov (lane off; owner's "Same as UUM": no IC, the matric never stored): held-out 2 of 4 locked, all splits 2 of 7, 0 wrong; owner sample upsi/ 12 of 30 lock, 0 in the non-degree folders. All four readers built; none reaches Gate 1 |
| OCR-14 | The remaining public universities | S3 | To build |
| OCR-15 | The parent IC | S7 | Phase 1 BUILT 27 Nov (branch ocr-15-parent-ic): the IC and parent IC read now keeps its Vision text (ocr_keep, no new call); the one-off `capture_parent_ic_text` command (Cloud Vision only, dry run by default, limit and cost cap) is built and runs on production only after the owner's yes (platform meter rows, a progress line every 50, stops on 5 Vision service errors or 5 failed fetches in a row). Jobs, dry run then capture: `gcloud run jobs execute release-decisions --region asia-southeast1 --wait --task-timeout=3600s --args=manage.py,capture_parent_ic_text --account tamiliam@gmail.com --project gen-lang-client-0871147736`, then the same with `--args=manage.py,capture_parent_ic_text,--run,--limit,600,--max-cost-usd,1.00`. `jobs execute` has no `--max-retries`; the job keeps `maxRetries: 1` (safe: a retry skips what is stored; for none, `gcloud run jobs update release-decisions --max-retries 0` before and `--max-retries 1` after, see CHANGELOG). Phase 2 part A BUILT 29 Nov (branch ocr-15-parent-rules): a parent's card asks the AI only when one of its own free checks fails (`vision/parent_ic_checks.py`: 12 digits, one number, date, place code, not the student's, 15 to 75 years older, sex against marker and tag, name against that parent's reference names); dry run 32 of 40 accepted on the number checks; the wrong-number gate is NOT MEASURABLE locally (none of the 32 has the AI's own stored reading to compare with, and the stored number on a parent card is the free read itself), so it moves to the production capture (way B). Live census 29 Nov (read-only): 401 of 631 accepted, 119 with an AI reading, 1 WRONG number (a misread birth-year digit): gate NOT MET. Fix, rules 1.1.0: the number must also equal, exactly, the number on a separate document of the same member (the birth certificate, the member's own salary slip / EPF, the STR for the earner); none or one that differs goes to the AI. Local dry run 21 to 30 of 40 still accepted, 0 disagree. Review BLOCKER fix, rules 1.2.0: the 1.1.0 "different storage path" test never fired, so a source now counts only when its Layer-1 verdict is exactly genuine (none yet = not), it is not the card's own file (same size and content type, or an unknown size) and its kept text is neither the card's own text nor a MyKad face; local dry run 5 to 7 of the 32 still accepted, 0 disagree (most local proofs carry no verdict). Waits for the live census re-run through the new code (it must fetch each source's authenticity status, size, content type, storage path and kept OCR text) (gate: 0 wrong among accepted). Next: part B (the name against the student's parentage marker, in the verdict) |
| OCR-16 | The genuineness jobs off 2.5 | S8 | BUILT 28 Nov (branch ocr-16-genuineness), setting OFF: the four checks go through `genuineness/ai_model.ask` behind `GENUINENESS_MODEL` (unset = the 2.5 cascade as before; a 3.8 Flash name = 3.8, required keys checked, closed verdict enum, one retry, still malformed = no signal). Versions ic 1.1.0, supporting_doc 1.1.0, sample_stamp 1.1.0, results_doc 1.37.0. The paid eval `eval_genuineness_38` (writes nothing, platform meter rows, dry run by default, `--run` needs `--limit` up to 400 and `--max-cost-usd` up to 5.00, stops on 5 service errors or 5 failed fetches in a row) runs on production only after the owner's yes: `gcloud run jobs execute release-decisions --region asia-southeast1 --wait --task-timeout=3600s --args=manage.py,eval_genuineness_38 --account tamiliam@gmail.com --project gen-lang-client-0871147736`, then the same with `--args=manage.py,eval_genuineness_38,--run,--limit,240,--max-cost-usd,2.00` (add `,--fake-ids,<ids>` for typed fakes and `,--sample-fake-ids,<ids>` for SAMPLE-stamp fakes; the hard ceiling stays 5.00; US$0.008 a call is an ASSUMED upper bound, since 3.8 Flash has no price row, and reported tokens are charged when they come to more). Gate: the last line reads GATES MET, i.e. every count on the GATES line is 0 per check (new not-genuine on any reviewer-accepted doc, genuine on a known fake, for the slip a marker lost on an accepted slip, and a known fake left unanswered for any reason, ids shown), and no known fake is left that no chosen check reads. Slips with no stored text are listed as not gated. Then the lead sets `GENUINENESS_MODEL` on the api service after the owner's yes |
| OCR-17 | The remaining 2.5 cascade tails | S9 | Built 28 Nov (branch ocr-17-tails, not pushed) |
| OCR-18 | Switch on the rules lanes that pass Gate 1 (UMS first, then TNB and EPF) | (lane switch) | Added 23 Nov (owner: unpause); runs after OCR-12 |
| OCR-19 | PISMP offer letters, rules first | (deferred in S2) | Built 27 Nov, lane OFF (offer_parse 2.8.0): 3 of 9 owner samples lock, 0 wrong (owner fork 1 = A: the template's conditions list pinned by digest and excused once in place); review round 1 fixed (free text pinned by digest, second date / campus refuse); old layout, scan and photos stay AI; lane count via the dry-run lane table, run only when a new intake or gift opens (owner, 6 Dec). **Owed BEFORE the lane goes on:** (1) a closed IPG campus list from the owner (r1 campus fork = B for now; the wrapped-campus tripwire is now `test_known_gap_a_wrapped_campus_still_reads_short`). **Built 1 Dec (offer_parse 2.10.0, branch ocr19-owed, lane still OFF, needs review):** (2) the subject list is closed to the catalogue: the 19 subjects the non-ELEKTIF PISMP catalogue names name (7 non-catalogue subjects dropped: a specialism outside the list does not lock); a test derives them from `courses.json` and fails when the catalogue moves; the live course match (`offer_pathway.pismp_courses_for_bidang`) is unchanged; (3) review r3 should-fixes: a word outside every subject phrase must be a filler (BAHASA TAMIL DAN CINA refuses; still 66 of 73 catalogue names read), DAN in a campus name refuses (campus only), the tripwire renamed. Review round 1 (FAIL) fixed: KHAS, KEBANGSAAN, KEDUA, MENENGAH and BAHASA are fillers only in context, campus join words AND / SERTA / DENGAN / & refuse; refuses more only against 2.9.0 (tested). Owner-sample count rerun: same 3 of 9 lock, identical fields, 0 wrong. Review round 2 = PASS WITH NITS |
| OCR-20 | Annotations painting over text (the "sticker" gap) | OCR-12 review round 2 | Added 24 Nov (owner: new item, after OCR-12, before OCR-18 step 1); BUILT 24 Nov (d6b6e0ea9); review round 1 (25 Nov) fixed: a key named twice let pypdf and pdfium read different /Contents or /Annots (the file is now refused), pdfium now judges blank pages too, and the SPM `words` op checks its own page; review round 2 (25 Nov) fixed: pypdf's lenient dictionary, array and name reads (null key, skipped key, partial read, unclosed array, names of 128+ bytes) now refuse the file, and an XObject with /OC fails pdfium's paint check and the `words` op; review round 3 part 1 (25 Nov) fixed: content-stream bytes the two readers tokenise differently (0x80 / 0xFF / 0x0B, unknown operators, odd string escapes, a comment or string open across /Contents streams) hide the page; round 3 part 2 (25 Nov, H4-H6) fixed: a wrong /Length or glued stream keyword refuses the file, null/true/false must end at white space or a delimiter, and /ActualText makes the SPM words op return no words. Round 3 is fixed in 2 parts; round-3 short check done (25 Nov): 7 of 8 closed, H5 (0x0B and other white-space bytes the readers disagree on inside a reference) fixed with tests only per owner 25 Nov (part 3) |

OCR-18 and OCR-19 were added on 23 Nov, and OCR-20 on 24 Nov, so their numbers do not show their run order. The run order below does.

### Run order from 23 Nov (owner: unpark and unpause everything, 23 Nov)

1. **TD-702** (the PDF gate counts pypdf's whole-file searches). Built, reviewed twice, full suite green. Live 23 Nov 21:00 (owner yes).
2. **TD-710** (three more crafted PDF shapes: one lookup-work budget in `GateReader`). Building. Adversarial review and a census before and after. Same code and same risk as TD-702, so it goes first (lead, 23 Nov).
3. **OCR-12** (unparked). The new design builds on TD-702 and TD-710's `GateReader`, not on the round-4 rebuild walk: a number the gate uses must resolve to one object only, and that rule is charged against the same lookup budget. Round 4's repros (B1 shapes) are its first tests. A fresh limit of 3 review rounds. It must land before any lane goes on, because a hidden object is how a doctored letter could pass a rules lane.
4. **OCR-20** (the "sticker" gap, found in OCR-12 review round 2). An annotation is drawn over the page, so text under it may not be what the reader sees. Owner's strict rule: a page whose `/Annots` holds anything but a `/Link` with no `/AP` has no exact text layer, so it goes to the pictures (Vision). Read through the metered `GateReader`. This rule judges the /Annots pypdf reads; on its own it does not make `first_page_drawn` lose every page an annotation paints over. Review round 1 closed the gap where pypdf and pdfium read different /Annots or /Contents: a key named twice refuses the file, pdfium judges every page (blank ones too), and the SPM `words` op refuses a page it does not draw in full. Adversarial review before landing. It must land before any lane goes on, for the same reason as OCR-12.
4b. **TD-740** (text placed off the page by a plain `cm` or `Td`: pypdf reads it, pdfium does not draw it, page 1 still counts as drawn). Owner: new item, after OCR-20, before OCR-18 step 1 (25 Nov). Built 25 Nov (branch td-740-offpage, not pushed): a text object past the page box pdfium draws hides the page (refuse); 6 genuine fixture files lose their text layer (owner chose STRICT, 25 Nov: accepted). Fresh review next.
5. **OCR-18, step 1: the UMS lane on.** Gate 1 is already met on held-out letters (22 of 33 locked, 100% agreement, 0 wrong; the threshold is 20 letters). Re-run the dry run on main first. Then `OCR_FIRST_LANES=ua:UMS` on the api (`--update-env-vars`) in its own release-train batch, with the owner's yes and a phone check: one UMS offer reads "Exact" with the right course, one non-UMS letter is unchanged. The lead sets the variable; the OCR lane never does.
6. **TD-701 and the OCR-9 spacing notes** (small; one builder; they can run beside OCR-18).
7. **OCR-18, step 2: the TNB and EPF lanes.** Each lane goes on only if its dry run passes Gate 1 (at least 20 held-out documents, 98% agreement, 0 wrong). A lane short of 20 stays off and is listed with its count.
8. **OCR-13**, then **OCR-14**. Each new lane goes on at the end of its sprint if it passes Gate 1, in the same way as step 5.
   - **What a lane writes blank over an earlier AI read (OCR-14 review r2, `offer_exact.NEVER_READ`).** Only fields the lane never reads by design: `ua:UNIMAS` writes `reporting_date` and `reporting_date_label` blank (UNIMAS prints no reporting date); `ua:UMK` writes `offer_date` blank (its head date is a print date); `ua:UiTM` writes `offer_date` blank (UiTM prints none; UiTM is an OCR-13 lane, so switching it on blanks an AI offer date the old merge kept). Every other lane (`ua:UMS`, `ua:UM`, `ua:UPSI`, `ua:UUM`, `ua:UTHM`, `ua:UKM`, `ua:UTeM`, `ua:USM`, `ua:UniSZA`) and every other field keeps merge-preserve: a blank date keeps the AI's. The IC on the no-IC lanes (`ISSUER_PRINTS_NO_IC`) and the `OWNED` keys are written whole on every lane, as before.
9. **OCR-19** (PISMP offer letters). The same method as the universities: the owner's exact words from 5 sample letters, then the layout reader, then Gate 1. If fewer than 20 letters exist, it ships with the lane off; the lead counts its letters when a new intake or gift opens (owner, 6 Dec: no monthly check).
10. **OCR-15**, **OCR-16**, **OCR-17**, as planned.

A lane is still switched off again if reviewers overturn more than 2% of its facts in a month (section 2).

### Close-out (OCR lane, 3 Dec 2026)

The table above keeps its 23 Nov states. This section is the final state. "On main" means the commit is on the live head c8b16e764 (live 3 Dec 20:58). A lane that is OFF reads nothing until the lead sets `OCR_FIRST_LANES` with the owner's yes. This note does not record live env values; the lead owns them.

**Done and on main**
- OCR-1 to OCR-11: live (see the table).
- OCR-12 (one object per number in the PDF gate), OCR-20 (annotations), TD-702, TD-710, TD-740: on main.
- OCR-13: the UiTM, UUM, UM and UPSI readers, lanes OFF. None reaches Gate 1.
- OCR-14 and OCR-14b: the readers for the remaining public universities (with UMPSA and UniMAP), lanes OFF.
- OCR-15: phase 1 (the parent IC text is kept; `capture_parent_ic_text` is on main) and phase 2 parts A and B. The parent IC capture RAN on 29 Nov (corrected 6 Dec; this line said "NOT run"): release-decisions-8g86p (600 tried, 592 stored, 8 read failed, up to US$0.90) and release-decisions-g9ww2 (30 tried, about 21 stored, 9 read failed, up to US$0.045). About 620 of 629 parent ICs then had text; 9 cannot be read by Vision.
- OCR-16: on main. Owner decision: DORMANT. No more work in this roadmap.
- OCR-17: the 2.5 fallback tails retired.
- OCR-19: the PISMP reader, lane OFF.
- The rebuild-hidden fix (TD-REBUILD-HIDDEN, offer_parse 2.10.1) and the EPF text capture (TD-886 discloses H1): in the 16:00 head c8b16e764.

**Built, waiting for the train (branch `ocr-join-1600`, head 169edf7eb, not pushed)**
- The OCR-19 campus list (offer_parse 2.10.2), TD-827 BOM (2.10.3) and OCR-18 step 2 S6, the TNB fixes (electricity_parse 1.2.0, items 1 to 5). The stack fix b97abbe98 is on top (TD-841).
- The income-train work (income Sprint 1 and 1b, the SPM slip guard 2), merged as d0abe6b5b.
- Plan: the 16:00 train on 4 Dec, after the 11:00 train. Before that: one rebase on the live head, then one full API run and one web gate run. Both trains need the owner's yes.

**Waits for the owner or the lead**
- Owner phone checks after it is live: S6 item 3 (Tarikh Bil), S6 item 5 (Express Payment is not a bill), TD-827 BOM, and the income items (payslip decline note, Important/Useful order, Check 1 re-ask in English, SPM slip guard).
- The EPF paid capture run: only after it is live AND the owner says yes at run time. A dry run first, then `--run --limit 160 --max-cost-usd 0.24`. **DONE 5 Dec 2026** (lead, on the owner's direct yes; job release-decisions, image 094854e65): the dry run found 235 live statements, 75 already stored and 160 to read. The run tried 160: 156 stored, 2 failed to read and 2 had no text. It used 83 Vision units (the rest were digital PDFs read from their text layer), which cost at most US$0.1245. The 4 misses are bad files, not a fault, so there is no follow-up.
- OCR-18 lane switches (UMS first, then TNB and EPF, then any OCR-13, OCR-14 or OCR-19 lane that passes Gate 1): the lead sets them, with the owner's yes and a phone check. The TNB 20-document gate passed on 3 Dec (owner chose A for the truth keys).
- EPF Gate 1 (6 Dec 2026, local, US$0, the TNB method): two blind markers keyed the 40 local EPF files (28 are real statements, all held-out; 134 cells agreed, 6 in doubt). The relaxed switch (`OCR_FIRST_EPF_RELAXED_ENABLED`) changes NO read on this corpus: ON and OFF score the same. Result: FAIL, 193 of 215 cells right (89.8%), 1 wrong name (a photo whose OCR text drops a letter). The other misses: the employer field holds the parent's IC number on 11 statements (on 4 of them the "000000000" no-employer proof is lost), 2 statement dates fall back to the year, and 1 date is junk. These misses are in the EPF reader that is ALREADY live (rules first, no switch). They go to the lead as TD candidates. The relaxed switch stays OFF. The OCR-18 lane work is closed.
- OCR-15: the `capture_parent_ic_text` run and the live census of rules 1.2.0 (gate: 0 wrong among accepted). Corrected 6 Dec: both were DONE on 29 Nov. The capture is described above. The census on the chosen head (1.2.1 with the veto) found 268 of 622 accepted and 94 of 94 checkable right, after the owner's look at doc 7110. Nothing is owed. A free dry run (`capture_parent_ic_text` with no flags) shows any parent IC still without text; a second paid run only re-tries files Vision could not read.
- Income Sprint 2 and Sprint 3 are PARKED. They belong to the Income roadmap, which starts after this roadmap closes.

**Debt handed to the lead (TD rows)**
- On this branch: TD-841 (OCR-19 open items), TD-857, TD-886 (EPF capture H1), TD-897 to TD-900 (S6).
- Numbered by the lead, rows not on this branch: TD-896 (a test flake), TD-904 (the mobile-check sandbox-index cross-check race; not fixed here).

**OCR-11 and OCR-12 build now, alongside OCR-8 to OCR-10 going live** (owner, 21 Nov; at most 2 builders). OCR-11 changes the verdict, so it needs an adversarial review and the owner's phone check. OCR-12 starts from the round-5 reviewer's design: refuse a file where a number used in the gate walk has more than one distinct object (one set per number, stop at 17). It gets a fresh limit of 3 review rounds. TD-689 is debt, not an OCR sprint; it keeps its TD number.

**Dependency (from the coordinator, 18 Nov):** the offer-letter sprints (S1 to S3) build on the branch **`offer-course-proof`** (7fee23c0e). That branch already contains reader 2.6.0 (`reader-260`) and the new bracket-menu rule in `offer_course_match.py`: a letter that names only the course can match a catalogue "[a / b / c]" menu course, either on the base name alone or on the base name plus exactly one listed option, and a printed UPU code is extra evidence. **S1 starts only after that branch is merged to main.** If it is still on a branch when S1 begins, S1 is cut from it and rebased later.

**Order:** the owner's value × sample size × feasibility. S0 comes first, because every later gate needs it. **S4 (the slip gate) touches different files from S1 to S3, so it can run alongside them** (at most 2 builders).

### OCR-1 (was S0): the Phase 0 dry-run harness (free)
- **Goal:** measure, per lane, how often rules alone already agree with the truth.
- **Scope:**
  - `eval/ocr_first_dryrun.py` (new) and `eval/README.md`.
  - The lane-threshold function, as a pure function: `scholarship/ocr_first_gate.py` (new). It decides yes or no for a lane from the dry-run counts and is reused by S1 onwards.
- **Tests:** `test_ocr_first_gate.py`, covering threshold edges (19 vs 20 documents, 97.9 vs 98%, one WRONG). Plus a harness smoke test on 3 synthetic fixtures, with no personal data.
- **Gate:** it runs on the corpus with no network, and the lane table is produced.
- **Stays AI:** everything (it is measurement only).
- **Complexity:** medium.

### OCR-2 (was S0b): keep the OCR text of each new upload (way C; owner's yes, 18 Nov)
- **Why:** without the text, the learning loop cannot re-test new rules on live documents for free. With it, the dry-run set grows by itself and drift can be watched.
- **Scope:**
  - One **additive** migration: a private OCR-text store for `applicant_documents` (a nullable column or a 1:1 side table; the builder picks the one with the smaller blast radius and says why). It is deleted with the document (cascade).
  - Write the text at read time, wherever the read pipeline already has it (a PDF text layer, Cloud Vision OCR output). **No new model call and no new OCR call** just to fill it.
  - Never shown in any API response, admin list or export. Not copied into `vision_fields`.
  - Record the text's source (text layer / Vision) and a version.
- **Tests:** the text is stored on a new read (mocked); the document delete removes it; no serializer or export carries it; a read with no text stores nothing and does not fail.
- **Version:** no reader behaviour change, so no `OFFER_READER_VERSION` bump.
- **Release:** `Migration: additive`. Personal data at rest, so an **Opus build and an Opus adversarial review** before the push.
- **Stays AI:** everything (storage only).
- **Complexity:** medium.

### OCR-8 (was S1): UMS offer letters, rules first (with the catalogue match)
- **Why first:** UMS is the largest group of AI-read letters (about 92). About 40 of them record a **hostel** (a "Kolej Kediaman" type name) as the institution. That is a wrong fact today, and rules fix it for free.
- **Scope:**
  - **New `offer_parse_university.py`:** a UMS layout reader that takes name, IC, programme, faculty / campus, intake and reporting date by their printed labels.
  - **`offer_course_match.py`:** add the UMS hostel names to `letter_place`, so the issuer (UMS) stands in for a hostel line, and match on the **base name / bracket menu** (from the base branch). The UPU code is extra evidence only.
  - **`catalogue_levels.py`:** refusals for level and specialisation stay as they are.
  - **`offer_exact.py`:** route ua_offer letters from UMS through the parser before AI.
  - **`field_extraction._read_offer_letter`:** check the gate, then use the rules or fall back to `read_offer` (the AI read).
- **Version:** `OFFER_READER_VERSION` 2.7.0 → **2.8.0** (S-visible took 2.7.0). Record `rules_lane='ua:UMS'`.
- **Tests:** a parser unit test (synthetic text), a hostel-to-issuer test, catalogue uniqueness (menu base / one option / two options → none), a gate fall-through test, and regression on the existing offer tests and the A34 golden verdicts.
- **Gate:** the S0 harness on the UMS held-out letters passes Gate 1. `offer_parse_check` and `offer_genuineness_check` are unchanged on the other families.
- **Stays AI:** UMS letters that fail Gate 2, and every other university.
- **Complexity:** high (it feeds the pathway and eligibility).

### S1c: fix the S1 review round 3 notes before the UMS lane is switched on (owner option A, 19 Nov) - BUILT 19 Nov, review stopped after round 3 (20 Nov); method changed by the owner (see below)
- **Why:** S1 ships with the `ua:UMS` lane off (with the lane off, no layout child and no `read_ums` run). Review round 3 left notes that must be fixed first (TD-699 in the CHANGELOG).
- **Goal:** fix every TD-699 item: a reporting range wrapped across lines ('28 -' / '29 September 2031') locks the last day; missed withdrawal words (DITOLAK, ditarik semula, spaced letters; TERBATAL needs care); 'Nama Program :' / 'Program Baharu :' lines unchecked; the '@' name connector and 'NAME, KG ...' lines; `read_ums` time on 200k hostile characters.
- **Gate:** re-run Gate 1 and the layout tests under pypdf **6.21.4** (the production pin; S1 measured under local 5.9.0).
- **Build and review:** its own Opus build and an adversarial review (3-round cap).
- **Version:** `OFFER_READER_VERSION` 2.8.0 → **2.9.0** and `PARSER_VERSION` 2.1.0 → **2.2.0** (minor bumps). S2 and S3 below moved up one (2.10.0, 2.11.0).
- **Built:** every TD-699 item fixed by refusing more; Gate 1 unchanged under pypdf 5.9.0 and 6.21.4 (see the S1c CHANGELOG entry).
- **Switch:** the `ua:UMS` lane is not switched on before S1c ships and the owner says yes.

- **Review (19-20 Nov):** round 1 and round 2 fixed (da9b2ed82, b10398935). Round 3 (last) SHIP WITH FIXES: no blocker with the lane off; with the lane on, 2 blockers and 3 MED remain. The cause: a list of "withdrawn" words can never be complete. The stop rule applied, and the owner changed the method (below).

### Owner method change (20 Nov): the owner's exact words decide genuineness
- **Owner decision (20 Nov):** for every document lane still pending, use the method already used for SPM, NRIC and EPF. The owner looks at **5 sample documents per issuer** (including suspicious ones, if any) and gives the exact words a genuine document must show, plus any words that mean it is not genuine or not valid.
- **The rule:** a document locks by rules only when it shows **all** of the owner's required words, on the visible page, and none of the owner's refusal words. Anything else goes to the AI read. This is an allow-list: we no longer try to list every way a letter can say "withdrawn".
- **Safety rules kept:** every page is checked (a page we do not know sends the document to AI); the visible page always judges (S-visible); Gate 1 still applies per lane (20 held-out documents, 0 wrong).
- **What stays from S1 and S1c:** the field readers (name, IC, programme, faculty, reporting date) and the course match. Only the "is it genuine and still valid" check changes to the owner's words. S1c's round 3 notes are re-checked against the new rule; most fall away.
- **Samples:** taken from the local eval corpus first. The owner said yes (20 Nov) to downloading samples read-only from live storage where the corpus has too few. They stay on this computer, never go into git, and are deleted after.
- **Applies to:** UMS (first), OCR-13 (was S2: UPSI, UUM, UiTM, UM), OCR-14 (was S3: the rest), OCR-5 (was S6) TNB bills, and OCR-15 (was S7) parent ICs (the owner's NRIC words are reused). OCR-10, OCR-16 and OCR-17 (was S5, S8 and S9) are model swaps and do not change.
- **File:** `offer_parse_university.py` is at its 600-line limit. The owner-words check goes in a new module.

### OCR-13 (was S2): the next four universities (UPSI, UUM, UiTM, UM)
- **Size:** about 28, 28, 22 and 22 AI-read letters respectively.
- **Scope:**
  - A layout reader for each university in `offer_parse_university.py`.
  - UiTM's own local course code is already handled in `offer_course_match`, and is extra evidence only.
  - Each lane is switched on only if it passes Gate 1 with at least 20 held-out letters. A lane short of 20 stays AI and is listed.
- **Version:** 2.10.0.
- **Tests and gate:** as for S1, for each lane.
- **Stays AI:** lanes under the threshold and private universities. The PISMP letters are now OCR-19 (23 Nov).
- **Complexity:** medium.
- **Asasi note (20 Nov):** The shared Asasi exit refuses any page-1 ASASI. 17 of 18 UiTM letters print an 'Asasi & Diploma' office line, and UTeM diploma letters name 'Sekolah Asasi Teknikal dan Pengajian Diploma'. A UiTM or UTeM lane must excuse its own letterhead phrase (per issuer) or check only the programme field and offer sentence, or the lane refuses almost every letter. An English-language lane must also treat 'Foundation in' in the programme field as Asasi (programme field only; sponsor names contain 'Foundation').
- **Status (26 Nov), phase 1 built, not landed:** the owner's words for all four lanes, UiTM's one excused office line (measured form: an "Asasi & Diploma :" telephone label at a column start, not the "Bahagian Pengambilan Pelajar Asasi & Diploma" line), "Foundation in" in a university programme field counts as Asasi, and the exit checks per lane. Lanes stay off.
  - Held-out letters (all splits): UiTM 9 (18), UPSI 4 (7), UM 3 (9), UUM 0 (4). No lane can pass Gate 1 on the current corpus.
  - Owner sample PDFs whose page-1 layout shows every owner phrase: UPSI 12 of 17 with a layout (13 PDFs have no text layer, 4 images not measured), UUM 20 of 29 (4, 8), UiTM 11 of 15 (7, 9; 10 of the 11 excused from Asasi, 1 with a different label still refuses), UM 2 of 3 (1, 1).
  - Non-degree folders: 4 UiTM diploma PDFs show every UiTM phrase and pass the Asasi check, so the phase 2 UiTM reader must refuse diploma programmes (TD-759); 2 UM Asasi letters show every UM phrase and are refused by Asasi; confirmation and fail letters show no lane's full set.
  - Phase 2 (TD-758): a page-1 reader per lane, dispatch, the ink targets, the eval layout hook and `RULES_LANES` entries, versions 2.11.0 and 2.4.0 with registry entries.
- **Status (26 Nov), phases 2-4 built, not landed (lanes off):** UiTM held-out 1 of 9 locked (3 of 18 all splits); UUM 0 held-out, 4 of 4 all splits (no IC, owner decision); UM held-out 1 of 3 locked (2 of 9 all splits), IC guard as usual. 0 wrong name / IC / institution / course on every lane. No lane reaches Gate 1 (20 held-out locks), so all stay AI. UPSI (phase 5, same day): held-out 2 of 4 locked (2 of 7 all splits), no IC (owner decision "Same as UUM"), 0 wrong.

### OCR-14 (was S3): the remaining public universities (UKM, UTHM, UTeM, UNIMAS, UMK and the rest of the 20)
- **Scope:** the same pattern. Most of these lanes have **fewer than 20 letters**, so the likely result is "built, measured, stays AI until enough letters arrive". The sprint ships the readers with their switches off, plus a line in the dry-run report showing each lane's count. **Owner 6 Dec:** no monthly check; the lead runs a read-only count of offer letters per issuer only when a new intake or gift opens, and tells OCR when a lane nears 20 (OCR then adds samples, the owner checks the answers, then Gate 1).
- **Version:** 2.11.0.
- **Complexity:** medium. **Option:** drop or postpone this sprint if S2 shows small lanes are not worth it.
- **Asasi note (20 Nov):** The shared Asasi exit refuses any page-1 ASASI. 17 of 18 UiTM letters print an 'Asasi & Diploma' office line, and UTeM diploma letters name 'Sekolah Asasi Teknikal dan Pengajian Diploma'. A UiTM or UTeM lane must excuse its own letterhead phrase (per issuer) or check only the programme field and offer sentence, or the lane refuses almost every letter. An English-language lane must also treat 'Foundation in' in the programme field as Asasi (programme field only; sponsor names contain 'Foundation').
- **Phase 1 done (26 Nov, branch ocr-14-unis):** owner words for ten lanes; UNIMAS and UTHM print no IC (owner: "Same as UUM"); offer_reader 2.12.0, offer_parse 2.5.0. UTeM measured: its degree letters never print ASASI; only its diploma letters do (faculty field), so UTeM gets **no** Asasi excuse. Phases 2 on: one reader lane per phase, UNIMAS first (CHANGELOG split plan; TD-NEW-ocr14-readers).
- **Phase 2 done (26 Nov, branch ocr-14-unis):** the UNIMAS reader (`offer_parse_unimas`, lane 'ua:UNIMAS', OFF); current layout degree letters only, IC blank, matric and reporting date never written. Held-out 2/7, all 3/13, 0 wrong; other lanes unchanged (TD-NEW-ocr14-unimas-heldout). Next: phase 3, UTHM.
- **Phase 3 done (26 Nov, branch ocr-14-unis):** the UTHM reader (`offer_parse_uthm`, lane 'ua:UTHM', OFF); degree letters only, IC and campus blank, matric never written, reporting date only from its labelled row. All splits 1/4 (0 held-out), 0 wrong; other lanes unchanged (TD-NEW-ocr14-uthm-heldout).
- **Phase 4 done (26 Nov, branch ocr-14-unis):** the UKM reader (`offer_parse_ukm`, lane 'ua:UKM', OFF); degree letters only, the IC READ from its labelled row (usual IC guard), registration number and reference never stored, reporting date only from the TARIKH LAPOR DIRI row. Held-out 1/1, all 1/2, 0 wrong (held-out answer's name corrected to the 4 printed words, owner-approved 26 Nov); owner samples 7 of 20 text letters; other lanes unchanged (TD-NEW-ocr14-ukm-heldout).
- **Phase 5 done (26 Nov, branch ocr-14-unis):** the UTeM reader (`offer_parse_utem`, lane 'ua:UTeM', OFF); degree letters ("variant A") only, the unlabelled IC read from its fixed line as corroborate-only (source `other`), matric, e-mail and reference never stored, reporting date only from the labelled Tarikh row with its day name. Page 1 reads all 8 variant-A letters, but the lane locks 0 (held-out 0/1, all 0/4, owner samples 0): every UTeM PDF has a page that draws no text (`hidden_page`) and most carry the conditions page (`not_an_offer` / `later_page`); no excuse added. Other lanes unchanged, 0 wrong. Next: phase 5b, an owner decision on those two pages (TD-NEW-ocr14-utem-heldout).
- **Phase 6 done (26 Nov, branch ocr-14-unis):** the USM reader (`offer_parse_usm`, lane 'ua:USM', OFF); degree letters only, the unlabelled IC read from the name line as corroborate-only (source `other`), matric and reference never stored, the programme only from its table row with the reference's code, reporting date only from the TARIKH LAPOR DIRI/MASA row with its day name. All 0/1 (no held-out; the corpus letter has no profile IC, `ic_guard`), 0 wrong; owner samples 7 of 7 text letters at the parser; other lanes unchanged (TD-NEW-ocr14-usm-heldout).
- **Phase 7 done (26 Nov, branch ocr-14-unis):** the UMK reader (`offer_parse_umk`, lane 'ua:UMK', OFF); text-layer degree letters only, the labelled IC read from its row (source `label`, once on page 1), matric and reference never stored, reporting date only from the labelled Tarikh row; scans, a head sharing the right-hand column and a page 1 that ends before the reporting row refuse. No held-out letter, 0 wrong; other lanes unchanged (TD-NEW-ocr14-umk-heldout).
- **Phase 8 done (26 Nov, branch ocr-14-unis):** the UniSZA reader (`offer_parse_unisza`, lane 'ua:UniSZA', OFF); one-page text-layer degree letters only, the unlabelled IC in brackets after the name read as corroborate-only (source `other`, once on page 1), reference never stored, reporting date only from the labelled Tarikh row. The reader reads every real UniSZA letter, but the lane locks none: the template's own withdrawal note refuses as `not_an_offer`, and no excuse was added (owner ruling 26 Nov). 0 wrong; other lanes unchanged (TD-NEW-ocr14-unisza-heldout).

### OCR-3 (was S4): the SPM slip gate fix (free, rules)
- **Problem:** 115 of the 158 AI-read SPM slips never reach the parser. `field_extraction._extract_slip_deterministic` (lines 32-34) returns `not_spm_exam` whenever the student's profile `results_held` is not 'spm'. The **document** is an SPM slip, even when the profile says otherwise (for example, a STPM or diploma student uploading their SPM slip).
- **Scope:**
  - Decide by what the slip itself says: the parser's own SPM markers. Use `results_held` only as a hint.
  - Keep `not_spm_exam` for slips that really are not SPM.
- **Version:** bump the slip read's version stamp and `results_doc` MODEL_VERSION (currently 1.29.0) if the verdict reads the slip's capture.
- **Tests:** an SPM slip with a non-SPM profile reaches the parser; a non-SPM slip is still refused; regression on the slip matrix (F1).
- **Gate:** the S0 harness on the 98 cached slips plus the **137-slip answer key** (grades typed by the student and confirmed by a reviewer). Zero wrong grades on documents the rules accept.
- **Stays AI:** slips the parser cannot lock (photos at an angle, partial slips).
- **Complexity:** low to medium. **It can run in parallel with S1.**

### OCR-4 (was S-visible): the visible page judges (owner decision 18 Nov)
- **Rule:** a PDF page whose text is invisible (scanner-app OCR overlay, render mode 3 / 7) has no text layer; the read goes to Cloud Vision (page 1) like a scanned PDF. Drawn text keeps its free layer. Detection failure goes to Vision. Central in `pdf_pages.pdf_text_layer` / `pdf_page_texts`, so every reader follows it.
- **Versions:** MODEL_VERSION 1.31.0, offer reader 2.7.0, SPM slip reader 1.2.0.
- **Corpus:** 303 layered PDFs, 16 invisible (one Vision call each), 287 drawn (no new call).
- **Review fix round:** page 1 decides the whole-layer read (a later hidden page is left out, drawn pages kept; corpus unchanged, all 16 are hidden on page 1); the SPM certificate's pdfium word boxes need a drawn page 1; a 50,000-operation budget per page stops fan-out files (Vision route, no extraction).
- **Review fix round 2:** one budget per DOCUMENT, every operation walked charged (500,000; real max 87,726); at most 20 pages checked and extracted; the check stops when page 1 is not drawn; one walk + one extraction per upload (in-process LRU of 8, keyed on SHA-256); corpus results unchanged.
- **Review fix round 3:** the walk judges every string and every non-image XObject pypdf extracts (inherited resources too; odd render modes hidden); byte, token, inline-image and token-size caps charged before parsing (8 MB per document; corpus max 3.42 MB); corpus unchanged on pypdf 5.9.0 and 6.21.4. Extraction-path list and caps: `docs/decisions.md`.
- **Review fix round 4:** exact operand counts (pdfium reads the last operands, pypdf the first); every font's maps charged per name per call before extraction (1.2M units per document; corpus max 792,972); optional content a document may switch off is hidden; a PDF over 20 pages gives its first 10 and last 10 pages (EPF latest month). Corpus unchanged on both pypdf versions.
- **Review fix round 5:** pdfium judges each used page per object (`pdf_pdfium_check.py`: non-painting render mode, OC mark, pypdf letters with no pdfium text object, any pdfium error or over 20,000 objects → hidden); the text-count backstop was rejected (6 real docs flipped). Raw-token, page-tree and packed-object caps added to the walk. Corpus unchanged on both pypdf versions.
- **Review fix round 6:** whitelists, not blacklists (measured on the corpus): optional content counts as all ON only in the corpus's exact shape (no /Configs; doc 4168 kept); what pdfium loads with a page (`pdf_pdfium_load.py`: fonts, Type3 glyphs charged per code, colour spaces, shadings, functions, graphics states) is whitelisted and charged before pdfium opens it (2.5 MB per document); strings over 32,767 bytes hidden; one lock around every request-path pdfium use. Corpus unchanged on both pypdf versions. **Open:** a render holds the lock (a huge image took 323 s).
- **Review fix round 7:** closes that — `pdf_render_check.py` bounds a page's render cost before pdfium renders it (caps about 2x the corpus maximum: image bytes and pixels, painted pixels, operations, tiling, Type 3 glyphs, blended paints; corpus image filters and shadings only); a refused page takes the existing "cannot read" path. Worst crafted render under the caps 1.8 s (8 blended full-page fills after 36,666 small ones). Corpus unchanged on both pypdf versions.
- **Review fix round 8:** the cost modelling never closed (annotations 38 s, huge spaced text 11 s, clip paths 14 s, Type3 glyphs behind blank text 13.5 s), so pdfium now runs in a child process (`pdfium_run` -> `pdfium_worker`): killed after 20 s, address space capped (Linux, +640 MiB), at most 2 per web process; a timeout or crash is the safe answer (hidden / "cannot read"). The whitelists stay as a pre-filter; the load check covers blank-text pages. Added cost About 0.6 s per real document (4 children of about 0.15 s, Windows). Corpus unchanged on both pypdf versions.
- **Review fix round 9:** a per-document pdfium budget (20 s of child time in all steps, then the safe answer with no child; corpus slowest document 4.0 s quiet, 16.1 s on a saturated machine), a 45 s bounded slot wait, the child's memory cap cut to 256 MiB (sums to about 1.9 GiB of the 2 GiB instance), capped child output, CPU limit and parent-death on Linux, one retry on a spawn error. Genuine upload behind 4 hostile ones: done in 44 s. Corpus unchanged on both pypdf versions.
- **Review fix round 10:** an outside signal is checked first and never remembered; only a full 20 s kill marks a document for good; the child's limit is reserved before it starts (concurrent asks about one hostile file start 1 child); a thread that will not start is transient; a child MemoryError logs "out of memory". Linux corpus with the 256 MiB cap: answers identical to no cap, no MemoryError, largest child 181 MiB of address space (cap about 300). Corpus unchanged on both pypdf versions.
- **Residuals (accepted, not new):** text under an image; transparent / white / size-0 / 0 Tz / off-page text. **Follow-up idea:** strip invisible runs inside a page during extraction (track `Tr` in pypdf's visitor). For rules locks these residuals are closed by S-visible 2.

### OCR-9 (was S-visible 2): a rules lock needs real ink on page 1 (owner rule 20 Nov) — MUST ship before any rules lane goes live
- **Rule:** before a rules lane locks a text-layer letter, pdfium renders page 1 and every owner-phrase word and every value read must leave real ink everywhere it occurs; else no lock, the AI reads it (`not_inked`, labels only). Page 1: render modes 0-2 only, /Link annotations only. Thresholds and reasons: `docs/decisions.md` (2026-11-20).
- **Code:** `pdf_ink.py` (rules), `pdfium_worker` op `ink` (asked with the layout, one child), hook in `offer_exact.exact_offer_read`, `offer_parse_university.ink_targets`. Lane off: no ink op.
- **Version:** offer reader `PARSER_VERSION` 2.2.0 (unreleased) digest updated in place while built; on the rebase onto main (21 Nov), OCR-8 had shipped 2.2.0, so OCR-9 is **2.3.0** (a new entry; 2.2.0 kept as main recorded it). `OFFER_READER_VERSION` unchanged (2.9.0).
- **Corpus:** 0 genuine lockable letters fail ink (UMS 33 locks, UiTM, UUM, UPSI, UM; pypdf 5.9.0 and 6.21.4). UMS PDFs 33/36, scans 11/22, Gate 1 held-out 22/33 and dev 22/29 with 0 wrong: unchanged.
- **Tests:** `test_pdf_ink.py` (pure), `test_ink_attacks.py` (13 attacks, controls, rotations, lane off), the ink op in `test_pdfium_child.py`.
- **Review fix round 2:** lending cap 0.08 (below the 0.10 ink floor); Type3 glyphs must stay inside their `d1` box with fill/path/state operators only (`page:type3`); a drawn space joins the overlap rules. Genuine cost unchanged on both pypdf versions; Gate 1 unchanged. **Open for S-visible 3:** the ToUnicode lie. **For S2:** 3 of 11 UiTM letters fail ink (genuine heavy overlap or a faint title).
- **Review fix round 2b (the ring):** black glyphs touching a white value no longer lend it ink. The child counts as a character's ink only the change the other characters' exact boxes cannot explain (`pdfium_worker._ink`). Ring variants refuse (all sides, -0.1 to 1 pt gaps, six pixel phases). Genuine cost 0 on both pypdf versions; least share 0.130 against the 0.10 floor; Gate 1 unchanged.
- **Review fix round 3 (home-made fonts):** any Type3 font reachable from page 1 refuses a UMS letter (`page:type3`, owner 20 Nov); `pdf_ink.TYPE3_LANES` stays empty until the Type3 tolerance is fixed (decisions.md). Both flat-glyph attacks refuse. Genuine cost 0 (no UMS letter carries Type3); UiTM 9 of 11 now fail (6 Type3), for S2.
- **Ink cost under the Linux child memory cap (measured 26 Nov, WSL Ubuntu, Python 3.11.18, at 68e44c71f, 256 MiB cap):** the corpus folder holds 526 PDFs, 66 of them locked UMS letters (the 33 unique letters appear twice in the folder tree). All 66 pass the ink check; 0 fail, 0 hit the child memory cap, 0 timeouts, 0 child kills or ink errors. Per letter, the whole Exact read with the ink check: 0.85 s min, 0.98 s median, 1.12 s p90, 1.44 s max; the ink question itself 0.01 s median, 0.04 s max (it rides on the page 1 render the layout read already made). Counts and timings only. Closed.
- **Spacing notes (26 Nov):** the two slips named at `pdfium_worker.py:425/440` could not be identified in the merged file: line 425 is a blank line between two functions (two blank lines, correct) and 440 is `modes_ok, optional = True, False`; no change made.

### OCR-10 (was S5): SPM slips off 2.5 (the AI fallback moves to 3.8) — BUILT (2026-11-20), paid gate PASSED 20 Nov (US$0.62)
- **Problem:** `vision/gemini_read.py:86` `PINNED_25_DOC_TYPES={'results_slip'}` keeps slips on 2.5, because 3.8 returned malformed grades on **26 of 98** slips ("Aplus", stray JSON, tab or CJK characters).
- **Fix, in three layers:**
  1. **Parser first** (S4), so fewer slips reach AI at all.
  2. **A stricter schema** for the slip in `vision/schemas.py`:
     - each grade is an **enum**: A+, A, A-, B+, B, C+, C, D, E, G, TH, plus the word **BLANK** for a cell that cannot be read (Gemini refuses an empty string in an enum; the clean-up turns BLANK back into an empty grade, so it is never stored);
     - `required` on the subject list and on every grade key;
     - a BLANK grade is valid, a missing key is not (the 2.6.0 pattern).
  3. **A clean-up and one retry:**
     - `vision/sanitize.py` maps the known variants (Aplus → A+);
     - anything still outside the enum marks the slip as a failed read;
     - **one** 3.8 retry on the image, never 2.5 (the same pattern as the offer reader 2.6.0);
     - empty `PINNED_25_DOC_TYPES`.
- **Version:** bump the slip read version.
- **Tests:** enum and required-schema tests, sanitiser cases taken from the 26 failure shapes (synthetic), and the retry path.
- **Gate (paid, owner's yes):** re-run the 98 cached slips plus the 137 answer key on 3.8 with the new schema. 3.8 must score **at least as well as 2.5** on the answer key, with **0 malformed grades**. The owner's goal is "better than 2.5, not equal".
- **Gate result (paid, ran 20 Nov on `gemini-3.8-flash`, US$0.62): PASS.** On the 38 slips the AI read before, 3.8 equals 2.5: 37 accurate and 1 wrong row each. 0 malformed grades (it was 26 of 98 before the schema). The owner's goal was "better, not equal": the result is **equal**, not better. Across all 94 key slips: 91 accurate, 4 wrong rows, 1 "please check", 0 malformed.
- **Stays AI:** the fallback, on 3.8 only.
- **Complexity:** medium.

### OCR-5 (was S6): TNB electricity bills and EPF statements, rules first
- **Size:** TNB has 142 live bills, 77% read by AI. EPF has 24 AI reads that look like parser cases.
- **Scope:**
  - `doc_parse.py` electricity format A (full bill) and format B (myTNB Express Payment): widen the markers and labels for the layouts the dry run shows failing, and add a gate per format.
  - `doc_parse_epf.py`: relax the all-or-nothing reading of the CARUMAN SEMASA rows, so that a split total still parses. Add the missing header variants.
- **Version:** bump `doc_parse.ELECTRICITY_PARSER_VERSION` (the TNB reader's stamp) and any EPF stamp the verdict reads. (Corrected 2 Dec: this line used to say "bump `electricity_doc` MODEL_VERSION (1.0.0)". That model is the genuineness cascade, now 1.1.0; its digest covers only `genuineness/electricity_doc.py`, which the reader work does not touch, so it needs no bump.)
- **Status, OCR-18 S6 (the TNB bill read), 2 Dec:** items 1-3 built on branch `ocr18-s6` (not pushed): the format A address stops at the postcode/state line, a figure two lines below its label is read only when the summary reconciles to the sen, and format A reads Tarikh Bil as `bill_date`. Reader 1.1.0 to 1.2.0. Held-out format A text bills: 26 of 36 fields to 36 of 36, 0 wrong. Item 3 moves a live answer (bills date about one month newer), so it needs an Opus adversarial review and an owner phone check before it goes live. Item 4 (photo lane, off): a total printed before its label now reads (photo truth locks 1 to 2 of 10, 0 wrong). Item 5 (owner decision A): the Express Payment screen is not a bill; it no longer locks and gets an empty deterministic read at the door (existing `wrong_doc` verdict, no Gemini). Gate 1 cannot be met yet (6 held-out PDF and 7 photo truth bills, against 20); more truth bills (way B capture) are needed before any lane switch.
- **Tests:** a synthetic example of each failing layout.
- **Gate:** the dry run on the 90 cached bills and 13 EPF statements, **plus way B (live capture) for more EPF and TNB samples: owner's yes, Q1**. Each lane must reach at least 20 documents.
- **Stays AI:** non-TNB providers (Sabah and Sarawak electricity), water bills apart from Air Selangor, and EPF photos that will not lock.
- **Complexity:** medium.

### OCR-15 (was S7): the parent IC (MyKad rules first, checked against the student)
- **Size:** 506 live parent ICs, 82% read by AI. The AI second opinion fires because the free MyKad read is "shaky", and for a parent nothing typed is there to compare it with.
- **Scope:**
  - For a parent IC, do not count "nothing to compare with" as shaky.
  - Add free consistency checks:
    - the 12 IC digits and their check pattern;
    - a birth date that is plausible for a parent (at least about 15 years older than the student);
    - the parent's name matching the student's parentage marker (the A/L or BIN surname) where the student's IC or birth certificate gives one.
    - (added 29 Nov after the live census found one wrong number) the 12 digits equal, exactly, the number a separate document of the same member carries (birth certificate, own income proof); no such document, or one that differs, goes to the AI. 1.2.0: "separate" means a different file (size and content type), a different page (kept text not the card's own, no MyKad face words) and a Layer-1 verdict of exactly genuine. 1.2.1: a salary slip or EPF with no kept text does not count (the page check must run on it), but its number can still veto: if it differs, the card goes to the AI.
  - Call Gemini only when one of those checks fails.
  - Files: `vision` IC read (`_should_gemini_ic`), `genuineness/ic.py` (unchanged model), and the parent-match code in the verdict.
- **Gate:** way B capture for the parent ICs (there are none in the corpus). Zero wrong IC numbers among the documents the rules accept. **Identity:** Opus build, Opus adversarial review, owner's phone check.
  - **Note (29 Nov):** the AI second reading is not ground truth for IC numbers. The one "wrong" card in the live census (doc 7110) was the AI's error; the owner checked the card photo against the STR. Part A on head 2: 0 wrong among 94 compared.
  - **Part B BUILT 29 Nov (branch ocr-15-partB-marker, owner option A, verdict engine 2026-11-29.2):** the student's marker must sit in the right place on the card (the father's own name before A/L, A/P, S/O, D/O, BIN or BINTI; a sibling's after it); marker on the card but out of place moves match to pending (never green, no student ticket), every case that cannot be placed stays as before; the owner accepted that a convert child (BINTI ABDULLAH) goes to pending; local census 0 moves to green.
- **Stays AI:** the IC genuineness check (S8 moves it off 2.5), and blurred or angled cards.
- **Complexity:** high.

### OCR-16 (was S8): the genuineness jobs off 2.5
- **Scope:** four call sites move from `FLASH_25_CASCADE` to 3.8 with a `required` schema and one retry on a malformed answer:
  - `genuineness/ic.py:48`
  - `genuineness/results_doc.py:387`
  - `genuineness/supporting_doc.py:70`
  - `genuineness/sample_stamp.py:69`
- **Versions:** bump `results_doc` MODEL_VERSION (1.29.0), `SAMPLE_CHECK_VERSION` (1.0.0), and the new MODEL_VERSION that LL3 gives to `ic.py` / `supporting_doc.py`. If LL3 has not landed, add those versions here.
- **Gate (paid, owner's yes):** the genuineness verdicts on 3.8 must match the stored 2.5 verdicts or the reviewer's decision. No new "suspect" on a document a reviewer accepted, and no "genuine" on a known fake (the typed-fake fixtures).
- **Stays AI:** all four checks (they are judgements about images, not text).
- **Complexity:** high (it feeds verdicts).

### OCR-17 (was S9): retire the remaining 2.5 cascade tails
- **Scope:** the AI fallback models.
  - `profile_engine.py:58` `FLASH_25_CASCADE` and `:63` `MODEL_CASCADE` (its tail reaches about 15 jobs).
  - `reports/report_engine.py:36-37`
  - `courses/management/commands/map_course_careers.py:35-36`
  - `courses/management/commands/generate_stpm_headlines.py:16`
  - the registry mirror `halatuju/ai_registry.py:49-51, 91-103`
  - cosmetic mentions: `reports/views.py:45`, `models/billing.py:44` help text, web `billingUsage.ts:105`, the fixture in `contractTermsDrift.test.ts`.
- **The replacement tail:** the next non-2.5 model on Google's current list (to be confirmed then). With no second model, a 3.8 outage has no fallback, so the "AI unavailable" path must already behave safely.
- **Also:** read the **live** Cloud Run values of `CONTRACT_QUIZ_MODEL`, `APPLY_COPY_DRAFT_MODEL`, `REQUESTS_TRIAGE_MODEL` and `OFFER_RETRY_MODEL`, not the settings defaults, to prove none is set to 2.5.
- **Gate:** a smoke test only, with no paid eval: these are fallbacks or non-document jobs, and their prompts do not change. A test fails the build if any `gemini-2.5` string remains outside the tests and docs.
- **Complexity:** low.

**Total: 10 sprints (S0 to S9).**
- **Why this split:** one reviewable deliverable each; offer letters split by sample size; identity (S7) and genuineness (S8) kept separate because each needs its own Opus review and phone check.
- **Smallest useful set:** S0, S1, S2, S4 and S5 (S3 is optional).

---

## 4. The Gemini 2.5 retirement track

**10 functional uses on main.** Use 6 is already retired on the `reader-260` / `offer-course-proof` branch, so **9 remain once that merges**.

| # | Where (file:line, main) | What it does | Replacement | Paid eval? | Rough cost | Sprint |
|---|---|---|---|---|---|---|
| 1 | `vision/gemini_read.py:86` `PINNED_25_DOC_TYPES` | Reads the SPM results slip | Parser first (S4), then 3.8 + grade enum + required + one retry | **Yes** | 235 slips × up to 2 calls ≈ 470 calls ≈ **US$2** | OCR-3 → OCR-10 |
| 2 | `genuineness/ic.py:48` | IC genuineness markers | 3.8 + required + one retry | **Yes** | about 100 ICs ≈ **US$0.50** | OCR-16 |
| 3 | `genuineness/results_doc.py:387` | Results slip QR and crest markers | the same | **Yes** | about 100 slips ≈ **US$0.50** | OCR-16 |
| 4 | `genuineness/supporting_doc.py:70` | Supporting-document genuineness | the same | **Yes** | about 60 docs ≈ **US$0.30** | OCR-16 |
| 5 | `genuineness/sample_stamp.py:69` | The "SAMPLE" stamp check | the same | **Yes** | about 40 docs ≈ **US$0.20** | OCR-16 |
| 6 | `offer_reader.py:117` (+297-299, 306, 357) | Re-asks 2.5 for a missing reporting date | **Already replaced in 2.6.0:** a 3.8 retry, and 2.5 is refused | Done (the 2.6.0 eval) | US$0 more | Base branch |
| 7 | `profile_engine.py:58, 63` | The 2.5 tail of `MODEL_CASCADE` (about 15 jobs) | A non-2.5 fallback model | No (fallback only) | US$0 | OCR-17 |
| 8 | `reports/report_engine.py:36-37` | The counsellor report's own cascade | the same | No | US$0 | OCR-17 |
| 9 | `courses/.../map_course_careers.py:35-36` | The career-mapping command | the same | No | US$0 | OCR-17 |
| 10 | `courses/.../generate_stpm_headlines.py:16` | The STPM headline command | the same | No | US$0 | OCR-17 |

**Also:** the registry mirror (`ai_registry.py:49-51, 91-103`) follows uses 1-7. The 4 cosmetic mentions go in S9.

**Order:** 6 (with the base branch), then 1, then 2-5, then 7-10.
- **If Google announces a firm retirement date earlier,** S5 and S8 jump ahead of S2 and S3. Nothing else changes.
- **The slip fix (use 1)** works at three levels: fewer slips reach AI (S4); the schema makes a malformed grade impossible to pass silently (enum + required); and a single 3.8 retry deals with what is left. It is proved on the 137-slip answer key against 2.5's own score.

**Prices are assumed:** 3.8 Flash has no row in our price table (`offer_fresh_gemini.PRICES`). The figures assume 3.8 costs no more than twice 2.5 Flash. The base figure is the Phase 2 eval: US$2.04 for 479 documents, about US$0.004 each.

---

## 5. Rules for every sprint

- **Bump the version** wherever recognition changes: `OFFER_READER_VERSION` (2.7.0, 2.8.0, …), the slip read stamp, the genuineness `MODEL_VERSION` / `SAMPLE_CHECK_VERSION`. Record `rules_lane` on each read.
- **Adversarial review before the push.** Document recognition feeds eligibility. S1, S7 and S8 are built by Opus and reviewed by Opus; the rest are built by Sonnet and reviewed by a fresh Sonnet. The reviewer reads the diff and is not told our conclusion.
- **Paid evals only on the owner's yes,** each run cache-first, stopping on a 402 or 429 error. The owner sees the cost before each one.
- **Never re-extract locally.** Rules-first applies to **new uploads** only. Existing documents keep their stored reads. Any backfill goes through the release-decisions job with the service flags, on the owner's yes.
- **The release train:** at most 3 publishes a day (11:00 / 16:00 / 21:00 MYT), one batch, one owner yes. A push to main saves only; publishing is a separate yes. Each lane's switch is turned on in a publish, never in a push. Eligibility, identity and money changes get the owner's phone check.
- **One deliverable per sprint,** with targeted tests while building and the full suite once before the push. Personal data stays in the scratchpad corpus and never in reports, fixtures or commits.

---

## 6. Risks

1. **The AI answer is not the truth.** A lane can "agree with AI" and still be wrong. The gate scores against the hand-checked answers (`offer_expect`, the 137-slip answer key), uses the held-out split, and keeps the reviewer-overturn switch-off rule.
2. **Small lanes and new layouts.** Universities change their letter templates each intake. A strict per-document gate (markers lock + unique match) sends any new layout to AI by default, and the lane count run at each new intake or gift shows the drift. Without way C (keeping the text), that line can only use the local corpus.
3. **Data and branch dependencies.** The corpus holds personal data locally (scratchpad, to be deleted after tuning). Parent ICs have no corpus at all. S1 depends on `offer-course-proof` merging first. S8 overlaps LL3's MODEL_VERSION work. A short gap in the fallback is possible if 2.5 retires before S9 names a replacement tail.

---

## 7. Questions for the owner (3)

- **Q1.** May we (a) run a one-off **non-AI** OCR capture of the live parent ICs, TNB bills and EPF statements the corpus lacks (about 1,100 pages, US$0 to US$2), and (b) keep each new upload's OCR text in a private column deleted with the document, so future checks are free?
- **Q2.** Is the threshold right: **at least 20 documents per university or issuer, at least 98% agreement on the core fields, and zero wrong names, ICs, institutions or courses** on held-out letters? And should every 10th rules-only document also be checked by the AI for the first month (about US$0.15 a month)?
- **Q3.** May the two paid evals run when their sprints reach the gate: **slips about US$2 (S5)** and **genuineness about US$1.50 (S8)**? And should S5 and S8 jump ahead of the offer work if Google confirms a 2.5 retirement date?

---

## 8. Cost estimate (paid calls per phase)

| Phase | Paid calls | Rough cost |
|---|---|---|
| S0 dry run (corpus) | 0 | US$0 |
| Way B live capture (Cloud Vision, not Gemini; Q1) | about 1,100 pages | US$0 to US$2 |
| S1 to S3 offers (dry run on stored reads + hand answers) | 0 | US$0 |
| S4 slip gate | 0 | US$0 |
| S5 slip 3.8 eval | about 470 | about US$2 |
| S6 TNB / EPF (dry run) | 0 (after way B) | US$0 |
| S7 parent IC (dry run) | 0 (after way B) | US$0 |
| S8 genuineness eval | about 300 | about US$1.50 |
| S9 tails (smoke test only) | under 10 | under US$0.05 |
| Optional shadow check (Q2), first month | about 30 | about US$0.15 |
| **Total paid evals (Gemini)** | **about 800** | **about US$3.50 to US$4 (about RM 16 to RM 18)**, plus US$0 to US$2 for Vision |

**Running cost after the work:** each document that rules read saves about US$0.004 and one AI call. The bigger gains are certainty (the same answer every time), a hostel no longer recorded as the university, and no dependence on 2.5.

## 9. Hours log (owner, 28 Nov 2026)

**How the back-dated rows were made.** The hours to 28 Nov are an ESTIMATE, not a timesheet. A script read the git commit times and the session-record times (counts only, never the text), from 18 Nov 2026. It counts a 15-minute slot as active when a record or a commit names the sprint. A slot shared by several sprints is split between them. A record that names 3 or more sprints (a plan or a status report) counts for none. **Clock hours** count each slot once. **Agent hours** add up agents that worked at the same time, so they are larger. Idle time inside an active slot counts in full. Confidence: high = the sprint has its own OCR-n name or branch; medium = some old names are shared; low = the old short name (S0, S4, S5, S6) is matched only next to "OCR-first".

| Sprint | Dates | Commits | Clock h | Agent h | Confidence |
|---|---|---|---|---|---|
| OCR-1 | 18-28 Nov | 4 | 4.1 | 9.5 | low |
| OCR-2 | 18-28 Nov | 3 | 7.9 | 21.0 | medium |
| OCR-3 | 18-28 Nov | 4 | 4.7 | 10.3 | low |
| OCR-4 | 18 Nov | 16 | not measured | not measured | none: its old name "S-visible" is also OCR-9's; probably a few hours |
| OCR-5 | 18-28 Nov | 2 | 5.1 | 17.6 | low |
| OCR-6 | 21-27 Nov | 0 after 18 Nov | 2.3 | 6.9 | medium |
| OCR-7 | 21-27 Nov | 4 | 1.4 | 3.7 | medium |
| OCR-8 | 19-28 Nov | 21 | 11.2 | 28.3 | medium |
| OCR-9 | 20-28 Nov | 17 | 9.9 | 22.9 | medium |
| OCR-10 | 18-28 Nov | 7 | 6.0 | 12.7 | low |
| OCR-11 | 21-28 Nov | 12 | 5.6 | 18.8 | high |
| OCR-12 | 21-28 Nov | 18 | 12.8 | 42.7 | high |
| OCR-13 | 21-28 Nov | 11 | 8.0 | 29.8 | high |
| OCR-14 | 20-28 Nov | 72 | 11.4 | 49.7 | high |
| OCR-15 | 27-28 Nov | 8 | 2.0 | 8.2 | high |
| OCR-16 | 27-28 Nov | 7 | 1.6 | 9.0 | high |
| OCR-17 | 21-28 Nov | 3 | 0.7 | 3.4 | medium |
| OCR-18 | 23-27 Nov | 1 | 0.6 | 1.1 | medium |
| OCR-19 | 23-28 Nov | 9 | 3.7 | 13.6 | high |
| OCR-20 | 24-28 Nov | 18 | 5.5 | 20.4 | high |
| TD-699 | 21-27 Nov | 1 | 0.4 | 0.9 | medium |
| TD-701 | 21-28 Nov | 2 | 1.4 | 2.8 | medium |
| TD-702 | 21-28 Nov | 5 | 6.6 | 17.5 | high |
| TD-710 | 23-28 Nov | 14 | 11.7 | 37.9 | high |
| TD-740 | 25-27 Nov | 13 | 3.4 | 13.5 | high |
| **Total to 28 Nov (OCR-4 left out)** | 18-28 Nov | 272 | **about 128** | **about 402** | |

| Sprint | Dates | Commits | Clock h | Agent h | Confidence |
|---|---|---|---|---|---|
| TD-778 (OCR reading sprint 1) | 28-29 Nov | 5 | about 3 | about 7 | medium |
| OCR truth reader (TNB/BC/STR) | 29 Nov | 2 | about 0.8 | about 1.2 | high |

Rows after 28 Nov are the builder session's own estimate at close.

Work before 18 Nov (the first planning) is not counted. **From now on:** at each OCR sprint close, the lead adds one row here with that sprint's clock hours and agent hours, in the same docs change.
