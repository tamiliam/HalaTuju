# Check 2 fixes: one asker, one box, better interview questions (roadmap)

**Status:** APPROVED 17 Dec 2026 (owner reply "all a": Q1 to Q8, Q10, Q12 and Q14 = (a); `docs/decisions.md`). Written 16 Dec 2026. Plan only: nothing is built before release v3.2.0 (about 21 Dec 2026; the freeze holds until then).
**Owner rulings it obeys:** `docs/decisions.md`, 16 Dec 2026 (three bullets): the Check 2 design input (1) to (4), and the reply "1a 2a" (1a = a duplicate ask is WARNED, never blocked; 2a = TD entries plus one plan with an adversarial review).
**Owner ruling added in round 2:** `docs/decisions.md`, 16 Dec 2026 (commit 46bb69f35): "Confirm it at interview shouldn't be a cop out. The AI prediction system gets its input from document chip system. Check 2 should interact with the AI prediction system for input, and perhaps even to provide feedback, if that would make them work in sync." Sections 3.9 to 3.11 and phases CK2-22 to CK2-27 answer it.
**Source study:** the Check 2 study of 16 Dec 2026 (six months of submitted cases, counts only), recorded as TD-1180 to TD-1206 in `docs/technical-debt.md`. Round 2 adds the card-versus-interview study (last three months, live documents, counts only), recorded as TD-1210 to TD-1217.
**Sister plan:** `docs/plans/2026-12-16-guna-2-roadmap.md` (Guna 2.0, the student ask cards). Section 8 lists where the two plans touch the same files and the order between them.
**Changed by the untangle roadmap** (`docs/plans/2026-12-16-untangle-roadmap.md`, approved 16 Dec 2026, section 7): the build order in section 8 and the CK2-04, CK2-15, CK2-22, CK2-25 and CK2-26 phases gain untangle points, each marked "Untangle".
**Workflow:** `Settings/_workflows/implementation-planning.md`. Every phase is a sprint (`sprint-start.md` / `sprint-close.md`).
**UI prototype:** https://claude.ai/artifact/Ks8zKRMTXpwxsuVUnYn3Wc (Claude Design). Owner gave "picture ok" on 16 Dec 2026, and again after two changes (version 1797432060-d486; `docs/decisions.md`), so phases CK2-02, CK2-03, CK2-17 and CK2-20 may build from it.

---

## Sprint IDs (standard of 17 Dec 2026)

Sprint IDs follow the Sprint naming standard (`Settings/_workflows/implementation-planning.md`). Plan code: `CK2`. CK2-00 is an owner and helper step with no build; CK2-01 to CK2-27 are build sprints, numbered in the phase table order of section 6.1 (the run order is in section 8).

### Status

| ID | Goal | Status | Commit |
|---|---|---|---|
| CK2-00 | Owner words, picture ok, library sign-off, read-only facts (no code; owner and helper step) | planned |  |
| CK2-01 | The ask ledger and the warnings (server) | planned |  |
| CK2-02 | The "Requests and Clarifications" box (web) | planned |  |
| CK2-03 | The ask form (TD-1186, TD-1192, TD-1185) | planned |  |
| CK2-04 | One sync door, the version stamp, a read-only GET (TD-1200, TD-1206 part) | planned |  |
| CK2-05 | Backend consumers on one machine-source helper (no behaviour change) | planned |  |
| CK2-06 | Web consumers on machine sources (no behaviour change) | planned |  |
| CK2-07 | Check 2 takes over the Check 1 codes: academic and pathway | planned |  |
| CK2-08 | Check 2 takes over the Check 1 codes: identity and income (incl. TD-1182, TD-1191) | planned |  |
| CK2-09 | Close the legacy path | planned |  |
| CK2-10 | One optional list (TD-1189 label part) | planned |  |
| CK2-11 | Re-asks across sources (TD-1183, TD-1184) | planned |  |
| CK2-12 | Pension (TD-1188, TD-1198) | planned; also takes INC-06 (owner, 17 Dec 2026): read the amount and the earner name, and a pension passes the income gate like a payslip |  |
| CK2-13 | New Check 2 clarifies (TD-1189, TD-1190, TD-1193 to TD-1197) | planned; INC-10 (said versus shown) runs after it; the INC-05 per-working-member ladder is named scope here with CK2-11 (owner, 17 Dec 2026) |  |
| CK2-14 | Late gaps (TD-1199) | planned |  |
| CK2-15 | Sponsor-text leak scan and final gates (TD-1204, TD-1202) | planned |  |
| CK2-16 | Profile staleness, the `_render_qa` filter, confirmed facts (TD-1201, TD-1203, TD-1205) | planned |  |
| CK2-17 | The Interview box soft gate | planned |  |
| CK2-18 | The question library, the ledger read, the dedupe | planned |  |
| CK2-19 | Prompt, post-filters, the device rewrite | planned |  |
| CK2-20 | "Suggest 3 more" and the "Left out" list (web + API) | planned |  |
| CK2-21 | The "couldn't save" log (conditional: only if CK2-00 shows it matters) | planned |  |
| CK2-22 | One interview-bound list and one text source (TD-1212, TD-1213) | planned |  |
| CK2-23 | Check 2 asks first (TD-1214; the IC photo ask on a conflict copy) | planned |  |
| CK2-24 | Feedback: the upload calls the door (TD-1215) | planned |  |
| CK2-25 | Accept a matching IC copy (TD-1217; IDENTITY) | planned |  |
| CK2-26 | A declaration in the payslip slot shows as a support letter (TD-1210; MONEY) | planned |  |
| CK2-27 | Informal earners are never told to bring a payslip (TD-1211) | planned |  |

### Old to new names

Records written before 17 Dec 2026 (decisions.md, technical-debt.md, CHANGELOG) use the old names.

| New ID | Old name |
|---|---|
| CK2-00 | X0 |
| CK2-01 | X1 |
| CK2-02 | X2a |
| CK2-03 | X2b |
| CK2-04 | X3a |
| CK2-05 | X3b |
| CK2-06 | X3c |
| CK2-07 | X3d1 |
| CK2-08 | X3d2 |
| CK2-09 | X3e |
| CK2-10 | X4 |
| CK2-11 | X5 |
| CK2-12 | X6a |
| CK2-13 | X6b |
| CK2-14 | X6c |
| CK2-15 | X7a |
| CK2-16 | X7b |
| CK2-17 | X8 |
| CK2-18 | X9a |
| CK2-19 | X9b |
| CK2-20 | X9c |
| CK2-21 | X10 |
| CK2-22 | X11a |
| CK2-23 | X11b |
| CK2-24 | X11c |
| CK2-25 | X11d |
| CK2-26 | X12a |
| CK2-27 | X12b |

## 1. Why

The Check 2 study found four kinds of problem.

1. **Three askers that never talk to each other.** The system (`resolution.sync_resolution_items`, from the Check 1 verdict), Check 2 (`check2_queries.sync_check2_queries`) and the reviewer (`add_officer_item`) each raise asks. Each only checks itself. 55% of the reviewers' typed document asks repeated an ask that already existed, or a paper the slot already held (TD-1180). A parent IC can be asked twice (TD-1182). About 101 Check 2 asks re-asked a paper the slot held (TD-1184).
2. **The reviewer cannot see what was already asked.** The cockpit box ("Outstanding") hides closed and waived asks (TD-1181). It also builds its list by WRITING to the database on a read (TD-1200).
3. **Gaps no one asks about.** For example: pension on newer cases, a sick parent, maintenance after a parent left, a large gap between stated and documented income, and new gaps found after the interview starts (TD-1186 to TD-1199).
4. **Interview questions and profiles drift.** The question suggester sees only typed answers, by code (TD-1173). Reviewers delete about 4 in 10 suggestions. One wording breaks the fixed-bursary rule. Profiles can go stale, and finals can be written too early. Raw scores can reach sponsor text (TD-1201 to TD-1205).
5. **"Confirm it at the interview" is used as a way out (round 2).** The card-versus-interview study found:
   - A declaration with an amount, put in the payslip slot, is shown as a payslip: a pay-period Date chip that is always "unknown" (amber) and payslip advice (TD-1210). Self-employed and other informal earners are told to bring a payslip they cannot have (TD-1211).
   - The card's "For the interview" line and the interview agenda are built from two different lists, so they disagree (TD-1212). The same finding is worded four ways, and an IC is worded two ways (TD-1213).
   - Nothing asks for the paper that could settle an "interview" item before the interview (TD-1214), and a new upload does not make Check 2 look again (TD-1215).
   - The declaration read has no issue date (TD-1216). A certified IC photocopy is read as "not genuine" (TD-1217). The owner ruled on 16 Dec 2026 that a certified or clear copy is accepted when its name and IC number match the other papers (section 3.11, CK2-25).

The owner's answer (16 Dec 2026): **one versioned Check 2 engine raises every pre-award ask**, taking the Check 1 verdict codes as input. The reviewer gets **one box, "Requests and Clarifications"**, that shows everything asked, by whom and with what result. Duplicates are **warned, never blocked**.

## 2. Rules this plan must keep

| Rule | Where it comes from | What it means here |
|---|---|---|
| Duplicate asks are warned, never blocked | Owner 1a, 16 Dec 2026 | The reviewer sees "Already asked by ... on <date>" and may still press "Send anyway". No phase adds a refusal. |
| One versioned engine for pre-award asks | Owner design input (2), 16 Dec 2026 | Check 2 raises every pre-award ask; the Check 1 verdict codes are its input. Each ask carries the engine version that raised it. |
| Post-award tasks stay outside | Owner design input (2) | `bank_details_missing` and the Vircle set-up task stay in `resolution_postaward`, untouched. |
| Officer-only confirm codes move too, and stay hidden | Owner design input (2) | The confirm codes the student never sees today (not in `STUDENT_DOC_REQUEST_CODES`) move into Check 2 with a hidden flag. A test pins that the student never sees them. |
| Identity rails apply | Owner design input (2); `docs/domain-rules.md` | Identity codes (IC, NRIC, names, parent IC, birth certificate, guardianship) are in the move, so those phases are Opus builds, adversarial review and an owner phone check. |
| One optional list, marked and folded | Owner design input (4) | One rule says which asks are optional. The box folds them under "Optional" with a dashed outline and a dashed-ring icon. |
| Different icons per state | Owner design input (4) | Amber clock = waiting; green tick = uploaded or answered; grey dash = declined; eye = reviewer-only check. |
| Interview box soft gate | Owner design input (3) | The Interview box shows fully once times are proposed, a booking exists or notes exist; before that it is folded ("Prepare questions ›"). |
| Motivation and grit is a standing interview section | Earlier owner ruling | Human judgement, never asked of the student in writing. It stays; only its prompts come from the question library. |
| Fixed bursary | `docs/domain-rules.md`; `gap_engine.GAP_PROMPT` | No question may ask the student to "bridge the gap" or imply a top-up. |
| Need stays on auditable income evidence | `halatuju_need_signal_principle` | New asks about health, maintenance, rent or debt record facts for the reviewer. They never feed need or eligibility by themselves. |
| "Confirm at interview" is not a way out | Owner ruling, 16 Dec 2026 (commit 46bb69f35) | Check 2 reads the prediction's open items as input and first asks for the paper or answer that could settle them. Only what no paper can settle, or what the student could not give, goes to the interview, as a specific question (section 3.9). |
| Documents decide; a tap never sets the route | `halatuju_documents_decide_route`; owner D2 = (a), decided 16 Dec 2026 (section 11) | A typed answer is a fact for the reviewer and the interview. It never changes a chip colour or a band. |
| A declared or informal amount is Probable at best | Ruling #374; `income_informal_cap.py` | A clean family STR stays Certain; a formal payslip, EPF or pension path is not informal. Fix 1 (CK2-26) changes how a declaration looks, never this cap. |
| Tamil is written by hand | Project i18n rule | No machine translation of Tamil copy. ms and ta land in the same change as en. |
| No file over 600 lines; a ledgered file may not grow | `docs/code-standards.md` | Split first, in its own commit, moves only. |
| Lead-owned files are not touched | Lead | `rulings.py`, `adapters.py`, `eval/replay/settings.py`, `prediction_metrics.py`, `ai_score.py`, `verdict_context.py`, `vocab_engine.py`, the goldens, `docs/card-points-system.html`. If a phase finds it must change one, it stops and asks the lead (section 11). |
| A model's files change only with a version bump | `test_model_versions.py`, `test_model_digest.py` | `income_engine/*.py` belongs to the `verdict_engine` model, so any phase that edits it bumps `verdict_engine`. The new Check 2 asks register (CK2-04) gets the same guard. |
| Paid AI runs only on the owner's yes | `halatuju_api/CLAUDE.md` | Tests mock the model. No paid run, no `refresh_sponsor_profiles`, and no `profile_engine.PROMPT_VERSION` bump (it re-drafts every unedited profile) without the owner's word. |

## 3. Design

### 3.1 The box: "Requests and Clarifications" (owner design input 1 and 4; TD-1180, TD-1181)

The cockpit box now called "Outstanding" (`OutstandingPanel.tsx`) becomes **"Requests and Clarifications"**, in two parts.

- **Asked by HalaTuju checker** (top). Every machine ask (Check 2, and the old system asks until they close), with a "Check 2 · vN" chip showing the engine version that raised it.
- **Asked by the reviewer** (below). Every officer ask. The "Raise a query" / "Request a document" form sits in this part.

Each part lists **open and closed asks**. Closed and waived asks stay visible in a folded "already asked" list (TD-1181). Every row has a state icon: amber clock = waiting; green tick = uploaded or answered; grey dash = declined; eye = a reviewer-only check the student cannot see.

Optional asks sit in a folded **"Optional"** group with a dashed outline and a dashed-ring icon (section 3.3).

**The duplicate warning (TD-1180).** When the reviewer picks a document type (and a family member, where that applies) that is already asked, answered, declined or held in the Check 1 slot, the form shows: "Already asked by HalaTuju checker on <date>. The student declined: <reason>. You can still send it." It has a **"Send anyway"** button. The server sends the warnings; the browser only draws them (serve, never derive).

The reviewer manual pages (`faq-reviewer-later.tsx`, `role-reviewer.tsx`) say "Outstanding" ten times; they change in the same phase.

### 3.2 One engine for pre-award asks (owner design input 2)

**Today.** There are three askers. `sync_resolution_items` turns the Check 1 verdict codes into `source='system'` items through `CODE_TO_TICKET` (with `_HIGHER_TICKETS`). `sync_check2_queries` raises `source='check2'` items. `add_officer_item` raises `source='officer'` items. Two partial unique constraints in `models/review.py` (`uniq_system_resolution_per_code`, `uniq_check2_resolution_per_code`) keep one item per code within each machine source. Asks carry no version.

**After.**

1. **One entry point.** `asks_sync.sync_pre_award_asks(application)` is the only door that raises or reconciles pre-award machine asks. Fourteen call sites in twelve files call one or both syncs today (a grep of 16 Dec 2026), in different orders and with different gates (the full list is in CK2-04, table "Callers today"). All of them call the one door. `services/querying.py` is NOT a caller: only its `auto_queries_allowed` docstring (lines 55-56) names the two syncs. The post-award tasks keep their own writers (`resolution_postaward.py:38`, `vircle.py:76-78`), outside the door.
2. **The cockpit GET only reads (TD-1200).** `detail_blocks.get_resolution_items` stops calling the syncs. The sync runs on the student's own list, on an upload, on a document removal, on a results re-file, on a route switch, on a status change into `profile_complete`, in the jobs, and on the reviewer's explicit "Check again" action. This also removes the race between two reviewers opening the same case.
3. **Check 2 owns the Check 1 codes.** A new module `check2_from_verdict.py` holds the code map that is now `CODE_TO_TICKET` and `_HIGHER_TICKETS`: the same codes, kinds, doc types and member params. Check 2 reads the Check 1 verdict codes and raises them as `source='check2'` items, through the same dedupe as its own asks. Within one engine, the parent IC ask has one owner (TD-1182).
4. **Hidden confirms.** The confirm codes the student never sees today keep that rule through one set, `CHECK2_HIDDEN_CODES`, read by `item_student_visible`. A test walks every code and pins the student view to match today's answer exactly.
5. **A version stamp on every ask.** `ResolutionItem` gets a nullable `engine_version` column (one additive migration). Check 2 gets a version register `model_versions/check2_asks.json` and a model entry in `model_table.py`, with a constant `CHECK2_ASKS_VERSION`. The digest guards then make any change to the ask files bump the version. Officer items keep `engine_version` null.
6. **Post-award stays outside.** `resolution_postaward` (`bank_details_missing`, the Vircle task) is not moved.

**Existing open system items: leave them to finish (recommended).** No data migration. Open `source='system'` items keep their rows. A small legacy path in `resolution.py` may still RESOLVE them (auto-resolve when the gap clears; resolve on upload), but it never CREATES a new system item. When a legacy item stays open, Check 2's dedupe treats it as "already asked" and does not raise a twin. When the live count of open system items whose code is in `CODE_TO_TICKET` reaches zero (a counts-only probe by the lead's helper), phase CK2-09 deletes the legacy creation code. The post-award system items (`bank_details_missing`, the Vircle task) stay `source='system'` for good, and their writers rely on `uniq_system_resolution_per_code` (`models/review.py:96-98`): `resolution_postaward.py:38` catches its `IntegrityError`, and `vircle.py:76-78` uses `get_or_create`. So CK2-09 does NOT drop the constraint (review B1; see CK2-09).

- *Why not migrate the rows to `source='check2'`?* A rewrite of live rows on the identity path is a production data edit, and the two partial constraints make a clash possible (the same code open under both sources). Leaving them to finish costs nothing and is reversible. The alternative is owner question Q1.

**Consumers that branch on source.** About 20 backend files and 20 web files test `source == 'system'` or `source == 'check2'`. Before any code moves, phase CK2-05 gives them one helper, `MACHINE_SOURCES = ('system', 'check2')` (with `is_machine_ask(item)`), with no behaviour change. Phase CK2-06 does the same in the web. After that, the move (CK2-07 and CK2-08) changes no consumer. The CK2-05 guard allow-lists the files that legitimately write or test `'system'`: `resolution.py`, `models/review.py`, `resolution_postaward.py` and `vircle.py`.

**Card points (KEY document).** As far as this plan could read, no consent blocker reads `ResolutionItem` rows (`services/consent_blockers.py` does not), so the move should not change what blocks consent. The CK2-07 and CK2-08 builder must confirm this first. If any blocker does read them, the builder stops: the KEY doc `docs/card-points-system.html` is lead-owned (owner/lead question Q9).

### 3.3 One optional list (owner design input 4; TD-1189 label part)

Today two rules answer "is this ask optional?":

- `ask_tiers.weight_for` returns 'useful' for a Check 2 document ask whose `DOC_TIERS[code]` is USEFUL (tier table `docs/plans/income/income_s2_tier_table.md`).
- `optional_asks.is_optional` reads the `DOC_SPECS` optional flag and the REASONS lists (EPF; water and electricity rechecks; school leaving certificate).

They become **one rule in one home**, `optional_asks.is_optional(item)`. `ask_tiers` keeps the weights for ordering only, and asks `is_optional` for the label. The server sends one `optional` boolean. Both the student view and the box use it for the "Optional" marker, the folded group and the Decline button.

**Eligibility guard.** A pinned test walks every income-gate document (`services/income_gate.py`: slip, EPF or support document, any one) and every identity document. It asserts that no document the gate NEEDS, on a route where it is the only proof left, is labelled optional. Making a gate-needed paper optional, or an optional one compulsory, is a rule change that needs the owner.

### 3.4 The duplicate guard across all askers (TD-1180, TD-1182, TD-1183, TD-1184)

One pure module, `ask_ledger.py`, answers "what has already been asked or held for this doc type and member?". It reads all three sources (system, check2, officer) in every state (open, resolved, waived, declined), plus the Check 1 slot (a document already held: readable, unreadable or stale). It is used in three places.

1. **Officer form (CK2-01, CK2-02).** The admin endpoint returns `warnings` with the new item. A new preview endpoint lets the form warn before sending. **Warn only.** The item is always created when the reviewer sends.
2. **Check 2's own raise (CK2-07 and CK2-08, CK2-11).** Check 2 skips a document ask when the slot holds a readable, current paper of that type for that member, and words it as a recheck when the paper is unreadable or stale. This removes the roughly 101 unexplained re-asks (TD-1184). CK2-00 first measures how many of the 101 held an unreadable or stale paper: those asks were right.
3. **Officer upload (CK2-11, TD-1183).** An upload against an officer request runs the sync for the same doc type and member at once. Any matching machine ask then closes in the same request, instead of waiting for the next sync.

### 3.5 The Interview box soft gate (owner design input 3)

`cockpitStages.showsInterviewStage` today shows the Interview box for every case that is post-submission, not closed and assigned. After this change:

- the box shows **fully** once times are proposed, a booking exists or notes exist;
- before that, it shows **folded**, as one line, "Prepare questions ›". It opens into the agenda (section 3.6) without the booking parts.

The facts it needs (any proposed slot, a booking, any note) are served by the API. `deriveCockpit.ts` passes them on and `InterviewPanels.tsx` draws the folded or full form. The study found 48 of 403 sessions with no slots (42 of them offline interviews). Those still get the full box once notes exist. A reviewer who interviews offline therefore opens the folded box, writes a note, and the full box appears. The prototype shows this.

### 3.6 Interview questions (study facts; TD-1173)

**What the study found.** The suggester (`gap_engine.py`, usage source 'gap_spotter', on demand, 3 per press) ran 46 times in six months. Its `_answered_summary` sees only typed student answers, labelled by code, not by question text (TD-1173). Reviewers deleted 37% of anomaly items, 38% of AI gap items and 42% of `device_in_funding` items. The `device_in_funding` wording ("If we can only support partially, how would you bridge the gap?") breaks the fixed-bursary rule. Reviewers cannot add their own line. The verdicts `still_unclear` and `new_concern` were never used. The best 160 reviews covered other aid (92%), siblings (91%), monthly expenses (89%), course choice (86%), housing (82%), and each earner's work and how steady it is (81%). The AI over-asks academics and resilience. It under-asks transport, hostel, part-time work and how steady the earner's work is.

**The five parts.**

1. **A question-type library**, signed off by the owner (draft below). It lives in code as `interview_library.py` (one table: type key, why, sample questions en/ms/ta, skip rule). It drives the suggester's buckets, the post-filter and the motivation and grit prompts.
2. **The suggester reads the full ledger.** `_answered_summary` is replaced by a ledger read (`ask_ledger`, section 3.4). It lists every Check 2 and reviewer ask with its real question text (Guna GUN-02's `question_text(item, lang)`) and its state (answered, unanswered, declined, waived, uploaded), plus earlier findings (anomalies, verdict notes). **A deterministic dedupe** maps each ledger row to a library type. When a type is already answered, the suggester does not ask it again: it is listed under "Left out: already answered", with the line that answered it.
3. **Prompt tightening and post-filters.** The prompt gets the library types with their skip rules and a short quota: at most one academic or resilience question unless the ledger shows an academic flag. After the model answers, a filter drops any question whose type is "left out", any "bridge the gap"/top-up wording, and any question asking the student to put motivation in writing.
4. **No reviewer-added lines.** The Interview Stage box has no "+ Add your own question" button (owner, 16 Dec 2026, `docs/decisions.md`). "Suggest 3 more" is the existing paid press.
5. **The device question rewrite.** `device_in_funding` gets new wording that keeps the bursary fixed. It asks how the student will get a working laptop or device, and whether they already have one or share one, and never asks how they would fill a shortfall. Owner signs off the wording in en, ms and ta (Tamil by hand). Draft en: "Do you have a laptop or device you can use for your course? If not, how do you plan to get one?"

**Draft question-type library (for the owner's sign-off; CK2-00).** Coverage figures are from the best 160 reviews.

| Type | Why it matters | Sample questions (1-2) | When to skip |
|---|---|---|---|
| Other aid (92%) | A fixed bursary should not double up; other aid changes the picture of need. | "Have you applied for or received any other scholarship, loan (PTPTN) or aid for this course?" "When will you hear back?" | The ledger already holds a typed answer or a document about other aid. |
| Siblings (91%) | Siblings studying or working change household cost and income. | "How many brothers and sisters are still studying, and at what level?" "Does any sibling help the family with money?" | The family list names every sibling with a status and no gap is open. |
| Monthly expenses (89%) | Shows whether the stated income covers the family's real costs. | "Roughly how much does your family spend each month on food, rent and bills?" "What is the biggest monthly cost?" | Never skip fully; ask only the missing part if the income-gap clarify was answered. |
| Course choice (86%) | Checks the student has a real plan for this course. | "Why did you choose this course and this place?" "What do you want to do after it?" | Statement of Intent already answers both and the reviewer has no doubt flag. |
| Housing (82%) | Rent or a home loan is a large fixed cost; hostel vs home changes the student's costs. | "Does your family rent or own the home? About how much is the rent or loan each month?" | The ledger holds a rent or housing answer. |
| Earner's work and how steady it is (81%) | A steady salary and daily-paid work are very different levels of need. | "What work does your father/mother do, and is it every month or only some months?" "Has the work changed in the last year?" | Every earner has a current payslip or EPF read as steady, or a confirmed STR. |
| Transport (under-asked) | Daily travel to campus can be a large hidden cost. | "How will you travel to campus each day, and about what will it cost?" | Student lives in the hostel and the ledger says so. |
| Hostel (under-asked) | Hostel place and fee decide where the money goes. | "Have you got a hostel place? What is the fee each semester?" | Offer letter or ledger already shows hostel status and fee. |
| Part-time work (under-asked) | Shows the student's own effort and time pressure. | "Do you plan to work part-time while studying? What kind of work?" | Already answered in the ledger. |
| Academic dip (over-asked; limit 1) | Only when a real drop or weak subject needs explaining. | "Your results in <subject> were lower than the others. What happened?" | No academic flag from Check 1 or the reviewer. |
| Motivation and grit (standing section) | Human judgement of drive and resilience, by ruling never asked of the student in writing. | Prompts for the reviewer, e.g. "Tell me about a time things were hard at home or school and what you did." | Never skipped; the reviewer judges it live. The library only fills its prompts. |
| Device (rewritten `device_in_funding`) | A course that needs a laptop; the bursary is fixed. | "Do you have a laptop or device you can use for your course? If not, how do you plan to get one?" | The ledger says the student has a device. |

**Cost per press (paid Gemini).** The press calls the profile engine's model cascade (a Flash-class model) once: about 4,000 to 8,000 input tokens (profile inputs plus the ledger; the ledger adds about 1,000 to 2,000) and up to about 1,500 output tokens. At Flash-class prices that is **about US$0.01 per press (well under RM0.10)**. At the study's rate (46 presses in six months) the cost is a few ringgit a year. **This is an estimate**: CK2-18 records the real token counts through the existing usage log, and the owner sees the figure before CK2-19 ships (open fact F5).

### 3.7 Profiles (TD-1201 to TD-1205; TD-1173)

- **TD-1204 (high, sponsor-facing).** Rubric scores, interview verdict labels and the officer's free-text `verdict_reason` reach the final profile input raw. Fix in two layers. (a) `profile_inputs` stops sending scores, bands and the verdict reason into the final's input. (b) `pool.py` adds a publish-time scan next to the PII scan (`pool.py:259,338`). It refuses to publish an anon profile that holds a score pattern (n/5), a band word or a genuineness word ('suspect', 'genuine', ...) or a "[deleted]" interview line. The owner approves the word list. A test seeds each banned form and asserts the publish refuses. A one-off read-only scan of existing anon profiles (counts only, by the lead's helper) tells the owner whether any live sponsor text already holds them (open fact F6).
- **TD-1202.** Trace which path wrote the six early finals (CK2-00, read-only). Then both `refresh_sponsor_profiles` and `services/querying._maybe_autofinalise` go through `profile_finalise.queue_finalise`'s gates. A test pins that no final is written before interview start.
- **TD-1201.** The profile stores an input fingerprint (a hash of the inputs it was drafted from). The cockpit shows "Out of date" when today's inputs hash differently. An unedited draft is re-drafted on the next refresh run. An edited one shows the reviewer what changed, instead of being skipped silently. No `PROMPT_VERSION` bump (that re-drafts every profile and is paid).
- **TD-1203 (with TD-1173).** `_render_qa` passes only answered student items: not waived, not officer-internal, not hidden confirms. TD-1173 (question text instead of codes) is fixed by Guna GUN-02 in the same function, so CK2-16 builds on top of it.
- **TD-1205.** An allowed list of confirmed facts (household size confirmed, pathway confirmed, NRIC confirmed; key document facts) is added to the profile input as plain words. No raw codes, no scores.

### 3.8 The "couldn't save" decline

Students decline some optional asks with a reason like "couldn't save". There is no such reason code: the REASONS lists are not_have, cannot_get_now, choose_not_to_give and other, so the words probably sit in `declined_note` under "other". There is also no log of failed uploads. So:

1. **Investigate first (CK2-00, read-only, counts only).** Count declines whose `declined_note` points at an upload failure, by doc type and month. Check the web's upload error paths for a message that could lead a student to give up (size, type, timeout).
2. **If the count is material** (owner question Q8), phase CK2-21 adds a failed-upload log with **no PII**: application id, doc type, error class, file size bucket, file type, time. There is no file name and no content. It is a new table with RLS on and a service_role policy, and the reviewer sees a "1 failed upload" line in the box.

### 3.9 Check 2 and the AI prediction in sync (owner ruling 16 Dec 2026; round 2)

"The AI prediction" here means the live card and verdict read: `verdict_engine.build_verdict(application)` (`verdict_engine.py:509`), built from the document chips. It is rebuilt live on every call and is not stored (only `rescore_pending_decisions` keeps decision scores). `ai_score.py` is lead-owned and is not touched.

**How it works today (code read, 16 Dec 2026).**

*Input: Check 2 does not read the "interview" items.*
- A card that is not Certain carries `unresolved` items. Several of them end in "confirm at interview".
- The interview agenda (`views_admin/interviews.py`, `interview_agenda_full`) folds only five codes, `_NEEDS_INTERVIEW_AMBERS`: `income_unverified_needs_interview`, `income_above_b40_line`, `academic_grade_uncertain`, `higher_results_grade_uncertain`, `ic_service_down`. Anomalies and the standing motivation section are added beside them.
- The agenda misses two codes that ARE emitted as unresolved:
  - `income_declared_probable`: `verdict_income_salary.py:249` (an approved declaration) and `:581` (Probable plus informal; reason `income_informal_cap.REASON`);
  - `income_salary_unsure`: `verdict_income_salary.py:419` (near the income limit).
- Checked and NOT unresolved, so they are not interview-bound items:
  - `income_salary_probable` is evidence (`verdict_income_salary.py:421`);
  - `utility_percapita_b40`, `utility_percapita_high` and `household_size_confirm` are soft evidence (`verdict_engine.py:231-233, 245`). `household_size_confirm` is also already a Check 2 confirm ask (`check2_confirms.py`).
- `income_open_reason.open_reasons` (`verdict_income_salary.py:584-587`) also fills unresolved items when a card is not Certain and has none. F10, answered by a code read (review S3): every item it returns carries `CARD_ONLY` (`income_open_reason.py:17`, `:114`), by lead ruling 2026-12-12: "for the officer's card only", no student ticket and no email. Its codes are `income_open_reason.CODES` (earner IC, STR, birth certificate, guardianship and patronymic codes) plus the fallback line from `verdict_engine._income_open_item` (`:104`), which is `income_unverified_needs_interview` or `income_not_means_tested`.
- `ic_low_confidence` and `document_not_genuine` are NOT in `CODE_TO_TICKET`. They surface in two places: as anomalies (`anomaly_engine.py:358-366` and `:387-415`; the agenda's IC line is the anomaly `parent_ic_low_confidence`, `:369-375`) and as verdict unresolved items (the genuineness caveat, `verdict_ladder.py:193-215`).
- The card's "For the interview" line (`halatuju-web/src/lib/cockpitVerdict.ts:136-145`) is built ONLY from evidence soft signals: `INTERVIEW_SIGNALS` (`utility_percapita_b40`, `utility_percapita_high`, `utility_hardship`) and `INCOME_NOTED_SIGNALS` (`unemployment_epf_corroborated`, `household_size_confirm`). It never reads the agenda or the unresolved items. That is why the card and the agenda disagree (TD-1212).

*Feedback: an upload re-runs the prediction, but Check 2 does not look.*
- After a paper is read (`upload_read.run_read`, line 524), `upload_read.judge` (line 284) calls `sync_resolution_items(app)` at `upload_read.py:371-372`. That rebuilds the verdict live and syncs the SYSTEM asks only. `resolve_doc_items_for_upload` (line 389) then closes the doc request the paper answers.
- `sync_check2_queries` is NOT called on upload. Check 2 catches up only at the next trigger: the student's list GET (`views/resolution.py`), the cockpit GET (`detail_blocks.py:263-264`, removed by CK2-04), assignment, confirmation, querying, query emails, or the `send_due_query_emails` and `family_quiet_sync` commands (TD-1215).
- So the answer to "does a new upload re-run Check 1 and the prediction?" is: yes for Check 1 reading and the prediction (live), no for Check 2.

**The design.**

1. **One interview-bound list (fix 2).** NEW server module `interview_bound.py` holds one row per code: the code, its "closing ask" (the paper or answer that could settle it, or none) and its interview question key. Its first rows: the five `_NEEDS_INTERVIEW_AMBERS` codes, `income_declared_probable`, `income_salary_unsure`, `ic_low_confidence` and `document_not_genuine`. The builder checks that each code is emitted as unresolved before adding it.
   - **`CARD_ONLY` items are left out (F10; lead ruling 2026-12-12).** An item that carries `CARD_ONLY` (every `open_reasons` item) adds no row and never gets a closing ask: an officer card reason is never asked of the student. Its fallback `income_unverified_needs_interview` stays on the agenda as it is today. Any change to this needs a lead ruling first (Q11).
   - **The IC rows need a check first.** `ic_low_confidence` and `document_not_genuine` are anomalies as well as verdict items, and neither is in `CODE_TO_TICKET`. The CK2-22 builder first confirms which of the two the agenda and the card read for each code, and keys the row on that. The phone-photo ask (design 2) depends on the answer. Under the owner ruling of 16 Dec 2026 (D1 in section 11), a copy that CK2-25 accepts raises no `ic_low_confidence` at all, so only a conflict copy reaches this list. The agenda and the card's "For the interview" line both read this one served list. The card's soft-signal notes (utilities, household size) stay, under their own "Noted" label, so nothing the reviewer sees today is lost.
2. **Ask first (input).** For each interview-bound code on the live prediction, Check 2 raises its closing ask through its normal dedupe and the ledger (CK2-01). Examples:

| Code (on the live prediction) | Closing ask, in order | Goes to the interview when |
|---|---|---|
| `income_declared_probable` or `income_unverified_needs_interview`, earner informal (`family.py:108` `INFORMAL_OCC`), declaration only (a penghulu letter is itself an `income_support_doc`) | 1. An STR upload: the existing `income_proof_missing`, or a new STR code in `DOC_SPECS` (open fact F11). A clean family STR is Certain (ruling #374). 2. Else `declared_income_evidence_missing` (asks `income_support_doc`, `check2_specs.py:93`), a paper upload | Both papers declined or not held: "Father's income rests on a declaration; no STR or support letter. Ask what the work is, how many days a month, and the usual monthly takings." Informal or declared income stays Probable at best (ruling #374/2A) |
| `income_salary_unsure` | None. The household size confirm (already a Check 2 ask) is a fact only and changes nothing; a "yes, another earner" answer never adds an earner | At once, with the near-limit fact |
| `academic_grade_uncertain`, `higher_results_grade_uncertain` | A clearer results slip (the existing `results_slip_*` ask), a paper upload | No clearer slip, or the clearer slip still does not settle the grade |
| `ic_low_confidence` (conflict only, after CK2-25) | Raised ONLY on a conflict copy: a wrong or unreadable number, signs of editing, or a name or number that does not match the other papers for that person (owner D1, 16 Dec 2026), or a page below the card-face floor (section 3.11). Then a phone photo of the real card (CK2-23 codes `ic_photo` and `{m}_ic_photo`), a paper upload. A copy that matches raises no ask; nor does a `pending`, `unproven` or `unmatched` answer (CK2-25). A number our outage left unread, or a mismatch read off a half read, is never a conflict (round 3, R3-1). No `{m}_ic_photo` while a `{m}_ic_for_str_*` ask for that member is wanted or open (round 3, R3-5) | The student cannot give one, declines, or the new photo still reads suspect |
| `ic_service_down`, `income_above_b40_line` | None (an outage; a fact) | At once, as today |

   **A typed answer never changes a colour (owner D2a).** Every closing ask above is a paper upload, or sends the case straight to the interview. A student's "yes, there is another earner" is a fact for the reviewer and the interview list only: it never adds an earner and never changes the income figure. `household_size_confirm` changes nothing on the card. Only papers move a chip or a band.

   The builder confirms the exact ask code for the STR upload (open fact F11): the existing `income_proof_missing`, or a new `DOC_SPECS` STR code.
3. **Feedback.** Every upload calls the one door (`asks_sync`) after it is judged and after `resolve_doc_items_for_upload` (`upload_read.py:389`) has closed the request the paper answers (CK2-24). Check 2 reads the fresh prediction and closes its closing ask when the code has left the unresolved items, or raises the next ask in the chain.
4. **Typed answers.** A typed answer goes to the reviewer and into the interview list as a fact ("the student says the family has no STR"). It never changes a colour (owner D2 = (a), decided 16 Dec 2026).
5. **Loop guards.**
   - Once per code per application. The Check 2 constraint `uniq_check2_resolution_per_code` (`models/review.py:100-102`) is on (application, code), so a code has one row per case (a re-open reuses that row), and a version bump never raises it again. An ask that must be per member needs a member code, as `{m}_ic_for_str_missing` and `{m}_ic_for_str_unreadable` do (`check2_specs.py:132`).
   - No re-ask after a decline: a declined closing ask sends the code straight to the interview list.
   - A closing ask resolved by an upload that did not settle the code is never re-opened; the code goes to the interview agenda (round 2, S3; pinned in CK2-24).
   - A chain has at most two steps (for example STR, then support letter).
   - **A closing ask never rides on a code whose own trigger is dead (round 3, F-B).** The moved-code reconcile auto-resolves an open item whose code is not in the verdict's wanted set (the `resolution.py` ~231-239 pattern); there is one row per (application, code) (`models/review.py:100-102`); rule (b) forbids a re-nag. `DOC_SPECS` codes such as `declared_income_evidence_missing` (`check2_specs.py:93`, raised `check2_queries.py:194`) also auto-resolve when not in `proof_wanted`. So a closing ask that reuses a verdict code whose own trigger is not live would be resolved as `system` on the next sync and the student never asked. A closing ask may reuse an existing code ONLY while that code's own trigger is live. Otherwise it uses a new closing-ask code that opens and closes on the interview-bound code and is excluded from the verdict reconcile.
   - A re-sync with no new upload and no new answer raises nothing (a test).
   - A parity test: a case with no interview-bound code gets exactly the asks it gets today.
6. **One code-to-text source (fix 6).** Today one finding has four texts: the card's held line (`en.json` key `...income_declared_probable` at line 4980), the verdict item (line 5176), the agenda (none, as the code is missing) and the narrative gloss (none in `verdict_narrative.py`, which glosses the utility lines at 111-112). The IC has two wordings: the agenda's `parent_ic_low_confidence` ("doesn't look like a genuine card", `anomaly_engine.py:369-375`, `en.json` 4691/4695) and the verdict's `ic_low_confidence` (`en.json` 5120), while the card says "Type only partly matches". The fix: one key per code, with a short "held" text and a "question" text, used by the card, the verdict item, the agenda and the narrative gloss. The IC gets one honest wording, used only for a conflict copy (an accepted copy shows no IC line; CK2-22, CK2-25). The narrative gloss costs nothing today: `VERDICT_CASE_SUMMARY_ENABLED` is off in production (`docs/deployment.md:517`).

**Why its own phase family (CK2-22 to CK2-25), after CK2-08, not folded into CK2-08.** CK2-07 and CK2-08 are parity moves: the same asks before and after, pinned by a parity test, with only the source changing. CK2-22 to CK2-25 changes behaviour on purpose: it raises new asks before the interview. Mixing the two would break the parity review that keeps the identity handover safe. The asking half (CK2-23, CK2-24) also needs Check 2 to already own the verdict codes (CK2-07 and CK2-08) and the ledger (CK2-01), so it comes after CK2-08. The display half (CK2-22: one list, one text) raises no ask, so it can run early.

### 3.10 Declarations in the payslip slot (Fix 1, Fix 4; Fix 3 link)

**Fix 1 (TD-1210).** `card_notes.py:189-199` (`_letter_items`) renames a declaration (`doc_seen = declaration`) to `income_support_doc` only when it has no amount or is not approved. With an amount it keeps the payslip name. `doc_chips_income.py:115` then reads its Date chip from the pay `period` (`_income_point(c, 'period')` for `salary_slip`), which a declaration does not have, so the chip is "unknown" (amber). `incomeNoteRows.ts` (lines 95-104) adds payslip advice. Study counts (last three months, submitted cases, counts only): 155 applications hold a payslip-slot paper read as a declaration; 140 of them carry an amount; 118 of 171 such papers have an empty period; 18 have a self-employed parent (60 across `INFORMAL_OCC`).

The fix: any `doc_seen = declaration` paper in the payslip slot shows as a support letter, with no pay-period Date chip and support-letter advice. The informal cap is untouched, so the card stays Probable at best. Removing an amber Date chip may lift some cards from Unsure to Probable: that is a money change, so MONEY rails apply (Opus build, adversarial review, owner phone check).

*The wizard.* `IncomeWizard.tsx:293` `DISPLAY_ORDER` lists `salary_slip` before `income_support_doc`. The order is display only (the sorter decides the slot), so the fix is copy, not order: the payslip slot gets one line, "A declaration or a penghulu letter? Put it under 'Support letter'", and the support-letter slot names those papers. Recommended in CK2-26; Tamil written by hand.

**Fix 4 (TD-1211).** A self-employed or other `INFORMAL_OCC` earner is never told to bring a payslip. The card advice (`incomeNoteRows.ts` `need.*` keys) picks support-letter or STR advice for these earners.

**Fix 3 (TD-1216): a Gopal 2.0 link, not built here.** The declaration read (`genuineness/declaration_doc.py`, in the `salary_doc` model) has no issue-date field; `period` is its only date. Adding an issue date changes the reader schema, needs a `salary_doc` MODEL_VERSION bump, and old papers are re-read only by a job on the owner's word. The owner rules that Gopal only recognises and advises and never changes reading, so this is a reader change done beside Gopal 2.0 phase GOP-04 (the other income slots, `docs/plans/2026-12-15-gopal-2-roadmap.md`), not by Gopal and not by this plan. Once it exists, CK2-26's support-letter Date chip can read the issue date.

### 3.11 Certified IC photocopies (Fix 5; owner ruling of 16 Dec 2026, reworked)

**The problem.** `genuineness/ic.py` (model `ic`, version 1.2.0, `:27`) treats a typed document, a printout or screenshot, or missing physical features as suspect by design, so a photocopy marked "SALINAN DIAKUI SAH" (certified true copy) reads as suspect. There is no certification field for ICs (the only stamp reader is for birth certificates, `bc_parse.py:76-119`). The study found 35 suspect parent ICs in three months, most reading like photocopies.

**The ruling (owner, 16 Dec 2026, `docs/decisions.md:24`).** A certified or clear photocopy of an IC is accepted when the name and IC number match the other papers on the case. It covers the student's IC and every family member's IC. The cross-paper match is what is trusted, not a stamp alone. The IC stays suspect only on a conflict: a wrong or unreadable number, signs of editing, or a name or number that does not match. Only then does Check 2 ask for a phone photo of the real card (CK2-23). A number we failed to read, or a mismatch read off a half read, is our failure and never a conflict (round 3, R3-1). This replaces D1 = (a) ("phone photo first, then one honest wording"), and Q13 falls away. Identity rails apply (Opus build, adversarial review, owner phone check), after v3.2.0.

**Where the rule lives: a new cross-document module, not `ic.py`.** `ic_genuineness` (`genuineness/ic.py:88-117`) is a one-image reader: it gets the image bytes and returns a status, markers and a reason. It never sees another paper, so it cannot test "matches the other papers". The rule goes in a new pure module (working name `ic_copy_match.py`, CK2-25) that reads the stored IC result and the other papers on the case and answers one question: is this IC copy accepted (five answers, below)? Every reader of IC genuineness then reads through it (CK2-25 lists them). The split with TD-1162:
- `ic.py` changes only with TD-1162 (the signature score; one `ic` MODEL_VERSION bump, never two). TD-1162 must keep two properties for this rule: (1) a front-side copy with a readable number lands at `suspect`, never `not_ic`, so the match can still accept it; (2) a typed or text-only page lands below the copy floor (the card-face floor below then becomes a score floor), so the match can never accept it.
- The match itself is cross-document, so it sits in the verdict layer (model `verdict_engine`, `model_table.py:24`), with a `VERDICT_ENGINE_VERSION` bump and a new digest.

**Five answers (narrow review round 1, B2, S2, S5; round 2, F1, F2).** For each suspect IC, `ic_copy_match` gives one answer. "The person's papers" means every live paper of a kind that could carry that person's name and number (the kinds listed under "per person" below), whatever its status and whether or not it passes the guards.

| Answer | When | What is shown and asked |
|---|---|---|
| `accepted` | The copy passes the card-face floor, has no tamper sign, a 12-digit number, no veto, and at least one paper that passes all three guards matches its name and number. | Read as `genuine` by the readers CK2-25 lists. No IC line; no ask. |
| `conflict` | Below the card-face floor (markers stored and too few true), a tamper sign, or two of the person's other papers with different 12-digit numbers (these three never rest on the card's own read). Or, only once the card's own read is complete: a number that is not 12 digits, a veto (a different 12-digit number on ANY of the person's papers; a name `mismatch` on a paper that passed guards 1 and 2), or the student's `ic_nric_mismatch`. | Read as today (suspect); CK2-22's conflict wording; CK2-23's photo ask. |
| `unmatched` (no paper, by nature) | The person has NO paper of a kind that could carry the IC, of any status: a non-earning brother or sister, a non-earning guardian, a father or mother with no birth certificate on file and no own payslip, EPF or (as the named earner) STR. Nothing differs. | The ONLY case Q15 covers. Under Q15 (a): no photo ask, no suspect line, a reviewer note; never counted as genuine. |
| `unproven` (papers exist but fail the guards) | The person has at least one such paper, but none passes all three guards with a match, and nothing differs. Examples: a suspect IC plus a suspect payslip; a combined IC + payslip scan filed as the payslip; a genuine birth certificate whose parent row was not read. Also a legacy result with no stored markers (below), and a card whose read failed on our side once the retry window has passed (round 3, R3-1). | Exactly as today: the suspect line (CK2-22 interim wording), the anomaly, the stored status. Never Q15 (a), never accepted, no photo ask (the ruling asks only on a conflict; the item stays on the agenda). |
| `pending` | Our own read is not finished (the predicates below), and no independent conflict signal is known (round 3, R3-1). | Today's anomaly and today's caveat, with CK2-22's interim wording; no conflict wording and no photo ask. It suppresses nothing. A fault inside the match also reads as `pending`, and is logged. |

**Why `unproven` is not `unmatched` (round 2, F1).** Today a member whose only papers fail the guards shows a suspect line (`parent_ic_sources.py:39-58`; `anomaly_engine.py:358-375`). If Q15 (a) covered them, two doubtful papers would hide each other's doubt, and a family could withhold or degrade the matching paper to reach the quiet answer. So only "no paper by nature" is quiet; any paper on file that fails the guards keeps today's line. Fail closed: a different 12-digit number on any of the person's papers, even a suspect, unscored or same-file one, is a conflict.

**The `pending` predicates (round 2, F2).** Named, so `pending` always ends:
- the card: `read_errors.ic_second_opinion_deferred(doc)` (`read_errors.py:132-146`; true only inside its window) or `read_errors.ic_busy_read_owed(doc)` (`read_errors.py:161-170`; ends when the hourly sweep reads or settles the card);
- the card's read failed on our side or never ran (round 3, R3-1): `doc.vision_run_at` is None, or `read_errors.is_ic_service_error(doc.vision_error)` (`read_errors.py:93-99`; a decode error is the file's problem and is not this case). It is `pending` while the upload is inside the sweep's window (`SERVICE_RETRY_WINDOW`, 72 hours, `services/read_retry.py:66`; the window `_unread_ics` uses to re-read such a card, `:174-187`). After that it is `unproven`, reason `card_read_failed`: shown as today, no ask. Reason: the card still gets a genuineness score in this state, because `run_vision_for_document` calls `ic_genuineness` whenever an image exists, whatever the OCR error (`vision/ic.py:356-361`). With no number read, "not 12 digits" would be a conflict, and the family would be asked for a photo because of our outage;
- a source: `read_errors.deferred_by_us(vf) and read_errors.service_retry_open(vf)` (`read_errors.py:190-196`, `:178-187`), and only when no paper already matches. `service_retry_open` alone is NOT the test: it is true for every row with no `SERVICE_RETRY_UNTIL` key, so every never-deferred paper would be pending for ever.
- Precedence on the card (round 3, R3-1). While the card's own read is not finished (any of the first two bullets), every signal that comes from that read waits: a number or name that differs from a paper, the student's `ic_nric_mismatch`, and a number that is not 12 digits all give `pending` (or `unproven` after the window), never `conflict`. The code already does this: a deferral may delay a signal, never create one (`read_errors.py:132-140`); `student_income_ic_check` turns a mismatch on a deferred card into `no_ref` (`income_engine/identity_checks.py:207-211`); and the gate gives `ic_service_down` on a deferred card, not `ic_nric_mismatch` (`services/blockers.py:46-70`). Only signals that do not rest on the card's own read beat `pending`: a page below the card-face floor and a tamper `defect_code` (both from the separate genuineness call, `vision/ic.py:356-361`), and two of the person's OTHER papers that carry different 12-digit numbers from each other.
- Precedence for a source that is pending: a conflict already known from a complete card read wins (a different 12-digit number, a veto, `ic_nric_mismatch`, a number that is not 12 digits), as do the independent signals above.
- `pending` keeps today's anomaly and wording (`read_errors.py:137-140`: "A deferral can delay a signal; it can never hide one"). It changes only the IC display line (CK2-22 (iv)) and holds the photo ask. Once a window passes, the next read gives one of the other four answers.

We never penalise the student for our failure (`genuineness/ic.py:91-93`), and we never hide a signal because of it.

**The card-face floor (round 1, B2).** On the default path `suspect` also means "missing key physical features - likely typed/printed/screenshot" (`genuineness/ic.py:47`). So a typed page that copies the name and number off one real paper would match. The floor uses the 8 markers stored on every result (`genuineness/ic.py:111`): a copy can be accepted only when `has_face_photo` is true AND at least one of `has_kad_pengenalan` or `has_identity_card` is true. A page below the floor (markers stored, too few true) is a `conflict`. After TD-1162 the floor becomes a score floor (TD-1162 property 2).

**A legacy result with no stored markers (round 2, other).** Some old results may carry no `markers` key. Such a result is `unproven` (reason `no_markers`), so it shows exactly as today. It is never accepted and never a fresh conflict. Reason: `pending` needs a named end (F2), and nothing re-reads an old result by itself, so "pending a re-read" would never end; and a conflict would send a family a photo ask for a gap in our own stored result, not a doubt about their paper. An officer's Re-run (or a later owner-approved re-read) stores markers, and the match then runs. F16 counts "markers absent" apart from "markers false".

**The source guards (round 1, B1).** A paper counts toward a match only when it passes the three guards the parent-card check already uses (`income_engine/parent_ic_sources.py:1-37`, `:82-96`; the text guard in `vision/ic._corroborating_sources`, `vision/ic.py:48-71`):
1. **Genuine only.** Its stored Layer-1 status is exactly `genuine` (`parent_ic_sources._genuine`, `:39-43`). Suspect, the wrong type, unscored and `unchecked` never accept: absence never accepts. This is stricter than the post-lock rule for a birth certificate (`refile_lock.py:349-351`: a suspect one is never trusted after the lock, an unscored one is); CK2-25 drops the unscored one too.
2. **A separate file.** Not the card's own file (`parent_ic_sources._same_file`, `:46-58`: same pk or path, or the same size and type, or an unknown size).
3. **Not the card's own text.** Its kept OCR text is not the card's own text and shows no MyKad face words (`parent_ic_checks.card_face_markers`, `vision/parent_ic_checks.py:61-77`). A salary slip or EPF with no kept text is dropped (`needs_kept_text`, `:80-90`). This is the combined IC + payslip scan filed as a payslip (`vision/parent_ic_checks.py:30-44`, `:78-84`): it reads genuine on its wage fields, so only its text shows the card.

**How guard 3 gets the text (round 2, F4).** Guard 3 compares each source's kept text with the card's own kept text. At verdict time that text lives only in `ocr_keep`, whose reads are pinned: "THE ONE READ PATH" (owner's choice, 28 Nov 2026, `ocr_keep.py:24-31`), and per module exactly which read functions it may call (`tests/test_ocr_keep.py:281-301`; `vision/ic.py` may call only `ids_with_kept_text_like`, owner-approved 29 Nov for the parent IC read). Calling `_corroborating_sources(doc, '')` would silently drop the same-text half (`ocr_keep.py:133-152`: a blank `same_as` matches nothing). Options checked:
- (x) The sources stored at read time (`vision_fields['parent_ic_rules']['sources']`, `vision/ic.py:350-353`). Rejected: they exist only for a parent card that passed its free checks, never for the student's `ic`; they list only the sources known at that read, so a later payslip is missing; and the key is pinned as never read by a verdict, gate or chip (`vision/ic.py:191-198`; `test_ocr15_parent_ic_rules_wiring.NothingReadsTheOutcome`, `:515-534`). Reading it would itself need an owner ruling.
- (y) **Chosen, NEEDS AN OWNER/LEAD DECISION before CK2-25 starts.** `ocr_keep.ids_with_kept_text_like` gains a `same_as_doc` option (the card's id): `ocr_keep` reads the card's kept text and the sources' kept text itself, compares them in memory and returns ids only. No text ever leaves `ocr_keep`. The only caller is a new function in `vision/ic.py` (the same steps as `_corroborating_sources`, with the card's id in place of its text), so no new module joins the read list; `ic_copy_match` itself may not name `ocr_keep` (already pinned by `MODULE_PATTERN`, `tests/test_ocr_keep.py`). It still widens an owner-approved read: the one live-path reader moves from once per IC read to every verdict build. So the owner or lead says yes first, and the same commit updates the `ocr_keep.py` docstring ("THE ONE READ PATH") and the `READERS` comment for `vision/ic.py` in `tests/test_ocr_keep.py`, and adds a pin that `same_as_doc` is called only from `vision/ic.py`.
- (z) Fallback if the answer is no: no text read at all. A salary slip or EPF then never counts toward a match (it can only veto), as `needs_kept_text` already does when text is missing; a birth certificate or STR rests on guards 1 and 2 and its own type check (`vision/parent_ic_checks.py:80-85`). This fails closed, but most parent copies matched only by a payslip become `unproven`.
- A card with no kept text of its own cannot run the same-text half, so under (y) no slip or EPF counts for it (fail closed, as (z)).

**Veto (round 2, F1, F7).** A different 12-digit number on ANY of the person's papers (whatever its status, and whether or not it passed the guards) makes the copy a `conflict`. This is deliberately broader than the read-time check: `_corroborating_sources` (`vision/ic.py:48-71`) vetoes only on kept sources and on slips or EPF with no kept text, and it leaves out sources dropped by the same-text guard. CK2-25 does not reuse its `veto_numbers`; it reads every number from the snapshot. Reason: fail closed, so no paper on file can be hidden by being doubtful. A name that is a `mismatch` on a paper that passed guards 1 and 2 is a `conflict` too (names are fuzzy reads, so a doubtful paper's name does not veto). A number that agrees on a dropped paper never counts toward a match. For a results slip the number counts, for match or veto, only on a stamped read (`slip_ic_match.py:40-73`). While the card's own read is not finished (the `pending` predicates on the card, above), the card's number and name veto nothing: only two other papers that differ from each other do (round 3, R3-1).

**Support letters (round 1, B1).** An `income_support_doc` (written by the family or a penghulu) plays no part: it never accepts and never vetoes. Reason: it is not a scored type (`AUTH_TYPES`, `document_replace.py:74-75`), so guard 1 can never pass; and its writer copies the number from the very IC under test, so it is not separate evidence. The guardianship letter is not a scored type either, so it never counts.

**"Matches the other papers", per person (checked against the readers in `vision/schemas.py`).** Every paper below must pass the guards above.
- **The student.** The IC number matches the profile NRIC (`services/blockers.py:16-70`, no `ic_nric_mismatch`), AND the name and number match at least one guarded paper about the student: the birth certificate child row (`bc_child_name`, `bc_child_nric`, `vision/schemas.py:244`), the offer letter (`candidate_name`, `candidate_nric`; `pathway_engine.student_offer_check`), the school-leaving certificate (`name`, `nric`, `vision/schemas.py:269`), or the results slip (`candidate_name`, `vision/schemas.py:228`; its IC number counts only on a stamped read, `slip_ic_match.py:40-73`). All four are scored types (`document_replace.py:74-75`). The typed profile alone is not a paper, so it does not count as the match.
- **Every family member (father, mother, guardian, brother, sister).** Exactly the papers `parent_ic_sources(doc)` returns for that member (`income_engine/parent_ic_sources.py:61-96`), with the text guard on top, as `vision/ic._corroborating_sources` does, and no wider: the student's birth certificate parent row for a father or mother (`_bc_parent_identity`, `income_engine/identity_checks.py:70-86`), that member's own payslips and EPF statements, and on the STR route the STR's recipient number for the named earner only. For a parent's income proof the name and number outcome is `student_income_ic_check(doc, proof)`'s `proof_name_status` and `proof_nric_status` (`income_engine/identity_checks.py:134-226`), called only with a proof that passed the guards (round 1, N4).
- **Before the guards (round 2, F1).** For the veto, and to tell `unmatched` from `unproven`, the snapshot also lists the same kinds of paper for that person with no guard applied (any status, the same file included): the student's birth certificate (any status) for a father or mother, the member's own live payslips and EPF (with the untagged ones only for the named earner on the STR route, as `parent_ic_sources.py:89-91` does), and the STR for the named earner; for the student, the four papers above. This list only vetoes and only decides "is there a paper at all"; it never accepts.
- **Who the IC belongs to (round 2, F8).** `parent_ic_sources` falls back to the named earner when the card has no `household_member` (`parent_ic_sources.py:79`). That is right for an untagged `parent_ic`, but wrong for the student's own card. So `ic_copy_match` never calls `parent_ic_sources` (nor the family list above) for doc type `ic`: the student's IC is matched only against the student's four papers. A test pins it.

**Name and number tests.** The name test is fuzzy: the tolerant cross-paper matcher `relationship_name_match` (`vision/names.py:328`), as used by `_name_bucket` (`income_engine/buckets.py:11`, `:15-18`, where 'partial' counts as a match). It forgives spelling slips such as w/v and doubled letters. It is NOT the exact token test `name_match` (`vision/names.py:260`), which compares an IC with the typed profile. The number test is exact: `nric_match` on digits only (`vision/names.py:195-198`, via `_nric_bucket`, `buckets.py:74-78`). The one-digit allowance `nric_close` (`vision/names.py:201`) does NOT count here: a copy whose number is one digit off is a conflict.

**The gap, in two parts (round 2, F1).** Some ICs have no guarded paper that carries the person's name and number.
- **No paper, by nature (`unmatched`; Q15).** The person has no paper of a kind that could carry the IC, of any status:
  - a non-earning brother or sister, whose IC is asked on the STR route (`{m}_ic_for_str_missing`, `check2_specs.py:130-133`) — the STR carries only the recipient (`vision/schemas.py:192`);
  - a non-earning father or mother with no birth certificate on file at all (the STR has no spouse field);
  - a non-earning guardian (no guardianship letter, or one on file: it is not scored, so it is not a paper of a matching kind).
- **Papers exist but fail the guards (`unproven`; NOT Q15).** At least one such paper is on file, but none passes the guards with a match, and nothing differs: a suspect or unscored payslip, EPF, STR or birth certificate; the card's own file or text filed as a proof; a combined IC + payslip scan; a genuine birth certificate whose parent row is blank or does not tie to the student. These stay exactly as today (suspect line and anomaly), never quiet.
The ruling does not say what to do with the first part. Q15 (section 11) asks the owner; the recommended answer adds no photo ask and no suspect line, a reviewer note only, and never counts the IC as genuine. The second part is not an owner choice: it fails closed.

**Known limit.** On the live read (the default path, `GENUINENESS_MODEL` unset) `ic.py` stores no `defect_code` (`genuineness/ic.py:23-24`, `:115-116`). So "signs of editing" cannot be told apart on live results today: the reason text is free text. Until TD-1162 or a later `ic` bump stores a closed sign on the live path, the cross-paper match and the card-face floor are the only checks. This is flagged to the lead (CK2-25).

**What stays.** `parent_ic_rules` `name_mismatch` needs no change. The relationship check (`student_income_ic_check`, `income_engine/identity_checks.py:134-226`) is not touched: the rule changes only the genuineness reading of the IC, never whether the person is who the student says. A match to the STR alone ties the card to the STR, not to the student; the relationship chip still decides that.

**The IC lock stays on the stored status (round 1, S1).** `identity.card_is_genuine` (`identity.py:60-69`) drives the IC lock (`compare` and `locks_now`, `identity.py:112`, `:140-148`) and the student's name alignment (`card_speaks_for`, `identity.py:312-318`; `align_name_to_ic`, `:396`). It keeps reading the stored status. So an accepted copy never locks the IC and never aligns the student's name. Plainly: the card shows the copy as accepted (no Type chip, no IC line), while the IC lock stays off. A change needs an owner ruling. `parent_ic_sources._genuine` is not touched either: it tests the source papers, not the IC.

## 4. Code layout

| File | Status | Holds |
|---|---|---|
| `halatuju_api/apps/scholarship/ask_ledger.py` | NEW (CK2-01) | What was asked or held, per doc type and member, across all sources and states; the duplicate warnings. Pure; no writes. |
| `halatuju_api/apps/scholarship/asks_sync.py` | NEW (CK2-04) | `sync_pre_award_asks(app)`, the one door for machine asks. |
| `halatuju_api/apps/scholarship/check2_from_verdict.py` | NEW (CK2-07 and CK2-08) | The Check 1 code map (was `CODE_TO_TICKET` + `_HIGHER_TICKETS`), `CHECK2_HIDDEN_CODES`. |
| `halatuju_api/apps/scholarship/check2_version.py` | NEW (CK2-04) | `CHECK2_ASKS_VERSION`. |
| `halatuju_api/apps/scholarship/model_versions/check2_asks.json` | NEW (CK2-04) | Version log for the Check 2 asks model. |
| `halatuju_api/apps/scholarship/model_table.py` (206) | CHANGED (CK2-04) | New `check2_asks` model entry: its files and pins. |
| `halatuju_api/apps/scholarship/models/review.py` (381) | CHANGED (CK2-04) | `engine_version` field. `uniq_system_resolution_per_code` (lines 96-98) is KEPT: the post-award writers rely on it (review B1). A partial unique on `BANK_DETAILS_CODE` and `VIRCLE_CODE` only is an optional later tidy, not in this plan. |
| `halatuju_api/apps/scholarship/resolution.py` (466) | CHANGED (CK2-05, CK2-07 and CK2-08, CK2-09) | Legacy resolve-only path; CK2-09 removes creation code. |
| `halatuju_api/apps/scholarship/check2_queries.py` (414) | CHANGED (CK2-04, CK2-07 and CK2-08, CK2-11) | Stamps the version; reads the Check 1 codes; ledger-aware skip. |
| `halatuju_api/apps/scholarship/optional_asks.py` (190), `ask_tiers.py` (61) | CHANGED (CK2-10) | One optional rule. |
| `halatuju_api/apps/scholarship/serializers_admin/detail_blocks.py` (355) | CHANGED (CK2-01, CK2-04) | Serves closed asks, the hidden flag, the `optional` flag, the version; read-only. |
| `halatuju_api/apps/scholarship/views_admin/resolution.py` (177) | CHANGED (CK2-01) | doc_type check; warnings; preview endpoint. |
| `halatuju_api/apps/scholarship/interview_library.py` | NEW (CK2-18) | The owner-approved question types. |
| `halatuju_api/apps/scholarship/gap_engine.py` (278) | CHANGED (CK2-18, CK2-19) | Ledger read, dedupe, prompt, post-filter. |
| `halatuju_api/apps/scholarship/views_admin/interviews.py` (268) | CHANGED (CK2-18, CK2-20) | `interview_agenda_full`: library prompts, left-out list. |
| `halatuju_api/apps/scholarship/profile_inputs.py` (426), `pool.py` (476), `profile_finalise.py` (250), `services/querying.py` (172) | CHANGED (CK2-15, CK2-16) | Profile input filter, publish scan, final gates. |
| `halatuju-web/src/app/admin/scholarship/[id]/view/OutstandingPanel.tsx` (343) | SPLIT (CK2-02) | Becomes `RequestsBox.tsx` plus `CheckerAsks.tsx`, `ReviewerAsks.tsx`, `OptionalGroup.tsx`, `AskStateIcon.tsx`, `DuplicateWarning.tsx`. |
| `halatuju-web/src/lib/cockpitStages.ts` (471), `deriveCockpit.ts` (150), `InterviewPanels.tsx` (304) | CHANGED (CK2-17, CK2-20) | Soft gate; folded "Prepare questions". |

| `halatuju_api/apps/scholarship/interview_bound.py` | NEW (CK2-22, CK2-23) | The interview-bound list: code, closing ask, question key. Pure. |
| `halatuju_api/apps/scholarship/ic_copy_match.py` (working name) | NEW (CK2-25) | The owner IC-copy rule (16 Dec 2026): `accepted`, `conflict`, `unmatched`, `unproven` or `pending` for each IC (section 3.11). Pure: it reads documents only through the `document_snapshot` readers (TD-282), and the kept-text guard only through `vision/ic.py` (section 3.11, F4). Added to `MODELS['verdict_engine']` files. |
| `verdict_engine.py` (550), `verdict_ladder.py` (355), `anomaly_engine.py` (450), `serializers/documents.py` (597) | CHANGED (CK2-25) | Read IC genuineness through `ic_copy_match`, through the `document_snapshot` readers and one per-request memo (section 6.25a, round 3 R3-3), with no new snapshot. `verdict_ladder.py` is IN: `_genuineness_step` and `_add_genuineness_caveat` read the stored status through `verdict_engine._suspect_genuineness`, so without it an accepted copy keeps the `ic_low_confidence` caveat and the step-1 cap (R3-7). `serializers/documents.py` is not a `verdict_engine` file (`model_table.py` calls it "the serializer glue: a known gap"), yet `get_authenticity` drives the Type chip and the bands, so CK2-25 pins it (R3-6). `anomaly_engine.py`: the parent IC anomaly per member. `identity.py` is NOT changed (section 3.11, the IC lock). `serializers/documents.py` is at 597 of 600: net zero lines, or split first in its own commit. |
| `halatuju_api/apps/scholarship/upload_read.py` (597) | CHANGED (CK2-04, CK2-24) | CK2-04: lines 371-372 call the door in place of `sync_resolution_items` (like-for-like). CK2-24: one more door call just after `resolve_doc_items_for_upload` (line 389). At 597 of 600 lines: each change is net zero lines (the never-block wrapper lives in `asks_sync`), or the file is split first, in its own commit. |
| `halatuju-web/src/lib/cockpitVerdict.ts` (345), `VerificationVerdict.tsx` (268) | CHANGED (CK2-22) | The "For the interview" line reads the served interview-bound list. |
| `halatuju_api/apps/scholarship/card_notes.py` (394), `doc_chips_income.py` (405), `card_chips_income.py` (598) | CHANGED (CK2-26) | A declaration in the payslip slot shows as a support letter; no pay-period Date chip. `doc_chips_income` and `card_chips_income` are `verdict_engine` files, so CK2-26 bumps `verdict_engine`. `card_notes` is in no model list (F9, closed). `card_chips_income.py` is at 598 of 600: if it must grow, it is split first, moves only, in its own commit. |
| `halatuju-web/src/lib/incomeNoteRows.ts` (115), `IncomeWizard.tsx` | CHANGED (CK2-26, CK2-27) | Support-letter advice; no payslip advice for informal earners; slot copy. |

`check2_queries.py` is 414 lines. The CK2-07 and CK2-08 builder must check its room before adding the verdict-code read. If the change would pass about 560 lines, the code map goes to `check2_from_verdict.py` (already planned) and the read stays a single call.

## 5. Language

- All new UI text lands in `halatuju-web/src/messages/en.json`, `ms.json` and `ta.json` in the same change. Tamil is written by hand to `tamil-style-guide.md`, never machine translated. The i18n gate fails a missing key.
- Keys keep their tree: `admin.scholarship.outstanding.*` is renamed to `admin.scholarship.requests.*` in CK2-02 (one rename, all three files, plus every `t()` call).
- Student-facing titles (TD-1185) need all three languages and the owner's word on the wording.

## 6. Phases

**Two rules for every phase below (round 2, part C).** (1) Every build phase starts only after release v3.2.0 (the freeze holds until then); CK2-00 is owner and helper work with no code. (2) If a phase finds that a lead-owned file or a golden must change (`rulings.py`, `adapters.py`, `eval/replay/settings.py`, `prediction_metrics.py`, `ai_score.py`, `verdict_context.py`, `vocab_engine.py`, any golden, `docs/card-points-system.html`), the builder does not edit it: it stops, lists the change in its hand-back and the lead makes it (section 11, Q9 and Q11).

### 6.1 Summary

| Phase | What | Build model | Review | Paid test | Phone check | Size (files) |
|---|---|---|---|---|---|---|
| CK2-00 | Owner words, picture ok, library sign-off, read-only facts | none (owner + helper probes) | none | no | no | 0 code |
| CK2-01 | Server: ask ledger, closed asks served, warnings, doc_type check | Sonnet | fresh Sonnet | no | yes (light) | about 9 |
| CK2-02 | Web: "Requests and Clarifications" box, icons, Optional group, duplicate warning, manual pages | Sonnet | fresh Sonnet | no | yes | about 22 |
| CK2-03 | Web: ask form types, officer topic, titles | Sonnet | fresh Sonnet | no | yes | about 12 |
| CK2-04 | One sync door, version stamp, migration, read-only GET | Opus | adversarial | no | yes | about 18 |
| CK2-05 | Backend consumers on `MACHINE_SOURCES` (no behaviour change) | Opus | adversarial (light) | no | no | about 34 |
| CK2-06 | Web consumers on machine sources (no behaviour change) | Sonnet | fresh Sonnet | no | no | about 26 |
| CK2-07 | Move academic and pathway codes into Check 2 | Opus | adversarial | no | yes | about 28 |
| CK2-08 | Move identity and income codes into Check 2 (incl. TD-1182, TD-1191) | Opus | adversarial | no | yes | about 32 |
| CK2-09 | Close the legacy path (after the last open system item closes) | Opus | adversarial | no | yes | about 12 |
| CK2-10 | One optional list | Opus | adversarial | no | yes | about 14 |
| CK2-11 | Re-asks: officer upload syncs, held-paper skip (TD-1183, TD-1184) | Opus | adversarial | no | yes | about 10 |
| CK2-12 | Pension: own doc type and slot; newer cases (TD-1188, TD-1198) | Opus | adversarial | no | yes | about 16 |
| CK2-13 | New Check 2 clarifies by owner rule (TD-1189 to TD-1197) | Opus | adversarial | no | yes | about 20 |
| CK2-14 | Late gaps (TD-1199) | Opus | adversarial | no | yes | about 10 |
| CK2-15 | Sponsor-text leak scan; final gates (TD-1204, TD-1202) | Opus | adversarial | no | yes | about 12 |
| CK2-16 | Profile staleness, `_render_qa` filter, confirmed facts (TD-1201, TD-1203, TD-1205) | Opus | adversarial | no (mocked) | yes | about 14 |
| CK2-17 | Interview box soft gate | Sonnet | fresh Sonnet | no | yes | about 9 |
| CK2-18 | Question library, ledger read, dedupe | Sonnet | fresh Sonnet | no (mocked) | no | about 10 |
| CK2-19 | Prompt tightening, post-filters, device rewrite | Sonnet | fresh Sonnet | YES (owner yes, about 5 presses) | yes | about 10 |
| CK2-20 | "Suggest 3 more", "Left out" list (web + API) | Sonnet | fresh Sonnet | no | yes | about 10 |
| CK2-21 | "Couldn't save": failed-upload log (only if CK2-00 shows it matters) | Sonnet | fresh Sonnet | no | yes | about 12 |
| CK2-22 | One interview-bound list for the card and the agenda; one code-to-text source (TD-1212, TD-1213) | Opus | adversarial (income and identity wording) | no | yes | about 18 |
| CK2-23 | Check 2 asks first: closing asks for interview-bound codes (TD-1214; the IC photo ask on a conflict copy only) | Opus | adversarial | no | yes | about 16 |
| CK2-24 | Feedback: upload calls the door; loop guards (TD-1215) | Opus | adversarial | no | yes | about 10 |
| CK2-25 | Accept a certified or clear IC copy when name and number match a guarded paper; card-face floor; source guards (TD-1217; owner ruling 16 Dec 2026; built with or straight after TD-1162) | Opus (IDENTITY) | adversarial | no | yes | about 27 (24 without option (y)) |
| CK2-26 | A declaration in the payslip slot shows as a support letter; wizard copy (TD-1210) | Opus (MONEY) | adversarial | no | yes | about 14 |
| CK2-27 | Informal earners never told to bring a payslip (TD-1211) | Sonnet | Opus | no | yes | about 6 |

File counts include tests. They are estimates from the code read on 16 Dec 2026. A builder re-counts at sprint start and splits if a phase passes 40.

### 6.2 Phase CK2-00: owner words, picture and facts (no code)

**Goal.** Settle every owner rule and fact the build phases need, before anyone codes.
**Scope.**
- The owner answers section 11 (Q1 to Q10, and Q15 on an IC no other paper carries).
- The owner gives "picture ok" on the prototype, or asks for changes. Scope: the box, the Optional group, the duplicate warning, the Interview box folded and full.
- The owner signs off the question-type library (section 3.6) and the device question wording (en; ms and ta by hand after).
- The lead's helper runs read-only, counts-only probes (`BEGIN READ ONLY`, script in the scratchpad, no names, no ICs):
  - F1: of the roughly 101 re-asks (TD-1184), how many held an unreadable or stale paper;
  - F2: which path wrote the six early finals (TD-1202);
  - F3: how many declines' `declined_note` point at an upload failure (section 3.8);
  - F4: open `source='system'` items today, by code family;
  - F6: anon sponsor profiles holding a score, band, genuineness word or "[deleted]" line (TD-1204).
  - F16 (CK2-25; IC narrow review round 1, S7): on live, submitted cases, counts only (no names, no ICs, no numbers printed): how many suspect student ICs and how many suspect family-member ICs would be `accepted` under section 3.11 (genuine-only sources with the three guards, the veto, the card-face floor); how many would be `unmatched` (no paper by nature, the Q15 gap, split by sibling, parent and guardian); how many would be `unproven` (papers exist but fail the guards; shown as today, not part of Q15); how many would be `conflict` and so get a photo ask after CK2-23; how many are below the card-face floor ("markers false"), counted apart from legacy results with no stored markers ("markers absent", read as `unproven`); and how many are `pending` now. The probe reads no kept text (F4): it counts under fallback (z), and counts apart the copies that would be accepted only through a payslip or EPF, that is, only if the F4 decision is yes. The owner sees these counts before answering Q15 and before the CK2-25 band-move list.
- The lead (not a builder) reads the job-split decision behind `FAMILY_TICKS_KEPT_BEFORE` (TD-1198, Q6).
**Acceptance.** Section 11 answered in `docs/decisions.md`; picture ok recorded; library and device wording recorded; F1 to F4, F6 and F16 written into section 9 of this plan as counts; F16 shown to the owner before Q15 is answered.
**Complexity.** Small (owner time; 6 probes).
**Risk.** A probe that prints a name or an IC. Mitigation: counts and codes only; the helper's script is reviewed by the lead before it runs.

### 6.3 Phase CK2-01: the ask ledger and the warnings (server)

**Goal.** The server knows, and serves, everything already asked or held. It warns on a duplicate officer ask and refuses an unknown doc type.
**Scope (about 9 files).**
- NEW `apps/scholarship/ask_ledger.py`.
- `serializers_admin/detail_blocks.py` `get_resolution_items`:
  - serve closed and waived items too (folded list; TD-1181);
  - serve a `student_visible` flag and an `optional` flag (today's rules, unchanged).
  - It still calls the syncs until CK2-04.
- `views_admin/resolution.py`:
  - reject a doc_type not in `DOC_TYPES` (400; TD-1187);
  - return `warnings` from `ask_ledger` on create;
  - add `POST .../resolution-items/preview/`, which returns warnings only and writes nothing.
- `halatuju-web/src/lib/admin-api/resolution.ts`: types only.
- Tests: `tests/test_ask_ledger.py` (NEW), `tests/test_admin_resolution_doc_type.py` (NEW), `tests/test_admin_resolution_warnings.py` (NEW), and the applicant-detail query-count test (unchanged at 38).

**Acceptance (tests).**
1. A ledger row exists for each of: an open, a resolved, a waived and a declined ask from each source; and a paper held in the slot (readable, unreadable, stale).
2. An officer ask for the same doc type and member as an open Check 2 ask is CREATED, and the response carries a warning naming the source and the date (never blocked).
3. An officer ask with an unknown doc type gets a 400. A known one passes.
4. The preview endpoint writes no row.
5. A system confirm the student cannot see is served with `student_visible: false`.
6. The applicant-detail GET stays at 38 queries: the ledger reuses the prefetched items.

**Build model.** Sonnet. It touches no ask creation, and the warnings never block. **Review.** Fresh Sonnet.
**Owner phone check.** Light: open one case with a closed ask and see it served (the box UI comes in CK2-02; until then the old panel ignores the new rows. The builder confirms the old panel filters to its old set so nothing changes on screen).
**Complexity.** Medium. **Risk.** The 38-query pin; the old panel showing closed rows by accident (test 7: the old panel's filter keeps today's set).

### 6.4 Phase CK2-02: the "Requests and Clarifications" box (web)

**Goal.** The owner's box, as approved in the prototype.
**Pre-condition.** Picture ok (CK2-00); CK2-01 merged.
**Scope (about 22 files).**
- Split `OutstandingPanel.tsx` (343 lines) first, in its own commit, moves only, into the components named in section 4.
- Then build:
  - the two parts;
  - the version chip, hidden while `engine_version` is null and shown from CK2-04 on;
  - the state icons;
  - the folded closed list;
  - the folded Optional group, read from the served `optional` flag (the word "Optional" shows once, on the group heading, not on each item; the heading line says "They help the profile." and nothing about holding the case: owner, 16 Dec 2026, `docs/decisions.md`);
  - the duplicate warning with "Send anyway" (preview endpoint).
- Rename `admin.scholarship.outstanding.*` to `admin.scholarship.requests.*` in en/ms/ta (Tamil by hand).
- Update the manual pages `faq-reviewer-later.tsx` (6 mentions) and `role-reviewer.tsx` (4 mentions).
- Tests: the four OutstandingPanel tests (declined, icPdf, numbersChanged, useful) move to the new components; NEW `RequestsBox.test.tsx` and `DuplicateWarning.test.tsx`; `view.strIc.test.tsx` and `higherUndeclared.test.tsx` updated.

**Acceptance (tests).**
1. Machine asks sit under "Asked by HalaTuju checker"; officer asks under "Asked by the reviewer".
2. Each state draws its icon (clock, tick, dash, eye).
3. Closed asks are folded and openable.
4. Optional asks are folded under "Optional".
5. Picking a duplicate type shows the warning text, and "Send anyway" sends.
6. No file passes 600 lines.
7. i18n gate, `npm run gates`, `bundle-budget --gate` and `mobile-check` all pass.

**Build model.** Sonnet. **Review.** Fresh Sonnet. **Owner phone check.** Yes: one case with machine, officer, closed, optional and declined asks; send a duplicate and see the warning.
**Complexity.** Medium. **Risk.** Guna GUN-07 also edits this panel ("Added later"). CK2-02 lands first, and GUN-07 builds on the new components (section 8).

### 6.5 Phase CK2-03: the ask form (TD-1186, TD-1192, TD-1185)

**Goal.** The reviewer can ask for every common paper by type, the topic is honest, and the student sees a translated title.
**Scope (about 12 files).**
- `halatuju-web/src/app/admin/scholarship/[id]/view/shared.tsx` `REQUEST_CATEGORIES`: add `income_support_doc`, plus `reference_letter` and `bank_statement` IF they are already in `DOC_TYPES` (check first). A NEW doc type needs a reader entry and is not a Sonnet change: it goes to owner question Q3. The pension statement waits for CK2-12.
- `useRequests.ts` line 32:
  - The builder first lists every reader of `fact` (`grep` plus a test).
  - If no identity-path code reads `fact == 'identity'` from officer items, the free-text ask sends a neutral fact (`general`), or the topic the officer picks.
  - If one does, stop and hand to Opus.
- TD-1185:
  - The officer's typed text shows as a note UNDER a translated title per doc type, not as the title.
  - If Guna GUN-01 to GUN-03 has already given one title per doc type, CK2-03 only adds the note.
  - The owner approves the title words.
- en/ms/ta messages; tests (`actionCentre.test.ts`, `useRequests` test, `shared` test).

**Acceptance (tests).**
1. Each new category posts its doc type.
2. A free-text ask no longer carries `fact: 'identity'`.
3. The student sees the translated title with the officer's note under it, in all three languages.

**Build model.** Sonnet. **Review.** Fresh Sonnet. **Owner phone check.** Yes: a reviewer asks for an income support paper, and the student view in Tamil shows the title and the note.
**Complexity.** Small-medium. **Risk.** `actionCentre.ts` is shared with Guna GUN-01 to GUN-03. Build after Guna GUN-02 or rebase on it.

### 6.6 Phase CK2-04: one sync door, the version stamp, a read-only GET (TD-1200; TD-1206 Check 2 part)

**Goal.** One door raises machine asks; every new ask carries the engine version; the cockpit GET writes nothing.
**Scope (about 18 files).**
- NEW `asks_sync.py`, the door. In CK2-04 it reproduces each caller exactly: it takes which halves to run (system, Check 2) and in which order, as each caller does today (table below), so CK2-04 changes no ask. One fixed order is chosen in CK2-07, after a test over the submit fixtures shows the confirmation order (Check 2 first) and the usual order (system first) give the same asks.

**Callers today (grep of 16 Dec 2026; review B3).**

| Call site | Calls today, in this order | Gate today | In CK2-04 |
|---|---|---|---|
| `views/resolution.py:16-42` (student list GET) | system; then the post-award tasks; then Check 2 | Check 2 only when `queries_live` | door (system; Check 2 when live). The post-award task calls stay in the view, outside the door |
| `serializers_admin/detail_blocks.py:263-264` (cockpit GET) | system, Check 2 | none | removed (TD-1200) |
| `services/confirmation.py:89-94` (submit) | **Check 2, then system** | none (in a try/except) | door, Check 2 first |
| `services/assignment.py:564-565` (route switch) | system | none | door (system) |
| `services/query_emails.py:102` (raised sweep), `:157` (reminder sweep) | Check 2 | the functions return early when the flag is off (`:68`, `:86`, `:130`) | door (Check 2) |
| `upload_read.py:371-372` (after a read is judged) | system; `resolve_doc_items_for_upload` follows at `:389` | none | door (system), same place, net zero lines |
| `results_route.py:385-386`, `:426-427` (results re-filed to SPM / higher) | system | none | door (system) |
| `resolution.py:282` in `after_document_deleted` (from `views/documents.py:386`) | re-opens resolved system items, then system | `auto_queries_allowed` for the re-open | door (system); the re-open stays (see CK2-07 and CK2-08) |
| `ic_busy_questions.py:103-110` | system, then `resolve_doc_items_for_upload(this_person_only=True)`, in one atomic block | none | door (system), inside the same block |
| `management/commands/split_combined_results.py:396-397` | system | none | door (system) |
| `management/commands/family_quiet_sync.py:109` | Check 2, under `quiet_sync()` | prints the flag first | door (Check 2), still under `quiet_sync()` |
| `management/commands/send_due_query_emails.py:50` | Check 2 | none in the loop; this call is in the `--dry-run` branch only (the real run is `query_emails.py:102`, above), so a dry run writes asks today | door (Check 2); the builder keeps parity and lists the writing dry run in its hand-back |
| **Indirect callers** (round 2, S2): these reach a door call through another function, so a grep for the sync names misses them | | | |
| `services/assignment.py`: `switch_income_route` (534; sync at 564-565) and `reconcile_income_route` (569-576; called from `views/consent.py:188`) | system | none | door (system), through `switch_income_route` |
| `income_route_follow.py`: `align_route_to_documents` (58; calls the switch at 68 and 82) and `follow_documents` (161-180) | system, through the switch | none | door, through the switch; no edit of its own |
| `upload_read.py`: the sync (372), `follow_documents` (373-374), `resolve_doc_items_for_upload` (389), `_judge_late_ic` (496-522; 519, 520), `run_read` (524), `run_pending` (573) | system, through the lines above | none | door at 372 only; the rest reach it through `judge` |
| `after_lock_read.py`: `judge` (59, 67, 79) and 75 | system, through `upload_read.judge` | none | door, through `judge` |
| `views/documents.py`: 283, 335, 386, 387-388 | system, through `after_document_deleted` and the upload reads | none | door, through those |
| `results_route.py`: `refile_to_spm` (354; sync at 385-386) and `_refile_to_higher_locked` (sync at 426-427) | system | none | door (system) |

**Flag rule per job (round 2, S2).** The jobs below reach the door, so each runs with the live `CHECK2_STUDENT_QUERIES_ENABLED` value and prints it: `realign_income_routes` (144), `run_pending_reads` (21), `split_combined_results` (382, 385, 396-397), `family_quiet_sync` (109, prints the flag at the start through `_say_switch`) and `send_due_query_emails` (50, prints it). `backfill_higher_results_kind` and `note_team_refiled_higher` never reach the door: they carry no flag, and a test or grep guard fails if either starts to import `asks_sync` or a sync function.

**Repeated syncs.** Today one upload already syncs the door twice (at 372, then again through `follow_documents` at 373-374); CK2-24 would make it three. CK2-04's acceptance 10 asks for one sync per upload, or a test that proves repeated syncs are harmless.

`services/querying.py` calls neither sync: only its `auto_queries_allowed` docstring (lines 55-56) names them (round 1 wrongly listed it as a caller).

**From CK2-07, every door call runs both halves** (recommended answer to owner question Q12). Once CK2-07 moves a code into Check 2, a caller that runs only the system half would neither raise nor auto-resolve that code. So `upload_read`, `results_route` and `after_document_deleted` (and the other system-only callers) must be on the door by CK2-04, and run both halves from CK2-07 at the latest. They are not left to CK2-24.

**The `queries_live` gate stays where it is.** Student visibility (`item_student_visible`, `resolution.py:125-140`) and the notify bump (`bump_query_notify_on_new_item`, `services/query_emails.py:57-68`) read `CHECK2_STUDENT_QUERIES_ENABLED`, so with the flag off no student sees or is emailed a machine ask. The student list GET keeps skipping Check 2 when the flag is off. Moved codes are created whatever the flag, as system codes are today, so the officer still sees them. **Jobs do not carry the flag** (`docs/deployment.md:398-410`): every job that reaches the door is run with `--update-env-vars=CHECK2_STUDENT_QUERIES_ENABLED=<service value>` copied from the live service, and prints the value it read, as `family_quiet_sync` does.

**Emails.** Both halves already call `bump_query_notify_on_new_item` when they raise a student-visible ask (`resolution.py` after its create loop; `check2_queries.py:407-412` via `new_asks`), under the family quiet rule. So when a system-only caller starts running Check 2 (Q12), a student can be told of a Check 2 ask sooner than today, at an upload or a route switch, and a few asks that today are never raised (the case left the Completed stage before any Check 2 trigger) will be raised. That changes what students receive, so it is owner question Q12.

- NEW `check2_version.py` and `model_versions/check2_asks.json`. Add the `check2_asks` entry to `model_table.py`, with files `check2_queries.py`, `check2_specs.py`, `check2_confirms.py`, `check2_from_verdict.py` (from CK2-07 and CK2-08), `ask_ledger.py`, `asks_sync.py` and `optional_asks.py`.
- `models/review.py`: `engine_version = CharField(max_length=20, null=True, blank=True)`.
- One migration, additive and nullable. It is hand-run first in production (the DDL plus the `django_migrations` row in one transaction); then run the Security Advisor.
- `check2_queries.py`: stamp `engine_version` on create.
- Every caller in the table goes through `asks_sync`. `upload_read.py` is at 597 of 600 lines: its change is a like-for-like swap of the import and the call (net zero lines).
- **Model guard (round 2, S1).** CK2-04 edits `results_route.py`, which is in `model_table.py` `MODELS['verdict_engine']` (lines 24-38), so CK2-04 bumps `verdict_engine` and updates the digest. The other plan-touched files in that list are `higher_results`, `family_earners`, `verdict_context`, `card_chips_income`, `doc_chips_income`, `verdict_ladder`, `income_open_reason` and `income_engine/*`. Per phase:
  - CK2-07 imports `TICKETS` from `higher_results` without editing it (if it edits, bump);
  - CK2-22 bumps if it edits `verdict_ladder` or `verdict_income_salary` wording;
  - CK2-12 and CK2-26 already bump;
  - CK2-13 bumps if it edits `income_engine/household.py`;
  - CK2-23 and CK2-24 bump only if they touch a listed file;
  - CK2-25 bumps: it adds `ic_copy_match.py` to the `verdict_engine` files and edits `verdict_engine.py` and `verdict_ladder.py` (new digest). It does not bump `ic`: the one `ic` bump rides TD-1162;
  - `verdict_context.py` is lead-owned: any edit goes to the lead.
  - Files with no model guard: `resolution`, `check2_*`, `ask_tiers`, `ic_busy_questions`, `query_items`, `queries_sla`, `upload_read`, `income_route_follow`, `assignment`.
- `detail_blocks.py`: remove the sync calls (TD-1200). (Untangle, approved 16 Dec 2026: this removal is sequenced after untangle UNT-03, not beside it. By then UNT-02 has moved the two syncs from `get_resolution_items` into `_detail_payload`, in `views_admin/application_detail.py` after UNT-04, so CK2-04 removes them there.)
- Add a reviewer "Check again" action, `POST .../resolution-items/sync/`, which calls the door. The CK2-02 box gains a button for it, already in the prototype or added to it at CK2-00.
- Tests:
  - NEW `test_asks_sync.py`;
  - NEW `test_detail_get_is_read_only.py` (the GET creates and changes no row);
  - NEW `test_check2_version_stamp.py`;
  - NEW `test_no_ask_before_submit.py` (the Check 2 part of TD-1206: no machine ask is raised for a case with `profile_completed_at` null);
  - the model version guards.

**Acceptance (tests).**
1. A GET of the applicant detail creates, resolves or changes no `ResolutionItem` row.
2. A case reaching `profile_complete` gets the same asks as today: a parity test over the existing sync fixtures.
3. Every new Check 2 ask has `engine_version == CHECK2_ASKS_VERSION`.
4. Changing a `check2_asks` file without a bump fails `test_model_digest.py`.
5. A pre-submit case gets no machine ask.
6. The query count stays at or below 38: it falls, since the syncs leave the GET.
7. For every caller in the table, the asks and the notify stamp after a door call equal those after today's calls (a parity test per call site, flag on and off).
8. No post-award task (`bank_details_missing`, the Vircle task) is created, resolved or re-opened by the door.
9. `verdict_engine` is bumped and its digest updated for the `results_route.py` edit (`test_model_versions.py`, `test_model_digest.py` pass).
10. One upload syncs the door once, or a test proves that repeated syncs in one upload (372, then through 373-374) change nothing the second time.
11. Every indirect caller in the table reaches the door, and the job flag rule holds: each listed job prints the flag value it read; `backfill_higher_results_kind` and `note_team_refiled_higher` pass a guard that they never reach the door.

**Build model.** Opus: the door decides when identity asks are raised. **Review.** Adversarial. A missed trigger means a needed identity ask is never raised, so the reviewer walks every path that used to rely on the cockpit GET to raise asks.
**Owner phone check.** Yes, on a test case, one step per kind of caller in the table:
1. Submit a case: its asks show at once (submit, Check 2 first).
2. Open it in the cockpit twice: nothing new appears from the opening alone (the GET only reads).
3. Upload a missing paper: its ask closes (upload).
4. Remove that paper: the ask comes back (document removal).
5. Switch the income route, or re-file results: the asks follow (route switch, results re-file).
6. Press "Check again": the box refreshes.

**Complexity.** Medium-large. **Risk.** The cockpit GET is the one caller removed, and it was the only caller that ran BOTH halves at every opening with no gate. Cases that relied on it:
- Check 2's own asks between triggers. After CK2-04 they are raised at submit, on the student's list GET (flag on), by the email sweeps, by the two jobs and by "Check again". The daily sweep (`query_emails.py:102`) syncs only cases in their email window that were not yet told, and only with `CHECK2_STUDENT_QUERIES_ENABLED` on (ON in production, `docs/deployment.md:507`), so it is not a full sweep.
- System asks on a case nobody else touches. Upload, removal, route switch, results re-file and the jobs keep running the system half (table), so only a case with none of those and no student visit waits for "Check again".

Mitigation: the adversarial review walks each row of the table; acceptance 7 pins parity per call site; "Check again" covers the reviewer; from CK2-07 every door call runs both halves (Q12).

### 6.7 Phase CK2-05: backend consumers on one machine-source helper (no behaviour change)

**Goal.** Every backend file that branches on source treats "system" and "check2" alike where they mean "the machine", so the move in CK2-07 and CK2-08 changes no consumer.
**Scope (about 34 files).**
- NEW `MACHINE_SOURCES` and `is_machine_ask` in `models/review.py`, or in a tiny `ask_sources.py` if review.py has no room.
- Change these where the intent is "machine": `ask_tiers`, `check2_confirms`, `check2_queries`, `gift_sources`, `higher_owed`, `open_asks`, `optional_asks`, `resolution`, `results_requests`, `services/queries_sla`, `services/query_items`, `stpm_asks`, `student_email_catalogue`, `views/resolution`, `staff_activity_backfill`, `staff_notifications`, `views_admin/resolution`. `vircle` stays as it is (post-award).
- Each site gets a one-line reason in the review notes. Some branches mean "only Check 2" (for example the queries-live switch in `item_student_visible`), and those stay explicit.
- Tests: about 15 of the 69 test files that name a source; plus NEW `test_machine_sources.py`, a guard that fails a new `'system'` source literal (a comparison or a `source='system'` create) outside an allow list: `resolution.py`, `models/review.py`, and the two post-award writers `resolution_postaward.py` (line 38) and `vircle.py` (lines 76-78), which stay `source='system'` for good (review B1).
- **The guard keys on `source`, not on `resolved_by == 'system'` (round 2, S6).** `resolved_by` checks that stay as they are, because they ask who closed an item: `check2_confirms.py:199` and `:252`, `stpm_asks.py:82`, `views_admin/resolution.py:148`. A second part of the guard (a test, or a grep guard) fails when a `ResolutionItem` create omits `source=` outside an allow-list. The creates today: `check2_confirms` 157 and 279; `check2_queries` 336 and 378; `resolution` 215 and 321; `resolution_postaward` 37 (source on 38); `stpm_asks` 77; `vircle` 76 (`get_or_create` with defaults `source` system). `models/review.py:72` sets the field default to `'system'`, which is why an omitted `source=` would silently write a system row. A later option: remove the model default (needs a migration; not in this plan).

**Acceptance (tests).**
1. The full API suite passes with no fixture change beyond the helper.
2. The guard fails a planted `== 'system'` literal, and fails a planted `ResolutionItem` create with no `source=` outside the allow-list.
3. A parity snapshot over the sync fixtures is identical before and after.

**Build model.** Opus: some sites sit on the identity path, and the intent of each branch must be judged. **Review.** Adversarial (light): site by site, "does machine mean both here?".
**Owner phone check.** No (no behaviour change). **Complexity.** Medium. **Risk.** A branch that really meant "system only" (for example the email catalogue's wording). Mitigation: the per-site reason list.

### 6.8 Phase CK2-06: web consumers on machine sources (no behaviour change)

**Goal.** The same as CK2-05, for the web.
**Scope (about 26 files).**
- `lib/actionCentre.ts`, `lib/admin-api/resolution.ts`, `lib/api/resolution.ts`, `OrganisationConfigurationTab.tsx`, `sandbox/fixtures/scholarship.ts`.
- The tests that branch on source:
  - the ActionCentre set: afterLockAsk, fold, noPlaceholder, paramsChanged, replace, stpmAsks, strIc;
  - `actionCentre.test.ts`, `DocSample.test.tsx`, `IncomeRouteSwitch.familyList.test.tsx`, `DeclineOptional.test.tsx`, `OrganisationConfigurationTab.test.tsx`, `webMirrorDrift.test.ts`.
- A `MACHINE_SOURCES` constant served by the API (serve, never derive), or a single TS constant covered by `webMirrorDrift`.

**Acceptance (tests).** `npm run gates` passes; a fixture item with `source: 'check2'` and a Check 1 code draws exactly as the same item with `source: 'system'`.
**Build model.** Sonnet. **Review.** Fresh Sonnet. **Owner phone check.** No. **Complexity.** Medium. **Risk.** The mirror drift test; Guna GUN-01 to GUN-03 editing `actionCentre.ts` at the same time (section 8).

### 6.9 Phases CK2-07 and CK2-08: Check 2 takes over the Check 1 codes

**Goal.** Check 2 is the one engine raising pre-award asks from the Check 1 verdict codes. The system path stops creating.

**CK2-07, the academic and pathway codes (about 28 files).**
- NEW `check2_from_verdict.py`, holding:
  - the results slip codes (`results_slip_*`);
  - the academic confirms (`academic_missing_subjects`, `academic_extra_subjects`, `academic_grade_mismatch`, `academic_grade_band_mismatch`);
  - `_HIGHER_TICKETS`;
  - the offer letter codes, named one by one: `offer_letter_missing`, `offer_unreadable`, `offer_no_identity`, `offer_not_official`, `offer_name_mismatch` (a wildcard would miss `offer_not_official`, `offer_unreadable` and `offer_name_mismatch`).
- `check2_queries.sync_check2_queries` reads `build_verdict`'s codes through it and raises them as `source='check2'` items, through Check 2's own dedupe and the ledger (an open legacy system item counts as "already asked").
- `resolution.sync_resolution_items` stops CREATING these codes, but still resolves open legacy ones.
- `STUDENT_DOC_REQUEST_CODES` and `item_student_visible` move into the Check 2 rule, with `CHECK2_HIDDEN_CODES`.
- `higher_owed.ask_owns_higher_tickets` and `stpm_asks` point at the new home.
- Bump `check2_asks`.
- Update the Guna GUN-01 ask-card coverage test (its five code sets) to the new home of each code.
- Tests: about 20 existing sync and resolution tests updated, plus NEW `test_check2_from_verdict_parity.py`.

**CK2-08, the identity and income codes (about 32 files).**
- Move:
  - identity: `ic_missing`, `ic_unreadable`, `nric_mismatch`, `name_mismatch`;
  - income: `income_proof_missing`, `income_earner_undeclared`, `earner_ic_missing`, `earner_ic_unreadable`, the `birth_cert_*` and `guardianship_letter_*` codes, `father_patronymic_mismatch`, `str_not_current`, `str_recipient_mismatch`.
- The same treatment as CK2-07.
- **TD-1182.** `earner_ic_missing` and `{m}_ic_for_str_missing` / `{m}_ic_for_str_unreadable` now live in one engine. One ask per member for the parent IC slot; the more specific code wins, by a pinned rule.
- **TD-1191.** NEW `test_family_link_asks_always_fire.py` walks the earner and guardian combinations (mother earner, guardian earner, father earner with a patronymic mismatch). It asserts the birth certificate or guardianship ask exists whenever the verdict wants it.
- `family_asks.family_raise_is_silent` and `income_str_ownership`'s sync-door hook move with the codes.

**Per-code rules that move with the codes (both; review B2 and round 2).** The system path has five rules that Check 2 does not have today. Each moved code keeps them in Check 2:
- **(a) `CARD_ONLY`.** An unresolved item marked `CARD_ONLY` (`income_open_reason.py:17`, set on every item at `:114`) never creates an ask, but keeps an open one open. Today: `resolution._ticketable_unresolved` (`resolution.py:149-168`) keeps the flag, and `sync_resolution_items` (`:175-249`) skips the create for it while the item still counts as "wanted", so the open ticket is not auto-resolved.
- **(b) No re-nag once resolved.** A resolved system ticket stays resolved when its gap fires again (`sync_resolution_items` docstring). Check 2's `DOC_SPECS` loop in `sync_check2_queries` (`check2_queries.py:277-414`; the re-open branch at `:343-353`) RE-OPENS a resolved doc ask whose gap re-fires. For the moved codes that re-open is turned off; Check 2's own `DOC_SPECS` codes keep it.
- **(c) Visibility and holding.** A system code is shown to the student only if it is in `STUDENT_DOC_REQUEST_CODES` (`resolution.py:118-122`), while every Check 2 item is shown when queries are live. So a moved code outside `STUDENT_DOC_REQUEST_CODES` goes in `CHECK2_HIDDEN_CODES`, and the student view stays exactly as today. `CHECK2_HIDDEN_CODES` and `needs_officer_eye` are applied inside `services/queries_sla.py` `_holding_q` (lines 99-123) and `services/query_items.py` `open_student_items` (lines 26-34), so a hidden code neither holds the case nor reaches an email. Today a Check 2 item holds even when `needs_officer_eye` is set, so the `needs_officer_eye` exemption applies to moved codes only; moved visible codes stay in emails even when flagged, as today. The table below is pinned by a test, and its values must be identical after the move.
  **Notify parity (round 3, F-A).** `check2_queries.py` builds `new_asks` at :311 (adds at :340, :353, :385, :399, :405) and at :407-412 calls `bump_query_notify_on_new_item` for ANY new Check 2 code unless `family_raise_is_silent`. The system path bumps only for `STUDENT_DOC_REQUEST_CODES` (`resolution.py:246-247`, `:280-281`). `bump_query_notify_on_new_item` (`services/query_emails.py:57-68`) clears `query_raised_notified_at`, so the next sweep would email the student again. So for moved codes `CHECK2_HIDDEN_CODES` are also kept out of `new_asks`, both on create and on the re-open branch: a hidden moved code never bumps the notify stamp.

  | Group | Codes | Student sees (queries live) | Holds the case | In emails |
  |---|---|---|---|---|
  | Visible | `ic_missing`, `ic_unreadable`, `results_slip_missing`, `results_slip_unreadable`, `higher_results_missing`, `higher_results_unreadable`, `income_proof_missing`, `str_not_current`, `earner_ic_missing`, `earner_ic_unreadable`, `birth_cert_missing`, `birth_cert_unreadable`, `guardianship_letter_missing`, `guardianship_letter_unreadable`, `offer_letter_missing`, `offer_unreadable`, `offer_no_identity` | yes | yes, unless `needs_officer_eye` | yes |
  | Hidden: confirms | `nric_mismatch`, `name_mismatch`, `academic_missing_subjects`, `academic_extra_subjects`, `academic_grade_mismatch`, `academic_grade_band_mismatch`, `income_earner_undeclared`, `birth_cert_mismatch`, `father_patronymic_mismatch`, `str_recipient_mismatch` | no | no | no |
  | Hidden: documents | `results_slip_name_mismatch`, `higher_results_name_mismatch`, `birth_cert_not_genuine`, `guardianship_letter_not_genuine`, `offer_not_official`, `offer_name_mismatch` | no | no | no |

  Tiers. Every moved code keeps today's tier. All 17 visible codes are in `tests/test_ask_tiers.py` `APPROVED_SYSTEM`, all Important. The six hidden document codes are in `REVIEWER_ONLY_SYSTEM`: Important, but kept from holding by `CHECK2_HIDDEN_CODES`. The confirms are Important by kind. `test_ask_tiers` moves these rows into the check2 table (or a "moved" table). It checks `set(APPROVED_CHECK2) == set(DOC_SPECS)` and the totals 53/41/12, so the builder updates those counts in the same change. The tiers go to the owner at CK2-00 and in Q14.
  **Tiers test (round 3).** `test_ask_tiers.py:74-75` asserts `set(DOC_TIERS) == set(DOC_SPECS)`. CK2-07 and CK2-08 keeps the moved codes out of `DOC_SPECS`, or updates that test openly in the same change. Moved codes written as `source='check2'` that are not in `DOC_TIERS` still read Important through `weight_for` (`ask_tiers.py`), so no tier changes.
- **(d) Re-open after deletion.** `after_document_deleted` (`resolution.py:252-282`) re-opens a resolved student-visible system ticket of the removed paper's doc type (gated by `auto_queries_allowed`; never a declined one, never an officer-resolved one). After the move it also re-opens the Check 2 twin of a moved code, under the same gates.
- **(e) Held while the IC is busy.** While `ic_busy_questions` holds a moved identity code (`resolution.py` `without_busy` at line 168 and `held_open` at line 235; `ic_busy_questions.py` lines 34-64), the code is neither asked nor closed. Check 2 keeps that rule for the moved identity codes.

**Acceptance (tests, both).**
1. **Parity.** For every sync fixture, the set of (code, kind, doc_type, member, student_visible) asks after the move equals the set before. Only the source changes, from 'system' to 'check2', and the version stamp is added. `query_raised_notified_at` is also equal after each sync, with the student-query flag on and off (notify parity, round 3 F-A).
2. No new `source='system'` row is ever created (guard).
3. An open legacy system item of a code blocks a Check 2 twin.
4. A hidden confirm never reaches the student list or any student email, and never clears `query_raised_notified_at`. Test example: a notified case raises a hidden moved code; `query_raised_notified_at` is unchanged.
5. One parent IC ask per member (TD-1182).
6. Every family-link combination raises its paper (TD-1191).
7. `bank_details_missing` and the Vircle task are untouched.
8. **Seven per-code cases, each run with two syncs in a row** (the second sync must change nothing, including `query_raised_notified_at`, with the flag on and off), before and after the move, with the same result:
   - A resolved moved item whose gap fires again stays resolved (rule b).
   - A `CARD_ONLY` item raises no ask; an already open ask of that code stays open (rule a).
   - With `CHECK2_STUDENT_QUERIES_ENABLED` off and then on, the officer sees the same asks and the student sees exactly today's list (rule c and the CK2-04 gate).
   - Visibility: a moved code outside `STUDENT_DOC_REQUEST_CODES` never reaches the student list or a student email (rule c).
   - Re-open after deletion: removing a paper re-opens the moved ask of that doc type; a declined or officer-resolved one stays closed (rule d).
   - Not raised while busy: while `ic_busy_questions` holds a moved identity code, Check 2 does not raise it (rule e).
   - Not closed while busy: while `ic_busy_questions` holds it, Check 2 does not close an open ask of that code (rule e).
9. **Visibility and holding table (rule c).** A test pins the table above: for every moved code, student visibility, holding (with and without `needs_officer_eye`) and email inclusion equal today's values. A hidden code never holds the case.
10. **Tiers.** Every moved code keeps its tier (`test_ask_tiers` rows moved, counts updated).

**Build model.** Opus. **Review.** Adversarial, with a separate round for CK2-08 (identity).
**Owner phone check.** Yes, each: a case with a missing results slip and an offer letter (CK2-07); a case with a mother earner and no birth certificate, and a parent IC missing (CK2-08). The box shows them under the checker with the version chip.
**Complexity.** Large each. **Risk.** A twin ask during the changeover (mitigated by acceptance 3). A notification email sent twice, or a hidden moved code clearing `query_raised_notified_at` and so re-emailing a notified student (the `bump_query_notify_on_new_item` path is in the parity test; hidden codes stay out of `new_asks`; round 3 F-A). Check 2's own gates (`queries live`, the programme's governed asks map in `check2_specs`) silently dropping a code the system used to raise: the parity test runs with the programme map on and off.

### 6.10 Phase CK2-09: close the legacy path

**Pre-condition.** F4 re-probed: zero open `source='system'` items whose code is in `CODE_TO_TICKET` (counts only). The post-award system items (`bank_details_missing`, `vircle_setup_pending`) are not counted: they stay open by design.
**Goal.** Remove the dead creation code; keep the history rows and the constraint.
**Scope (about 12 files).**
- `resolution.py`: drop `CODE_TO_TICKET`, which now lives in Check 2, and the creation half of `sync_resolution_items`.
- `uniq_system_resolution_per_code` (`models/review.py:96-98`) is KEPT (recommended; review B1). `resolution_postaward.py:38` catches its `IntegrityError` and `vircle.py:76-78` uses `get_or_create`, so both rely on it. No migration. Narrowing it to a partial unique on `BANK_DETAILS_CODE` and `VIRCLE_CODE` is an optional later tidy, not in this plan.
- Delete the replaced code and its tests.

**Acceptance.** Full suite. No code path writes `source='system'` for a code in `CODE_TO_TICKET` (the CK2-05 guard); only the two post-award writers write `source='system'`. Old rows still read in the box. The constraint is still in place (a test creates a second post-award row for the same case and gets `IntegrityError`).
**Build model.** Opus. **Review.** Adversarial. **Phone check.** Yes: an old closed case still shows its history.
**Complexity.** Small. **Risk.** A late legacy item reopening. Mitigation: re-probe on the build day.

### 6.11 Phase CK2-10: one optional list (owner design input 4; TD-1189 label part)

**Goal.** One rule decides "optional". The student and the reviewer see the same marker. Optional asks fold.
**Scope (about 14 files).**
- `optional_asks.py` becomes the one home (`is_optional`). `ask_tiers.py` reads it for the label and keeps the weights for order.
- `check2_specs.DOC_SPECS` optional flags and the `DOC_TIERS` USEFUL entries are merged into one list (where they disagree, the owner decides: Q4).
- The serializers serve one `optional` flag: `detail_blocks.py` and the student resolution serializer.
- Web: the student ActionCentre uses the served flag for the "Optional" marker and the Decline button.
- Bump `check2_asks`.
- Tests: NEW `test_one_optional_list.py`, plus the eligibility guard (section 3.3); `DeclineOptional.test.tsx`, `OutstandingPanel useful` test (now in `OptionalGroup`).

**Acceptance (tests).**
1. `weight_for` and `is_optional` can no longer disagree (a test walks every code).
2. No document the income gate or the identity rail needs, as the last proof left, is optional.
3. EPF and salary-slip asks on the routes where the gate treats them as optional show "Optional" to the student.

**Build model.** Opus: labels decide whether a family thinks a paper is compulsory, which is eligibility-adjacent. **Review.** Adversarial. **Phone check.** Yes: an EPF ask shows "Optional" in all three languages and folds in the box.
**Complexity.** Medium. **Risk.** Labelling a needed paper optional. Mitigation: acceptance 2.

### 6.12 Phase CK2-11: re-asks across sources (TD-1183, TD-1184)

**Goal.** An officer upload closes the matching machine ask at once. Check 2 does not re-ask a paper the slot already holds, readable and current.
**Pre-condition.** CK2-00 F1 (how many of the roughly 101 held an unreadable or stale paper); CK2-07 and CK2-08 merged.
**Scope (about 10 files).**
- `resolution.resolve_doc_items_for_upload`: after an officer `request_code` upload, call `asks_sync.sync_pre_award_asks` for that doc type and member.
- `check2_queries`: skip a document ask when `ask_ledger` shows a readable, current paper for that type and member. When it is unreadable or stale, word it as a recheck. The water and electricity rechecks and `higher_results_*` follow the same rule.
- Bump `check2_asks`.
- Tests: NEW `test_officer_upload_closes_machine_ask.py`, NEW `test_no_reask_when_slot_holds_paper.py`.

**Acceptance.**
1. An officer upload of a parent IC closes the open Check 2 parent IC ask for that member in the same request.
2. No document ask is raised when the slot holds a readable, current paper.
3. `income_doc_stale` and `recent_letter_needed` still re-ask (by design).

**Build model.** Opus (uploads on the identity path). **Review.** Adversarial. **Phone check.** Yes.
**Complexity.** Medium. **Risk.** Treating a stale paper as current. Mitigation: the staleness rule is read from the existing `income_doc_stale` home, never re-written.

### 6.13 Phase CK2-12: pension (TD-1188, TD-1198)

**Owner ruling pc1** (`docs/decisions.md`, 16 Dec 2026, "A pension counts as income, like a payslip", TD-1079): a retired parent's pension statement is formal income, counted as a payslip is.
**Goal.** A pension proof has its own doc type, slot, sample and reader entry. Retired parents on newer cases are asked, if the owner rules so.
**Pre-condition.** Q5 and Q6 answered.
**Scope (about 16 files).**
- `DOC_TYPES` gets a `pension_statement` doc type, with:
  - its slot in `models/documents.py`;
  - its sample (web `DocSample`);
  - its reader entry (the supporting-doc reader, so `supporting_doc.json` is bumped: `MODEL_VERSION`);
  - its picker category (CK2-03's list);
  - `check2_specs`.
- `income_engine/pension.py`: the `FAMILY_TICKS_KEPT_BEFORE` cut-off, per Q6. This file is in the `verdict_engine` model, so bump `verdict_engine`.
- Messages en/ms/ta.
- **Cross-reference, 17 Dec 2026 (owner ruling INC-1; INC-06 is merged here, see `docs/plans/income/income_roadmap.md`).** Two named lines: (1) the pension paper is read for its monthly amount and the earner's name (today `supporting_doc.json` judges only genuineness and wrong type); (2) the pension slot satisfies the Check 1 income gate like a payslip (`services/income_gate.py`, `blockers.py`), so moving pension out of the payslip slot cannot stop it carrying route 2 or stop the amount being summed. The parity test in acceptance 4 covers both.
- Tests:
  - NEW `test_pension_slot.py`;
  - NEW `test_pension_ask_new_cases.py` (if Q6 = restore);
  - `test_income_evidence_homes.py` and `test_income_shown.py` stay green;
  - TD-1174 (held pension in income per person) is NOT fixed here; the plan only makes sure the new slot feeds the same home.

**Acceptance.**
1. A pension ask shows the pension sample, not the payslip sample.
2. A pension upload goes to the pension slot.
3. Income per person is unchanged for every existing fixture (or changes only as the owner ruled in Q6).
4. A pension statement is counted exactly as a payslip is (ruling pc1): same income home, same formal-salary treatment, same chips (a parity test pairing a pension fixture with a payslip fixture).

**Build model.** Opus. **Review.** Adversarial (eligibility). **Phone check.** Yes. **Complexity.** Medium-large.
**Risk.** Changing income per person by accident. Mitigation: the income evidence home tests and a before/after snapshot over the income fixtures.

### 6.14 Phase CK2-13: new Check 2 clarifies (TD-1189, TD-1190, TD-1193 to TD-1197)

*Cross-reference, 17 Dec 2026 (owner ruling INC-1): INC-10 ("said versus shown") runs after this phase and reuses its one reconciliation rule (TD-1195). INC-05's per-working-member ladder (payslip, then EPF, then amount, then paper) is named scope for CK2-11 and this phase, after CK2-08; it must say how it sits with CK2-27 and GUN-01 card words.*

**Goal.** Ask what the reviewers keep asking by hand, as facts for the reviewer, never as a change to need or income by themselves.
**Pre-condition.** Q4, Q7 and Q10 answered. Each clarify ships only if the owner said yes to it.
**Scope (about 20 files).** New `CLARIFY_SPECS` and `DOC_SPECS` entries in `check2_specs.py` and their raise rules in `check2_queries` / `check2_confirms`, as each owner rule allows:
- **TD-1189:** stop the EPF ask when it adds nothing (Q4).
- **TD-1190:** the informal-income clarify offers the optional support document.
- **TD-1193:** an optional JKM/PERKESO letter or medical paper when a parent is unable to work.
- **TD-1194:** a maintenance clarify (paid / unpaid / unknown) for `no_contact`.
- **TD-1195:** a stated-vs-documented income clarify above the owner's threshold (owner, 17 Dec 2026, reply "a": the same line as `matches`, max(10% of the stated figure, RM300), read from `_INCOME_MATCH_TOL_FRAC` and `_INCOME_MATCH_TOL_MIN`, never copied; only when `documented_total` is confident; CK2-00 counts the cases first), reading `income_engine/household.py`'s display-only reconciliation. That file is read, not changed. If the threshold must live in `income_engine`, bump `verdict_engine`.
- **TD-1196:** OKU: a profile line only, or an OKU card ask (Q7).
- **TD-1197:** rent and debt as reviewer facts only, if the owner wants them (Q10).
Also: the titles in `query_item_titles.TITLES`; en/ms/ta; the Guna card question text for each new code (Guna's coverage test fails a code with no card); bump `check2_asks`. Tests: one test file per clarify, plus a guard that no new clarify answer is read by `income_shown`, the income gate or any verdict file.

**Acceptance.**
1. Each clarify is raised only in its trigger case and never pre-submit.
2. Its answer is stored as a fact and shown to the reviewer.
3. No verdict, band or income answer changes (snapshot).

**Build model.** Opus. **Review.** Adversarial. **Phone check.** Yes, one case per new clarify.
**Complexity.** Large; if more than four clarifies are approved, split it (the parts are then CK2-13a and CK2-13b, and CK2-13 stays as the parent row with status split). **Risk.** A subjective proxy for need creeping in. Mitigation: the guard in the tests, and `halatuju_need_signal_principle`.

### 6.15 Phase CK2-14: late gaps (TD-1199)

**Goal.** A new document gap found at interviewing or later reaches the student, or the reviewer, instead of dying silently.
**Pre-condition.** Q2 answered.
**Scope (about 10 files).**
- `services/querying.py` `AUTO_QUERY_STATUSES`: either add the late statuses for a safe list of document asks (Q2 option a), or serve a "new gap" line to the reviewer's box so the reviewer sends it (Q2 option b).
- `higher_owed.LATE_ASK_STATUSES` is the existing pattern.
- `open_asks` (the post-lock upload door) must accept the late ask's doc type and member.
- Tests: NEW `test_late_gap_asks.py`; the post-lock door tests.

**Acceptance.** A missing paper found at interviewing is asked (a) or surfaced (b), and after QC decides nothing is asked.
**Build model.** Opus. **Review.** Adversarial. **Phone check.** Yes. **Complexity.** Medium. **Risk.** Opening uploads after the stage lock beyond the paper asked: the `open_asks` tests.

### 6.16 Phase CK2-15: sponsor-text leak scan and final gates (TD-1204, TD-1202)

**Goal.** No score, band, verdict word or "[deleted]" interview line can reach sponsor text. No final is written before the interview starts.
**Pre-condition.** The owner approves the banned-word list (Q-list in CK2-00); F2 and F6 known. Not blocked by the handover: this can be the first phase after v3.2.0. (Untangle, approved 16 Dec 2026: CK2-15's builder starts only after CK2-00 is done and the banned-word list approved; it does not run beside CK2-00.)
**Scope (about 12 files).**
- `profile_inputs.py`: keep scores, bands and `verdict_reason` out of the final's input. If this changes what the profile prompt receives, it is an INPUT change; the owner decides whether to bump `PROMPT_VERSION` (paid; re-drafts every unedited profile). Recommended: no bump; the scan in `pool.py` protects publication, and new finals pick up the cleaner input.
- `pool.py`: the publish-time scan next to the PII scan. **The scan holds no PII (review N3).** Like `scan_profile_pii` (`pool.py:338`), which returns field names only, the new scan returns rule names only (for example `score_pattern`, `band_word`, `deleted_line`). It stores nothing. If it logs, it logs only the application id and the rule name, never the matched text. `pool.py` has no logger today; if the builder adds one, the same rule holds.
- `profile_finalise.py`, `services/querying._maybe_autofinalise` and `management/commands/refresh_sponsor_profiles.py`: one gate (`queue_finalise`'s).
- Tests: NEW `test_sponsor_text_scan.py` (each banned form refuses publish), NEW `test_no_final_before_interview.py`, `test_sponsor_pool.py` updated.

**Acceptance.**
1. A seeded final holding "3/5", "suspect" or "[deleted]" is refused at publish.
2. A clean one publishes.
3. Neither path writes a final before interview start.
4. A refused publish returns rule names only: a test seeds a final holding a name and a score, refuses it, and asserts that neither the return value nor any captured log line holds the matched text, and that no row is written.

**Build model.** Opus (sponsor-facing). **Review.** Adversarial, including a leak hunt: every field that flows from the interview and the verdict into `profile_inputs`. **Phone check.** Yes: publish one clean test profile in the sandbox; a seeded bad one is refused.
**Complexity.** Medium. **Risk.** The scan refusing honest text (for example "genuine interest"). The owner approves the word list with sample phrases, and the scan matches whole phrases.

### 6.17 Phase CK2-16: profile staleness, the `_render_qa` filter, confirmed facts (TD-1201, TD-1203, TD-1205)

**Pre-condition.** Guna GUN-02 merged (TD-1173 fixed in `_render_qa` and `_answered_summary`).
**Scope (about 14 files).**
- `profile_inputs.py`:
  - `_render_qa` passes only answered student items (TD-1203);
  - the allowed list of confirmed facts (TD-1205).
- `profile_inputs.py` holds 426 lines. If both pass 560, split the fact list into `profile_facts.py` first, in its own commit.
- `services/ready_profiles.py` and `refresh_sponsor_profiles.py`:
  - the input fingerprint;
  - re-draft an unedited stale draft;
  - show an edited one as "out of date" with a diff (TD-1201).
- The profile model gets an `input_fingerprint` field (additive migration). The cockpit profile panel gets an "Out of date" line.
- Tests: NEW `test_render_qa_filter.py`, `test_profile_fingerprint.py`, `test_profile_confirmed_facts.py`; `test_a36_profile_goldens.py` is a lead refresh (goldens are lead-owned: Q9).

**Acceptance.**
1. Waived, officer-internal and hidden items never reach the profile.
2. A new student answer marks the profile out of date.
3. Confirmed facts appear as plain words, with no codes and no scores.

**Build model.** Opus. **Review.** Adversarial. **Paid test.** No. Mocked. Re-drafting real profiles is a paid run on the owner's yes.
**Phone check.** Yes. **Complexity.** Medium. **Risk.** The input change re-drafts profiles at scale if anyone bumps `PROMPT_VERSION`: this plan never does.

### 6.18 Phase CK2-17: the Interview box soft gate (owner design input 3)

**Pre-condition.** Picture ok.
**Scope (about 9 files).**
- `halatuju-web/src/lib/cockpitStages.ts` `showsInterviewStage`: new inputs `hasProposedSlots`, `hasBooking`, `hasNotes`; it returns `'full'`, `'folded'` or `false`.
- `deriveCockpit.ts` passes them.
- `InterviewPanels.tsx` draws the folded "Prepare questions ›".
- The API serves the three facts if the cockpit payload lacks them (the builder checks; the 38-query pin holds).
- en/ms/ta; tests: `cockpitCardStages.test.ts` (line 179 on), NEW `InterviewPanels.folded.test.tsx`.

**Acceptance.**
1. No slots, no booking, no notes: folded.
2. Any one of them: full.
3. A closed case keeps today's rule.

**Build model.** Sonnet. **Review.** Fresh Sonnet. **Phone check.** Yes. **Complexity.** Small. **Risk.** `cockpitStages.ts` is 471 lines; keep the change small, or move the interview rule to its own file first.

### 6.19 Phase CK2-18: the question library, the ledger read, the dedupe

**Pre-condition.** Library signed off (CK2-00); Guna GUN-02 merged (`question_text`); CK2-01 merged (`ask_ledger`).
**Scope (about 10 files).**
- NEW `interview_library.py`.
- `gap_engine.py`:
  - `_answered_summary` is replaced by a ledger summary, with real question text and state;
  - a deterministic `library_type_for(item)` map;
  - the "left out" list.
- `views_admin/interviews.py` `interview_agenda_full`:
  - the motivation and grit section's prompts come from the library;
  - the "left out" list is served.
- Usage log: record tokens per press (already logged under 'gap_spotter'; confirm, and add if not).
- Tests: NEW `test_interview_library.py`, `test_gap_ledger_summary.py`, `test_gap_left_out.py`; `test_gap_engine.py` updated (its hand-built fixtures are in the budget ledger; new tests use the factory).

**Acceptance.**
1. A topic answered in the ledger (typed answer, uploaded paper or reviewer note) lands under "left out" and never in the prompt's ask list.
2. Declined and waived asks show their state.
3. The model is mocked.

**Build model.** Sonnet. **Review.** Fresh Sonnet. **Phone check.** No (CK2-20 shows it). **Complexity.** Medium. **Risk.** `gap_engine.py` is also edited by Guna GUN-02; build after it.

### 6.20 Phase CK2-19: prompt, post-filters, the device rewrite

**Scope (about 10 files).**
- `gap_engine.GAP_PROMPT`: library types and quotas.
- The post-filter, which drops:
  - a "left out" type;
  - "bridge the gap" or top-up words;
  - written motivation asks.
- `anomaly_engine._detect_device_in_funding` and `interview_completeness.py`: the wording key.
- `halatuju-web/src/messages/{en,ms,ta}.json`: the `device_in_funding` text (Tamil by hand).
- Version: the gap engine's prompt version, if it has one. The builder checks `ai_registry` for `interview_gaps`. If anomaly wording is versioned, bump it.
- Tests: post-filter tests, and a wording test that no ask text contains "bridge the gap".

**Paid test.** YES, only with the owner's yes. About 5 presses on sandbox or consented test cases, at about US$0.01 each (estimate). It records tokens and the before/after delete-worthy count.
**Build model.** Sonnet. **Review.** Fresh Sonnet. **Phone check.** Yes: press "Suggest 3 more" on a case and see no already-answered topic. **Complexity.** Small-medium.
**Risk.** Prompt drift: the post-filter is deterministic and tested, so a bad model answer is filtered, not shown.

### 6.21 Phase CK2-20: "Suggest 3 more" and the "Left out" list (web + API)

**Pre-condition.** Picture ok; CK2-17, CK2-18.
**Scope (about 10 files).**
- No reviewer agenda lines and no "+ Add your own question" button (owner, 16 Dec 2026, `docs/decisions.md`). No new table.
- API: `interview_agenda_full` serves the left-out list and the type tags (the reviewer's own case only; through `_AdminBase`).
- Web, `InterviewPanels.tsx` and the agenda components:
  - "Suggest 3 more" (the existing press);
  - the folded "Left out: already answered";
  - suggested questions tagged by type, with a source line.
- en/ms/ta; tests.

**Acceptance.**
1. The box shows no "Add your own question" button (a test checks this).
2. Another reviewer's case refuses (403/404).
3. The "Left out" list folds.
4. `npm run gates` and `mobile-check` pass.

**Build model.** Sonnet. **Review.** Fresh Sonnet. **Phone check.** Yes. **Complexity.** Medium.
**Risk.** The verdicts `still_unclear` and `new_concern` were never used. This plan does not remove them; the owner may want them gone (not asked here; noted in section 12).

### 6.22 Phase CK2-21: the "couldn't save" log (only if CK2-00 shows it matters)

**Pre-condition.** F3 counted; Q8 = build.
**Scope (about 12 files).**
- NEW `UploadFailure` model: application, doc_type, member index, error class, size bucket, MIME type, created_at. It holds no file name, no content and no IP.
- Additive migration (hand-run first); RLS on plus a service_role policy; Security Advisor at 0 errors.
- The upload view records a row on each refused or failed upload.
- The box shows "N failed uploads" per doc type (CK2-02 component).
- A retention rule, for example 180 days (owner, in Q8).
- Tests.

**Acceptance.** A refused upload writes one row with no PII fields (a test lists the model's fields against an allow list); the box shows the count.
**Build model.** Sonnet. **Review.** Fresh Sonnet. **Phone check.** Yes: upload a too-large file and see the count. **Complexity.** Small-medium. **Risk.** PII creep in the error text: store an error CLASS, never the raw message.

### 6.23 Phase CK2-22: one interview-bound list and one text source (TD-1212, TD-1213)

**Untangle (approved 16 Dec 2026):** CK2-22 runs after untangle UNT-02 (they share `detail_blocks.py` and `views_admin/interviews.py`). The served interview-bound list becomes part of case facts. CK2-22 owns the one code-to-text key (TD-1213); untangle UNT-10 reads it and builds no second one.
**Pre-condition.** None from the handover: CK2-22 is display only and raises no ask, so it can run early (section 8). F10 is answered by a code read (section 3.9): every `open_reasons` item is `CARD_ONLY` and is left out of the list. The owner ruling of 16 Dec 2026 on IC copies (D1, section 11) replaces D1 = (a): an accepted copy shows no IC line, and only a conflict copy gets the one IC wording. At sprint start the builder confirms where `ic_low_confidence` and `document_not_genuine` surface for the agenda and the card (anomaly or verdict item; section 3.9, design 1) and writes the answer into this plan before keying their rows.
**Scope (about 18 files).**
- NEW `interview_bound.py` (section 3.9, design 1): the rows, and `interview_bound_items(verdict)`, which returns the live unresolved items whose code is listed. Pure; it reads the verdict it is given and builds none. Items that carry `CARD_ONLY` add no row of their own (lead ruling 2026-12-12); the fallback `income_unverified_needs_interview` stays on the agenda as today.
- `views_admin/interviews.py`: `interview_agenda_full` reads `interview_bound_items` in place of `_NEEDS_INTERVIEW_AMBERS` (removed). Anomalies and the motivation section stay.
- The cockpit payload serves the same list (`serializers_admin/detail_blocks.py`). It must reuse the verdict the payload already builds: the 38-query pin must not rise.
- `cockpitVerdict.ts` and `VerificationVerdict.tsx`: the "For the interview" line reads the served list. The soft-signal notes move under a "Noted" label.
- One code-to-text source: one key per code with a "held" text and a "question" text in `en.json`, `ms.json`, `ta.json` (Tamil by hand). The card, the verdict item and the agenda read it; `verdict_narrative.py` glosses read it too (flag off in production, so no paid cost). The old duplicate keys are deleted in the same change.
- The IC (owner ruling 16 Dec 2026; section 3.11). CK2-22 keys the display; CK2-25 decides which copies are accepted:
  - (i) **An accepted copy** (CK2-25 says the name and number match the other papers): no suspect line on the card, no `ic_low_confidence` or `parent_ic_low_confidence` item on the agenda, no Type chip on the IC. At most a reviewer-only note "Copy accepted: matches <paper kind>", naming the paper kind and never a value.
  - (ii) **A conflict copy** (a wrong or unreadable number, signs of editing, a name or number that does not match, or a page below the card-face floor): one wording for `ic_low_confidence` and `parent_ic_low_confidence`, shared by the card and the agenda, that names the conflict (for example "The IC number does not match the payslip") and never says "doesn't look genuine". It shows while the CK2-23 photo ask is open, and stays on the agenda after a decline or a photo that still reads suspect. The parent wording takes the member from the anomaly's `member` param, and its agenda and findings key is the server-supplied `key` (`parent_ic_low_confidence@<member>`); the code, and so the i18n key, stays `parent_ic_low_confidence` (CK2-25, round 2 F3).
  - (iii) **An unmatched IC** (no paper by nature; CK2-25, Q15): under Q15 (a) no suspect line and no agenda item, only a reviewer-only note "No other paper carries this IC". The Type chip stays as today, as the IC is never counted as genuine. Under Q15 (b) it is shown as (ii).
  - (iv) **An unproven IC** (papers exist but fail the guards, or a legacy result with no markers; CK2-25, round 2 F1): exactly as today, with the interim wording below: the suspect line and the agenda item stay. Never quiet, whatever Q15 says.
  - (v) **A pending IC** (our read is not finished; CK2-25, round 2 F2): today's anomaly and agenda item, with the interim wording below; no conflict wording. It hides nothing.
  - If CK2-22 lands before CK2-25, every suspect IC is still shown with the plain interim wording "IC not yet matched to the other papers" (round 1, N3); CK2-25 then moves each to (i) to (v). There is no "certified photocopy, not the card" fallback wording any more (Q13 fell away).
- Tests: NEW `test_interview_bound.py` (every listed code is emitted as unresolved by at least one fixture; the agenda and the served card list are equal for every fixture); the web test for the card line; the i18n gate.

**Acceptance.**
1. For every fixture, the card's "For the interview" list equals the agenda's machine list.
2. `income_declared_probable` and `income_salary_unsure` reach the agenda.
3. One code has one key; a test fails if a listed code has a second text key.
4. The applicant-detail GET stays at or below 38 queries.
5. A fixture whose income card holds only `open_reasons` (`CARD_ONLY`) items gets no new interview row beyond today's agenda.
6. A fixture with an accepted IC copy (CK2-25) shows no IC line on the card or the agenda; a fixture with a conflict copy shows the one conflict wording on both. Before CK2-25 lands, the second case is the only one.
7. No band, chip or ask changes (display only); `verdict_engine` files untouched, so no bump. If the builder finds it must edit a `verdict_engine` file, it bumps the version and the build moves to Opus.

**Build model.** Opus (round 2, S5: the texts speak about income and identity; the IC wording follows the owner ruling of 16 Dec 2026). **Review.** Adversarial. **Owner phone check.** Yes: a case with a declared income shows the same item on the card and in the agenda, in one wording.
**Complexity.** Medium. **Risk.** A reviewer loses a soft note they used. Mitigation: the "Noted" label keeps them.

### 6.24 Phase CK2-23: Check 2 asks first (TD-1214; the IC photo ask on a conflict copy)

**Pre-condition.** CK2-22 and CK2-01 landed. D2 = (a) is decided (16 Dec 2026). D1 is decided by the owner ruling of 16 Dec 2026 (accept a matching copy; photo only on a conflict), so the photo ask also needs CK2-25 landed: without it every suspect copy would get the ask. CK2-22 has recorded where `ic_low_confidence` surfaces: the phone-photo ask hangs on that code, and if it is an anomaly only, the builder stops and asks the lead how the ask is keyed (it is not in `CODE_TO_TICKET`). No closing ask for a `CARD_ONLY` item.
**Goal.** Every interview-bound code with a closing ask makes Check 2 ask for that paper or answer first. Only what no paper can settle, or what the student declined or could not give, goes to the interview list, as a specific question.
**Scope (about 16 files).**
- `interview_bound.py`: the closing-ask column and the chain (at most two steps; section 3.9 table).
- `check2_from_verdict.py` / `check2_specs.py`: closing asks are raised as `source='check2'` asks through the ledger and dedupe. Existing asks are reused ONLY while the code's own trigger is live (round 3, F-B; section 3.9, design 5); otherwise the closing ask is a new closing-ask code that opens and closes on the interview-bound code and is excluded from the verdict reconcile (so `declared_income_evidence_missing`, whose own trigger is `proof_wanted`, is not reused when that trigger is absent). A new ask code is also used where none exists (F11), with its student title in all three languages (Guna's card words).
- The interview list shows a code as a question only when its chain is used up: declined, "do not have", or the paper did not settle it. The question names what is left and why.
- **The phone-photo ask, on a conflict copy only (owner ruling 16 Dec 2026; round 2, S5).** Two new conditional codes, added to `DOC_SPECS` and `APPROVED_CHECK2` (`check2_specs.py`; `test_ask_tiers` rows and counts move with them):
  - `ic_photo` (doc type `ic`) and `{m}_ic_photo` (doc type `parent_ic`, with the member tag; the same members as `_MEMBER_PROOF_CODE`).
  - Raised ONLY when the IC is a conflict copy: `genuineness.bands.needs_attention` is true for that person's live IC (`genuineness/bands.py:115`; read today at `anomaly_engine.py:358-375`) AND CK2-25 answers `conflict` (a wrong or unreadable number, signs of editing, a name or number that does not match, or a page below the card-face floor). An `accepted` copy raises nothing. A `pending` answer (the named predicates in section 3.11: `ic_second_opinion_deferred` or `ic_busy_read_owed` on the card, a card read that failed on our side or never ran, or a source with `deferred_by_us` and `service_retry_open`) raises nothing, so our failure never makes an ask (`genuineness/ic.py:91-93`); once a window passes, the next sync judges the IC afresh. On a pending card, a conflict read off the card itself (a number or name that differs, `ic_nric_mismatch`, a number that is not 12 digits) is `pending`, not `conflict`, so it raises no ask; only the independent signals (the card-face floor, a tamper code, two other papers that differ from each other) raise it (round 3, R3-1). An `unproven` answer raises nothing (shown as today, the item stays on the agenda; round 2, F1). An `unmatched` answer follows Q15: nothing under (a), the ask under (b). At the Completed stage only, not while `ic_busy_questions` holds the IC, and once per code per application.
  - `{m}_ic_photo` is per member: the builder reads each member's latest `parent_ic`, not the one latest of any member that `_latest_parent_ic_doc` returns today (`anomaly_engine.py:71-72`).
  - **One ask per paper (round 3, R3-5).** A parent IC whose number cannot be read is a `conflict` ("not 12 digits"), and on the STR route the same card is already asked for by `{m}_ic_for_str_unreadable` (`check2_queries.py:194-195`; `_STR_IC_CODE`, `check2_specs.py:131-133`). So no `{m}_ic_photo` is raised while any `{m}_ic_for_str_*` ask for that member is wanted in this sync or open. The unreadable card stays with the existing ask. If that ask is resolved and the new card is still a conflict, the photo ask follows the normal rule (once per code per application). If the student declined it, no photo ask follows for the same card: the code goes to the agenda (the decline rule).
  - Tier: Q14 (conflict case only).
  - If the student declines, or the new photo still reads suspect, the ask is never re-opened and the code goes to the interview agenda (section 3.9, design 5).
  - **The answer can change while the ask is open (round 1, S6).** The match is worked out at read time, so a later paper can move an IC either way. Conflict to accepted while `ic_photo` or `{m}_ic_photo` is open (for example a matching payslip arrives): the ask has lost its trigger and the next sync resolves it as `resolved_by='system'` (section 3.9, design 5). This is intended: the paper settled it. Accepted to conflict (for example a later payslip with a different number): if the once-per-code ask was never used, it is raised; if it was already used (declined, or resolved earlier, by the student or by the system), no second ask, and the code goes straight to the interview agenda.
  - **No re-open (round 2, F5).** Today the `DOC_SPECS` loop re-opens a resolved Check 2 ask when its trigger fires again, unless the student declined it (`check2_queries.py:343-353`; the only exclusion is `optional_asks.is_declined(item)`). Without a change, accepted to conflict after a system-resolved `ic_photo` would re-open it, against "no second ask". So `ic_photo` and every `{m}_ic_photo` join a named no-re-open set checked in that branch (the same set CK2-07 and CK2-08 uses for the moved codes and CK2-24 for the closing asks). This matches "once per code per application" (`uniq_check2_resolution_per_code`, `models/review.py:100-102`).
  - The genuineness anomaly, the verdict caveat (`verdict_ladder.py:190-215`), the band and the chip stay unchanged: the ask adds a paper and moves nothing by itself (D2a).
  - The wording is CK2-22's conflict wording (ii). There is no separate fallback wording (Q13 fell away with the owner ruling of 16 Dec 2026).
- Bump `check2_asks`.
- Tests: NEW `test_closing_asks.py` (the informal earner chain: STR first, then the support letter; a declined STR moves on; a declined support letter sends the code to the interview list; a case with a clean family STR gets no closing ask; **the closing ask survives two syncs in a row when its native trigger is absent**, so the system reconcile does not resolve it, round 3 F-B); the parity test (cases with no interview-bound code get the same asks); the GUN-01 ask-card coverage test updated; **a certified copy whose name and number match the other papers raises no photo ask and shows no suspect line; a copy whose number does not match raises exactly one ask** (`ic_photo` for the student, `{m}_ic_photo` for the member); **a deferred read (`ic_second_opinion_deferred`) or a busy-owed read (`ic_busy_read_owed`) on a suspect IC raises no `ic_photo`, and the ask is raised at the first sync after the window passes if the IC is then a conflict; a conflict read off a deferred card (its number differs from a genuine payslip, or `ic_nric_mismatch`) raises NO ask while the window is open (round 3, R3-1); a tamper code or a page below the card-face floor on a deferred card does raise it; a card whose OCR failed on our side (a service-side `vision_error`, no number read) but which still holds a suspect genuineness score raises no ask inside the 72-hour window and none after it (`unproven`) (round 3, R3-1); a parent IC with an unreadable number and an open or wanted `{m}_ic_for_str_unreadable` raises no `{m}_ic_photo`, so the family gets one ask for that card (round 3, R3-5); an `unproven` IC raises no ask; conflict to accepted while the ask is open resolves it as `resolved_by='system'`; accepted to conflict after a system-resolved `ic_photo` (and after a student-resolved one) does not re-open it, puts the code on the agenda, and the same holds for `{m}_ic_photo` (round 2, F5).**

**Acceptance.**
1. A case with `income_declared_probable` and no STR on file gets the STR ask, never straight an interview line.
2. After both asks are declined, the agenda shows the specific question, once.
3. No closing ask is raised for a code with no closing ask (`ic_service_down`, `income_above_b40_line`).
4. No ask pre-submit (the CK2-04 guard holds).
5. A typed answer appears on the reviewer box and the interview list as a fact, and no chip colour or band moves (D2a). A "yes, another earner" answer adds no earner and changes no income figure.
6. A case whose live IC is a conflict copy (`needs_attention` true and CK2-25 does not accept it), at Completed, gets `ic_photo` once; a member's conflict parent IC gets `{m}_ic_photo` for that member. A copy CK2-25 accepts gets no photo ask. No photo ask while the IC is busy, none before Completed, none a second time.
7. After a decline, or a new photo that still reads suspect, the code is on the agenda and no photo ask is re-opened.
8. For a conflict copy, the anomaly, the verdict caveat, the band and the chip are the same before and after the ask (a parity test); the ask adds a paper and moves nothing by itself. The wording is CK2-22's conflict wording.
9. A certified copy whose name and number match the other papers for that person raises no `ic_photo` or `{m}_ic_photo` and shows no suspect line; the same copy with one number digit changed raises exactly one ask.
10. A `pending` IC (the named predicates, section 3.11) raises no photo ask and no conflict line, and keeps today's anomaly. On a pending card only an independent signal (the card-face floor, a tamper code, two other papers that differ) beats `pending`; a conflict read off the card itself does not (round 3, R3-1). An outage on our side never raises a photo ask, inside its window or after it. An `unproven` IC raises no photo ask and keeps today's line.
11. Conflict to accepted while the photo ask is open: the ask is resolved by the system. Accepted to conflict after the ask was used (resolved by the student or the system, or declined): no re-open, no second ask; the code is on the agenda.
12. One ask per paper (round 3, R3-5): no `{m}_ic_photo` while a `{m}_ic_for_str_*` ask for that member is wanted or open.

**Build model.** Opus (new asks on income and identity). **Review.** Adversarial. **Owner phone check.** Yes: a self-employed earner with a penghulu letter: the STR ask, then the support-letter ask, then the interview question.
**Complexity.** Medium-large. **Risk.** Ask fatigue: more asks before the interview. Mitigation: the chain cap, the decline rule, and the optional label where the gate does not need the paper (CK2-10).

### 6.25 Phase CK2-24: feedback, the upload calls the door (TD-1215)

**Pre-condition.** CK2-04 (the door) and CK2-23 landed.
**Scope (about 10 files).**
- CK2-04 already puts the door at `upload_read.py:371-372` (like-for-like, before `follow_documents` at :374). CK2-24 does not move it.
- `upload_read.py`: one more door call, `asks_sync.sync_after_upload(app)`, just after `resolve_doc_items_for_upload` (line 389), so Check 2 sees the request that call has just closed and the fresh prediction. `sync_after_upload` never raises (the upload must never block). The file is at 597 of 600 lines, so the change is net zero lines (the builder frees one line in the same function, for example by joining the local imports near line 371 into one) or the file is split first, moves only, in its own commit.
- The door closes a Check 2 closing ask when its code has left the live prediction's unresolved items, and raises the next ask in the chain.
- Loop guards (section 3.9, design 5) pinned by tests: once per code per application (the Check 2 constraint is on (application, code); a per-member ask uses a member code, like `{m}_ic_for_str_*`); no re-ask after a decline; at most two steps; a re-sync with nothing new raises nothing.
- **Resolved by an upload that did not settle the code (round 2, S3).** A closing ask that an upload resolved, where the code is still on the live prediction, is never re-opened: the code goes to the interview agenda. "Resolved by an upload" must tell `resolved_by='system'` (an auto-resolve by a sync) from a student upload; only a student upload counts (round 3, F-B). The door must not run the `check2_queries.py` re-open branch (343-353) for a closing ask. Cycle test: upload, resolve, sync again, and the ask stays closed and the code is marked for the interview. A second test: an item auto-resolved by the sync (`resolved_by='system'`) is not read as "answered by an upload".
- Tests: NEW `test_upload_syncs_check2.py`; NEW `test_closing_ask_loop_guards.py` (with the cycle test above); the CK2-04 parity test extended to the upload path.

**Acceptance.**
1. Uploading the support letter closes the support-letter ask and, when the prediction no longer lists the code, removes it from the interview list without a reviewer opening the case.
2. Ten re-syncs with no new upload raise no ask (guard).
3. An upload never fails because the door failed (the error is logged).
4. The read worker's run time per upload does not grow by more than an agreed margin (the builder measures queries per upload before and after).
5. Upload, resolve, sync again: a closing ask whose upload did not settle the code stays closed, and the code is on the interview agenda (the cycle test).

**Build model.** Opus. **Review.** Adversarial (a loop that asks again and again reaches families by email). **Owner phone check.** Yes: upload a support letter on a test case and see the ask close.
**Complexity.** Medium. **Risk.** A re-ask email storm. Mitigation: the guards, plus the existing email cool-down; the adversarial review walks the email path.

### 6.25a Phase CK2-25: accept a matching IC copy (TD-1217; owner ruling 16 Dec 2026; IDENTITY)

Numbered 6.25a so the later phase numbers stay as they are.

**Why its own phase, and not folded into TD-1162.** TD-1162 changes the one-image reader (`genuineness/ic.py`, model `ic`). This rule compares the IC with the other papers, which `ic.py` never sees (`genuineness/ic.py:88-117` takes only the image bytes). The two have different model guards (`model_table.py:24` `verdict_engine`, `:107` `ic`), different replays and different reviews. Folding them would mix a reader change with a verdict change in one diff. They do share a lane: CK2-25 is built with or straight after TD-1162, by the same Opus builder, and before CK2-23 keys its photo ask.

**Pre-condition.** Owner ruling 16 Dec 2026 (`docs/decisions.md:24`). Q15 answered (the gap: an IC no paper carries by nature), after the owner has seen the F16 counts (CK2-00). TD-1162's weights agreed by the owner (its own question), with both properties in section 3.11: a front-side copy with a readable number lands at `suspect`, never `not_ic`; and a typed or text-only page lands below the copy floor. The owner or lead has answered F4 (guard 3's text: option (y) or the fallback (z), section 3.11). After v3.2.0. CK2-22 and CK2-25 can land in either order (round 1, N2): before CK2-25, CK2-22 shows every suspect IC with the interim wording; CK2-25 then sorts them. TD-1162 is scheduled outside this plan; CK2-25 is built with it or straight after it, in the same lane.
**Untangle (approved 16 Dec 2026):** CK2-25 builds after untangle UNT-05 and UNT-04. `ic_copy_match.py` plugs its accepted-copy answer into `doc_problems`; the edit to `serializers/documents.py` waits for UNT-04.
**Goal.** A certified or clear IC copy whose name and number match a guarded paper for that person is read as accepted everywhere IC genuineness is read, except the IC lock (section 3.11). Any other suspect IC gets one of four answers: `conflict` (CK2-22 wording, CK2-23 ask), `unmatched` (Q15), `unproven` (as today) or `pending` (as today, no ask).
**Scope (about 27 files; 24 if option (z) is chosen).** Honest count, round 3 R3-7: source 16 (`ic_copy_match.py`, `verdict_engine.py`, `verdict_ladder.py`, `serializers/documents.py`, `anomaly_engine.py`, `document_snapshot.py`, `model_table.py`, the version log, `interview_completeness.py`, `income_engine/parent_ic_sources.py`, `deriveCockpit.ts`, `interviewCompleteness.ts`, `en.json`, `ms.json`, `ta.json`, `code-standards.json`); option (y) 3 (`ocr_keep.py`, `vision/ic.py`, `tests/test_ocr_keep.py`); tests 8 (`test_ic_copy_match.py`, `test_anomaly_engine.py`, `test_card_chips.py`, `test_interview_completeness.py`, `interviewCompleteness.test.ts`, the web cockpit test, `test_query_budgets.py`, the verdict ladder test). Under the 40-file budget; if the builder finds more, it splits at the lead's word.
- NEW module `ic_copy_match.py` (working name). `ic_copy_answer(doc) -> (answer, reason_code)` with `answer` in `accepted`, `conflict`, `unmatched`, `unproven`, `pending`; and `effective_ic_status(doc)`, which returns `genuine` for `accepted` and the stored canonical status for every other answer (`unmatched` and `unproven` are never counted as genuine, round 1, S2). It reads the case only through the `document_snapshot` readers and the helpers named below; it writes nothing.
- **The five answers, in this order (section 3.11; round 2, F1, F2).** The first rule that holds gives the answer.
  1. The stored status is not `suspect` (genuine, a `not_` status, unscored): no answer; the stored status stands. A wrong document stays wrong.
  2. A legacy result with no `markers` key: `unproven`, reason `no_markers`. Shown exactly as today; never accepted, never a fresh conflict (section 3.11).
  3. **An independent conflict signal (beats `pending`; round 3, R3-1).** Only signals that do not rest on the card's own read: below the card-face floor (markers stored and too few true); a tamper code (both from the separate genuineness call, `vision/ic.py:356-361`); two of the person's other papers (not the card) that carry different 12-digit numbers from each other, by `nric_match`, whatever their status. Answer `conflict`.
  4. **The card's own read is not finished (round 3, R3-1):**
     - `read_errors.ic_busy_read_owed(doc)` (`read_errors.py:161-170`): `pending`, reason `card_busy`;
     - `read_errors.ic_second_opinion_deferred(doc)` (`read_errors.py:132-146`): `pending`, reason `card_deferred`;
     - otherwise, `doc.vision_run_at` is None or `read_errors.is_ic_service_error(doc.vision_error)` (`read_errors.py:93-99`; a decode error is not this case): `pending`, reason `card_read_failed`, while the upload is inside `SERVICE_RETRY_WINDOW` (72 hours, `services/read_retry.py:66`; the window `_unread_ics` uses, `:174-187`); after it, `unproven`, reason `card_read_failed`.
     In this rule every signal read off the card itself waits: a number or name that differs from a paper, the student's `ic_nric_mismatch` and a number that is not 12 digits never give `conflict` here. This matches the code: a deferral may delay a signal, never create one (`read_errors.py:132-140`); `student_income_ic_check` turns a mismatch on a deferred card into `no_ref` (`income_engine/identity_checks.py:207-211`); the gate gives `ic_service_down` on a deferred card, not `ic_nric_mismatch` (`services/blockers.py:46-70`). Once the deferral window has passed, the read counts as complete again and rule 5 applies.
  5. **A conflict read off the complete card:** a different 12-digit number between the card and ANY of the person's papers, suspect, unscored or same-file ones included; any other veto (below); the student's `ic_nric_mismatch` (`services/blockers.py:16-70`); the IC number is not 12 digits. Answer `conflict`.
  6. **`pending` for a source:** no guarded paper matches and a source of that person is `read_errors.deferred_by_us(vf) and read_errors.service_retry_open(vf)` (`read_errors.py:190-196`, `:178-187`). Never `service_retry_open` alone: it is true for every row with no `SERVICE_RETRY_UNTIL` key, so a never-deferred paper would be pending for ever. A fault inside the match is `pending` too, and is logged.
  7. **`accepted`:** at least one paper for that person passes all three guards and matches the name and the number (below).
  8. **`unproven`:** the person has at least one paper of a kind that could carry the IC (the "before the guards" list, section 3.11), of any status, but none passes the guards with a match.
  9. **`unmatched`:** the person has no such paper at all (no paper by nature). It follows Q15.
- **Reason codes (working names, for `vocab_engine.py` via the lead):** `no_markers`, `below_floor`, `tamper`, `others_differ`, `number_differs`, `name_differs`, `nric_mismatch`, `card_deferred`, `card_busy`, `card_read_failed`, `source_owed`, `fault`, `number_not_12`, `matched_<paper kind>`, `no_guarded_match`, `no_paper`.
- **The card-face floor (round 1, B2):** the stored markers (`genuineness/ic.py:111`) show `has_face_photo` true AND at least one of `has_kad_pengenalan` or `has_identity_card` true; after TD-1162, the score floor.
- **The tamper codes:** `defect_code`, where present, is one of `edited_values`, `font_or_layout_mismatch`, `pasted_or_overlaid`, `imitation_of_issuer`, `wrong_document`, `unreadable`, `other` (`DEFECT_CODES`, `genuineness/ai_model.py:57-58`) or `unspecified` (`DEFECT_UNSPECIFIED`, `:60`). Round 1, N1: `other` is a sign the model saw and did not name, and `unspecified` means the model gave no code, so both fail closed. `not_official_copy` and `none` are NOT tamper codes: a photocopy is exactly what the ruling accepts.
- **The match (round 1, B1; section 3.11):** a paper counts only when it passes all three guards (genuine only, a separate file, not the card's own text) and carries a name that matches by `relationship_name_match` (`vision/names.py:328`) AND a number that matches exactly by `nric_match` (`vision/names.py:195-198`); `nric_close` does not count. For a family member the papers are exactly `parent_ic_sources(doc)` (`income_engine/parent_ic_sources.py:61-96`) with guard 3 on top (F4 below), reused, not copied. `parent_ic_sources` returns `id`, `type` and `nric` only, no name (`:61-96`). The name for each paper comes from the paper's own stored fields: for the birth certificate, `_bc_parent_identity(app, member)[0]` (`income_engine/identity_checks.py:70-86`, the same call that gives the number; it already requires that the BC's child is the student); for a payslip or EPF, its own `_doc_fields(proof)` name; for the STR, its recipient name. `ic_copy_match` looks these up by the returned `id` through the snapshot readers, so the name test and the number test read the same paper. For a parent's income proof the outcome is `student_income_ic_check(doc, proof)`'s `proof_name_status` and `proof_nric_status` (`income_engine/identity_checks.py:134-226`), called only with a guarded proof (round 1, N4). For the student the same three guards run on the birth certificate child row, the offer letter, the school-leaving certificate and the stamped results slip. A support letter (`income_support_doc`) and a guardianship letter play no part. It adds no new matcher.
- **The veto (round 2, F1, F7).** Read from the person's papers before the guards (section 3.11), not from `_corroborating_sources`' `veto_numbers`:
  - a number: a different 12-digit number (by `nric_match`) on ANY of the person's papers, whatever its status, the card's own file included, vetoes;
  - a name: a `mismatch` by `relationship_name_match` vetoes only on a paper that passed guards 1 and 2 (names are fuzzy reads, so a doubtful paper's name does not veto);
  - a results slip: its number counts, for a match or a veto, only on a stamped read (`slip_ic_match._stamped`, `slip_ic_match.py:40`);
  - a number that agrees on a dropped paper never counts toward a match.
- **Who the IC belongs to (round 2, F8).** For doc type `ic` (the student's own card), `ic_copy_match` never calls `parent_ic_sources` (which falls back to the named earner for an untagged card, `parent_ic_sources.py:79`) nor the family list: the student's IC is matched only against the student's four papers. For `parent_ic` the member is the card's `household_member`, as `parent_ic_sources` reads it.
- **One read of the case: build on `document_snapshot` (TD-282; round 2, F6).** `get_authenticity` runs once per document (`serializers/documents.py:279`), so a cross-paper lookup per IC must not add document queries. CK2-25 adds no new snapshot and no new serializer argument. `ic_copy_match` reads the documents only through the `document_snapshot` readers (`latest_doc`, `live_docs`, `tagged_members`), as `parent_ic_sources` (`:34`) and `identity_checks` (`:13`) already do. Inside the detail GET, where the snapshot is opened (`AdminApplicationDetailView.get`, `views_admin/applications.py:255`, "THE ONE PLACE"; `_detail_payload` joins it, `:53`), those reads cost no query; outside it they run today's query. No write path opens a snapshot (the module rule, `document_snapshot.py`: "NO WRITE PATH MAY OPEN OR READ A SNAPSHOT"): not the upload sync (CK2-24), not Check 2's sync, not a read worker. Each IC costs at most one `ocr_keep` read for guard 3 under (y); acceptance 6 holds the query pin, and if it would break, the builder stops and asks the lead.
- **One memo per request and per IC (round 3, R3-3).** Without one, the answer is worked out again by `get_authenticity` for each document (`serializers/documents.py:279-302`), again by `card_chips.doc_payload` (`card_chips.py:40-50`), and again by `verdict_engine` and `anomaly_engine`. Each run costs `parent_ic_sources` plus an `ocr_keep` query, and `ocr_keep.ids_with_kept_text_like` (`ocr_keep.py:133-152`) does not use the snapshot. So: `ic_copy_answer(doc)` keeps its result in a dict `{doc.pk: (answer, reason)}`. Where the dict lives: inside the detail GET it lives on the open snapshot object (a new slot in `document_snapshot.py`, which dies with the snapshot, and no write path opens one); on the student read (`STUDENT_READ_ROUTE`, outside the snapshot) it lives in the serializer `context` dict of that one request. It never lives on the application object, on a module global or across requests, and a write path (upload sync, Check 2 sync, read workers) gets no memo and works the answer out fresh. With the memo, each IC costs one `parent_ic_sources` run and at most one guard-3 read per request.
- **The served authenticity agrees everywhere (F6).** `get_authenticity` (`serializers/documents.py:279-302`) calls `ic_copy_match.effective_ic_status(obj)` directly for `ic` and `parent_ic`, with no context needed. So `card_chips.doc_payload`, which builds its own serializer (`card_chips.py:44-50`, `'authenticity': s.get_authenticity(doc)` at `:50`), gets the same answer as the cockpit payload. A test pins it: for every fixture, `doc_payload(doc)['authenticity']` equals the served `authenticity`. The file is at 597 of 600 lines: net zero lines, or split first, moves only, in its own commit.
- **Guard 3's text (round 2, F4). NEEDS AN OWNER/LEAD DECISION (changes the one-read-path allow-list).** Under option (y), section 3.11:
  - `ocr_keep.py`: `ids_with_kept_text_like` (`ocr_keep.py:133-152`) gains a `same_as_doc` option (the card's id). `ocr_keep` reads the card's kept text and the sources' kept text itself, compares them in memory and returns ids only; no text leaves it. The docstring "THE ONE READ PATH" (`ocr_keep.py:24-31`) is updated in the same commit.
  - `vision/ic.py`: one new function (the wrapper), the same steps as `_corroborating_sources` (`vision/ic.py:48-71`) with the card's id in place of its text. It is the only caller of `same_as_doc`. `ic_copy_match` calls it and never names `ocr_keep` (`MODULE_PATTERN`, `tests/test_ocr_keep.py:315`).
  - `tests/test_ocr_keep.py` (round 3, R3-4): `READERS` (`:275-315`) pins function names per module, not keyword arguments, so a `same_as_doc` pin is a new kind of scan and the builder writes it as one: a source scan that fails when `same_as_doc` appears as a keyword anywhere but `vision/ic.py`. A second new pin covers the wrapper's callers: the wrapper may be called only from `ic_copy_match.py`, so the read cannot spread to the student payload, a serializer or a write path. The `READERS` entry for `scholarship/vision/ic.py` (`:301`) and its comment are updated for the wrapper.
  - `model_table.py` (round 3, R3-4; a planned change, with the bump above): add the wrapper and `ocr_keep.ids_with_kept_text_like` to the `verdict_engine` pins (`model_table.py:24-62`), since a change to either changes what an accepted copy is.
  - Fallback (z), if the answer is no: no text read. A salary slip or EPF then never counts toward a match; it can only veto. A birth certificate or STR rests on guards 1 and 2 and its own type check. Under (z) these three files are out of scope.
  - Under either option, a card with no kept text of its own cannot run the same-text half, so no slip or EPF counts for it (fail closed).
- Every reader of IC genuineness reads through `ic_copy_match`:
  - `verdict_engine._suspect_genuineness` for `ic` (`verdict_engine.py:489-500`), which feeds `verdict_ladder._genuineness_step` (`verdict_ladder.py:45-51`) and the `ic_low_confidence` caveat (`verdict_ladder.py:183-206`): reads `effective_ic_status`;
  - the served `authenticity` (above), which feeds the Type chip (`doc_chips._genuineness_chip`, `doc_chips.py:163-172`) and so the card points: reads `effective_ic_status`;
  - `anomaly_engine._detect_ic_low_confidence` and `_detect_parent_ic_low_confidence` (`anomaly_engine.py:358-375`): read the answer. They stay silent only for `accepted`, and for `unmatched` under Q15 (a). They fire as today for `conflict`, `unproven` and `pending`, and for `unmatched` under Q15 (b). The interview-bound list (CK2-22) leaves out an `unmatched` IC under Q15 (a), while its verdict caveat, Type chip and band stay as today.
- **The parent IC anomaly goes per member (round 1, S3; round 2, F3).** Today it reads only the latest `parent_ic` of any member (`_latest_parent_ic_doc`, `anomaly_engine.py:71-72`). CK2-25 reads each member's latest `parent_ic` (`latest_doc(..., member=m)`; the other users of `_latest_parent_ic_doc`, `:277`, `:298`, are not touched). `InterviewSession.findings` is keyed by the agenda key (`models/interviews.py:98-101`), so two members would collide. The design:
  - The anomaly code stays `parent_ic_low_confidence` (so the i18n keys, `CHECK2_OWNED_ANOMALIES` and every code list are unchanged). It gains a `member` param.
  - The server supplies a findings key on the anomaly: `key = 'parent_ic_low_confidence@<member>'` (for example `parent_ic_low_confidence@father`). `@`, not `:`, because `<kind>:<code>` is already the agenda key of a folded entry (`interview_completeness.py:86`). `Anomaly` gains an optional `key`, served by `asdict`; every other anomaly has none.
  - Web (`deriveCockpit.ts:100-105`): the agenda item's findings code is `a.key ?? a.code`; the i18n lookup stays on `a.code` (`admin.scholarship.anomaly.${a.code}.question`), with the member from the params.
  - Server: `agenda_keys` (`interview_completeness.py:65-90`) appends the same key (`key or code`), so the completeness check (`missing_agenda_items`, the loop at `interview_completeness.py:106`) and the cockpit count the same items.
  - **An old bare finding (round 3, R3-2).** An old finding saved under the bare key `parent_ic_low_confidence` was written when the code read only the latest `parent_ic` of any member (`_latest_parent_ic_doc`, `anomaly_engine.py:71-72`). "Latest of any member" worked out at read time is wrong: a card uploaded after the finding was saved would inherit it, and the new member's identity item would drop out of `missing_agenda_items` and `decision_refusal`. Safer rule, chosen over "latest card only": the server sets `legacy_key = 'parent_ic_low_confidence'` on the anomaly ONLY when exactly one member has this anomaly AND that member's latest `parent_ic` was uploaded (`uploaded_at`, `models/documents.py:111`) before the session's `submitted_at`, or its `updated_at` when it has no `submitted_at` (`models/interviews.py:107-109`). With two or more members flagged, no member inherits the bare finding and each is asked afresh. Why this is the safer one: every doubtful case ends as one extra question for the reviewer, never as a missing one, and a card uploaded after the finding was saved can never inherit it. A timestamp on its own is not enough, because with two flagged members it cannot say which one the old finding answered. The server cannot know the session when it builds the anomaly, so the time test runs where the session is known: `agenda_keys` returns plain strings (`interview_completeness.py:65-90`), so it also appends no legacy string. Instead `missing_agenda_items` (`:101-106`) looks up a small side map the same module builds, `{key: legacy_key}` for anomalies with `legacy_key` set and the time test passed (`legacy_for(application, session)`), and treats a key as answered when `findings[key]` or `findings[legacy_for(...)[key]]` is answered. The cockpit reads the same map from the served anomaly (`legacy_key`, `answered_before`), so both count the same items. Test: member A is the only flagged card with a bare finding saved before; then member B's card is uploaded (with or without the anomaly); B does not inherit the finding, and A does so only if B has no anomaly.
  - One i18n text with the member in it, in `en.json`, `ms.json` and `ta.json` (Tamil by hand).
  - **Parity exception, stated:** a conflict on an older member's IC, which no check reads today, shows for the first time. That is the intended change; acceptance 2 holds per IC, not per case.
- **The IC lock stays on the stored status (round 1, S1).** `identity.card_is_genuine` (`identity.py:60-69`) is not changed, so an accepted copy never locks the IC (`locks_now`, `identity.py:140-148`) and never aligns the name (`card_speaks_for`, `identity.py:312-318`; `align_name_to_ic`, `identity.py:396`). The card shows "accepted" while the lock stays off. `parent_ic_sources._genuine` is not changed either: it tests the source papers, not the IC. A change to either needs an owner ruling.
- The stored `vision_fields['authenticity']` is never rewritten. The match is worked out at read time, so a later paper that conflicts turns an accepted copy back into a conflict copy at the next read (CK2-23, round 1 S6, says what happens to an open photo ask). A `pending` answer ends by itself: once a window passes, the next read gives one of the other four.
- Reviewer-only notes, with the paper kind and never a value: "Copy accepted: matches <paper kind>" for `accepted` (CK2-22 (i), optional); "No other paper carries this IC" for `unmatched` only (CK2-22 (iii)). `unproven` and `pending` get no note: they show today's line.
- **The `parent_ic_sources` docstring (round 3, R3-7).** Its header says "Nothing on the verdict path calls it" (`income_engine/parent_ic_sources.py:7`). After CK2-25 that is false: `ic_copy_match` calls it from the verdict path, the serializer and the anomaly engine. CK2-25 updates the docstring in the same commit, and states that the caller adds guard 3. No code change in that file.
- **Model guard.** Add `ic_copy_match` to `MODELS['verdict_engine']` files (`model_table.py:24-40`), bump `VERDICT_ENGINE_VERSION`, update the digest and the version log. Round 1, N5: `relationship_name_match` is not pinned in `verdict_engine` today (only `_canonical_nric`, `nric_close` and `nric_match` are, `model_table.py:57`), and the guards live in `vision/parent_ic_checks.py` and `vision/ic.py`, outside its files. So CK2-25 adds pins for `vision/names.py` `relationship_name_match` (and the names it reaches, as the `offer_parse` row does at `model_table.py:187`), `vision/parent_ic_checks.py` `card_face_markers`, `needs_kept_text`, `CARD_FACE_MARKERS`, `KEPT_TEXT_REQUIRED`, `vision/ic.py` `_corroborating_sources` and the new guard 3 function, the `read_errors` pending predicates (`ic_second_opinion_deferred`, `ic_busy_read_owed`, `is_ic_service_error`, `deferred_by_us`, `service_retry_open`), `services/read_retry.py` `SERVICE_RETRY_WINDOW` (round 3, R3-1) and `slip_ic_match._stamped`, so a change to any of them needs a bump. `income_engine/*.py` (`parent_ic_sources`, `identity_checks`, `buckets`) is already in its files. No `ic` bump in CK2-25: the one `ic` MODEL_VERSION bump rides TD-1162. If the builder finds the live path needs to store a tamper sign (the known limit, section 3.11), that prompt change rides the same TD-1162 bump, never a second one.
- **Lead-owned files (route to the lead, never edit).** The card bands move (an accepted copy loses its Type chip and its genuineness step, so an Identity or Income card may rise, for example from Probable to Certain). So: the Card Points KEY doc amendment, `eval/replay/settings.py`, `rulings.py`, `adapters.py`, `prediction_metrics.py`, `ai_score.py`, `verdict_context.py`, `vocab_engine.py` (the five answer codes and the reason codes) and the goldens all go to the lead. The builder sends the lead the replay band-move list; the owner sees it, with the F16 counts, before the push.
- **`serializers/documents.py` is not a `verdict_engine` file (round 3, R3-6).** `model_table.py` calls it "the serializer glue: a known gap", yet `get_authenticity` now drives the Type chip and the bands. CK2-25 says so here, and pins `get_authenticity` as in R3-4 (a planned `model_table.py` change). If the pin helper takes module-level names only, the `ic` and `parent_ic` branch moves to one module-level function in the same file (net zero lines) and that function is pinned.
- **Files in scope.** `ic_copy_match.py` (new), `verdict_engine.py`, `verdict_ladder.py` (round 3, R3-7: reads `effective_ic_status` through `_suspect_genuineness`), `serializers/documents.py`, `anomaly_engine.py`, `document_snapshot.py` (the memo slot), `income_engine/parent_ic_sources.py` (docstring only), `code-standards.json` (the new budget), `model_table.py` and the version log, `interview_completeness.py`, `deriveCockpit.ts` (and `interviewCompleteness.ts` if the legacy-key lookup sits there), `en.json`, `ms.json`, `ta.json`; under (y) only, `ocr_keep.py`, `vision/ic.py`, `tests/test_ocr_keep.py`; tests: `test_ic_copy_match.py` (new), `test_anomaly_engine.py`, `test_card_chips.py`, `test_interview_completeness.py` (the server/web parity tests, `TestTheAgendaIsTheCockpitsAgenda`), `interviewCompleteness.test.ts`, the web cockpit test for the key.
- Tests: NEW `test_ic_copy_match.py`, plus the files named above:
  - a student copy whose name and number match a genuine BC child row is accepted;
  - a parent copy matching their genuine payslip is accepted; matching only the STR when that parent is the named earner on the STR route is accepted;
  - **guards (B1):** a combined IC + payslip scan filed as the payslip (kept text shows the card's face words, or is the card's own text) is not accepted; a payslip with no kept text is not accepted, and its differing number makes a conflict; a suspect or unscored payslip, STR or birth certificate is not accepted (with nothing else, the answer is `unproven`); the card's own file filed again as a payslip is not accepted; a support letter with a matching number is not accepted, and one with a different number changes nothing;
  - **same text (F4, under (y)):** a source whose kept text is the card's own text is excluded, and `same_as_doc` is called only from `vision/ic.py`;
  - **floor (B2):** all 8 markers false plus a matching genuine payslip is a `conflict`; `has_face_photo` false with the header words true is a `conflict`;
  - a copy one digit off the payslip is a conflict (`nric_close` does not count);
  - a copy with a tamper `defect_code` is a conflict even when it matches; `other` and `unspecified` are conflicts; `not_official_copy` and `none` are not;
  - a `not_ic` read is never accepted;
  - a copy that matches one paper and differs on another is a conflict;
  - **veto (F1, F7):** a different 12-digit number on a suspect paper is a conflict; a name `mismatch` on a paper that failed guard 1 is not a veto; an unstamped results slip neither matches nor vetoes;
  - **unmatched and unproven (F1):** a non-earning sibling with no paper of any kind is `unmatched` and follows Q15; a parent with only a suspect payslip is `unproven`, keeps today's anomaly and gets no note; `effective_ic_status` for both is the stored status;
  - **legacy:** a result with no `markers` key is `unproven`, reason `no_markers`, never accepted, never a conflict;
  - **pending (F2; round 3, R3-1):** a deferred second opinion, a busy-owed card, a card whose read failed on our side, and a source with `deferred_by_us` and `service_retry_open` each give `pending`, the stored status and today's anomaly and wording; on a deferred card, a number that differs from a genuine payslip, a name that differs, `ic_nric_mismatch` and a number that is not 12 digits each give `pending`, NOT `conflict`; on a deferred card, a page below the card-face floor, a tamper code, or two other papers of that person with different numbers from each other give `conflict`; a card with a service-side `vision_error`, no number and a suspect score gives `pending` inside the 72-hour window and `unproven` (reason `card_read_failed`) after it, never `conflict`; a card with a decode error and no number is not `card_read_failed` (it is the file's problem); with the card's read complete and a source pending, a different 12-digit number on another paper still gives `conflict`; a source never deferred by us (no `review_manually`) is not pending even with no `SERVICE_RETRY_UNTIL` key; with the clock past each window, the answer is one of the other four;
  - **the student (F8):** for an `ic` doc, `parent_ic_sources` is never called (a mock asserts it), and an untagged `parent_ic` of the named earner never accepts the student's card;
  - **per member (S3, F3):** two parents, one accepted and one conflict, give one `parent_ic_low_confidence` for the conflict member only, with `key` `parent_ic_low_confidence@<member>`; two conflict members give two agenda keys and two findings rows; an old bare `parent_ic_low_confidence` finding counts as answered for the member whose card is the latest `parent_ic`, and not for the other;
  - **web key and i18n (F3):** the cockpit agenda uses `a.key ?? a.code` for findings and `a.code` for the text; the server's `agenda_keys` and the web agenda codes are equal for a two-member fixture; the i18n gate passes in all three languages;
  - **one answer everywhere (F6):** `card_chips.doc_payload(doc)['authenticity']` equals the served `authenticity` for every fixture; the served `authenticity`, the verdict caveat and the anomaly agree for every fixture;
  - **the ladder (round 3, R3-7):** an accepted copy gives no `ic_low_confidence` caveat and no step-1 cap through `verdict_ladder._genuineness_step` and `_add_genuineness_caveat`; a conflict, `unproven` or `pending` copy keeps both as today;
  - **legacy key timing (R3-2):** a later upload of another member's card does not inherit the old bare finding; with two flagged members neither inherits it; `missing_agenda_items` and `decision_refusal` still list the second member's identity item;
  - **the memo (R3-3):** one request runs `parent_ic_sources` and the guard-3 read once per IC however many readers ask; a write path gets no memo; a second request does not see the first request's answer;
  - **the serializer pin (R3-6):** the planned `model_table.py` pin on `get_authenticity` (or its module-level helper) fails when the function changes without a bump;
  - **the lock (S1):** an accepted student copy does not lock the IC and does not align the name; `card_is_genuine` is unchanged.

**Acceptance.**
1. A matching certified copy shows no Type chip, no `ic_low_confidence` line and no agenda IC line. The IC lock stays off for it.
2. A conflict copy is read exactly as today, per IC (parity test). The stated exception: a conflict on an older member's parent IC now surfaces, keyed per member.
3. The stored authenticity is unchanged on every fixture (read-time only).
4. `VERDICT_ENGINE_VERSION` bumped, digest updated, the new pins added; no `ic` bump in this phase.
5. The band-move list is with the lead and the owner before the push. The lead runs `band_shift_report` (read-only job, no paid calls) and gives the list; a builder does not run a replay.
6. Query budgets (round 3, R3-3). (a) The applicant-detail GET stays at or below 38 queries (the CK2-22 budget) on the existing fixture `THREE_DOCUMENTS = ('ic', 'results_slip', 'str')` (`tests/test_query_budgets.py:87`); that fixture holds a likely non-suspect IC, so on its own it cannot fail for this reason. (b) So a new fixture is added and a new dated budget admitted for it in `code-standards.json` (`_admitted`, TD-286): a suspect parent `parent_ic` plus a matching `salary_slip` with kept text, and the budget is no higher than the existing three-document one plus the cost of one `parent_ic_sources` run and one guard-3 read. (c) The student read budgets `STUDENT_READ_BUDGETS` (`tests/test_query_budgets.py:260`: `str-route-no-working-members`, `salary-route-one-member`, `salary-route-two-members`) run outside the snapshot, through the same `get_authenticity`; the two salary shapes gain a suspect parent IC and a matching payslip, and none of the three budgets rises. If any budget would break, the builder stops and asks the lead (the memo is the fix to try first).
7. A `pending` IC keeps today's anomaly and wording: no conflict line and no ask. On a pending card, a conflict read off the card itself is never a `conflict`; a card whose read failed on our side is never a `conflict`, inside its window or after it (round 3, R3-1). An `unproven` IC is shown exactly as today. The reviewer-only note "No other paper carries this IC" is shown only for `unmatched`.
8. The card chips and the cockpit payload give the same authenticity for every IC (F6).

**Build model.** Opus (IDENTITY). **Review.** Adversarial. The review must look at three weak spots on purpose: (1) a match to the STR alone ties the card to the STR, not to the student; the rule changes only the genuineness reading, and the relationship check (`student_income_ic_check`, `income_engine/identity_checks.py:134-226`) is not touched and still decides who the person is; (2) the combined IC + payslip scan, walked through every guard; (3) a typed page that copies one real paper, walked through the floor. **Owner phone check.** Yes: a case with a certified parent IC that matches the payslip shows no IC warning; the same case with a mismatched number shows the conflict line and gets the photo ask (after CK2-23).
**Complexity.** Medium-large. **Risk.** A forged copy built to match a real payslip passes. Mitigation: a forger with the real payslip already holds the real numbers; the card-face floor stops a typed page; the source guards stop a combined scan and a suspect source; the veto reads every paper; the relationship check stands; and the known limit (no stored tamper sign on live reads) is flagged to the lead so TD-1162 can close it.

### 6.26 Phase CK2-26: a declaration in the payslip slot shows as a support letter (TD-1210; MONEY)

**Pre-condition.** After v3.2.0. It does not need CK2-01 to CK2-25. The lead answers Q11 (the Card Points KEY doc) first, since a Date chip goes. (Untangle, approved 16 Dec 2026: CK2-26 waits for untangle UNT-04, which moves `card_chips_income.py` first; CK2-26 edits the moved file.)
**Scope (about 14 files).**
- `card_notes.py` `_letter_items` (lines 189-199): every `doc_seen = declaration` paper in the payslip slot takes the support-letter name, with or without an amount.
  - **F9 closed (review S4):** `card_notes` is in no `model_table.py` list, and no `verdict_engine` file imports it (its readers are `serializers_admin/detail_blocks.py`, `serializers_admin/required_docs.py` and `views/consent.py`). So the builder does ONE of two things: (i) prove by test that the rename is display-only (the band, the points and every chip state are equal before and after for each declaration fixture), or (ii) add `card_notes` to the `verdict_engine` file list with a version bump. Recommended: (i).
- `doc_chips_income.py:115`: such a paper gets no pay-period Date chip (the issue date comes later, with TD-1216). `doc_chips_income` is a `verdict_engine` file (`model_table.py:35`), so this change bumps `verdict_engine`.
- `card_chips_income.py` and `incomeNoteRows.ts`: support-letter advice in place of payslip advice. `card_chips_income.py` is at 598 of 600 lines: if it must grow, it is split first, moves only, in its own commit (and that split is itself a `verdict_engine` file change, so it carries the same bump).
- `IncomeWizard.tsx` slot copy (section 3.10): the payslip slot says where a declaration or penghulu letter goes. All three languages, Tamil by hand.
- Bump `verdict_engine` (its files change); amend the KEY doc (lead, Q11).
- **An approved support letter: owner ruling 2A (#374, `docs/decisions.md`, 2026-10-27, "Income declarations: header + approver, never Certain").** Every informal income paper needs an issuing header AND an approver. A declaration that now shows as a support letter is judged by that rule, in its existing homes, unchanged: `income_declaration.approval_unchecked` and `approval_missing` (`income_declaration.py:416`, `:428`); `doc_chips_income._V12_APPROVAL_KEYS` (`:291`) and `_v12_letter_approved` (`:297`); `card_chips_income._income_proof_rows` (`:446`).
- Tests: a declaration with an amount shows the support-letter name, no Date chip, support-letter advice; the informal cap still holds it at Probable; a real payslip is unchanged; the model version guards.

**Acceptance.**
1. A declaration with an amount is never shown as a payslip.
2. No card goes above Probable because of this change (the cap test).
3. Dropping the amber Date chip never lifts an informal-only card past Probable (a test over declaration-only fixtures, with and without an amount).
4. Ruling 2A holds: a support letter with no header or no approver is not counted as proof, before and after; one with both is counted (a test per case, using the homes above).
5. Every band change on the replay set is listed for the owner before release. The lead runs `band_shift_report` (read-only job, one rollback, every AI door shut, no paid calls) and gives the band-move list; a builder cannot run the replay on real cases, which needs that job and its read-only role.

**Build model.** Opus. **Review.** Adversarial. **Owner phone check.** Yes, before it goes live: one test case with a declaration in the payslip slot.
**Complexity.** Medium. **Risk.** Bands move on live cases. Mitigation: the replay list, and the owner's yes before release.

### 6.27 Phase CK2-27: informal earners are never told to bring a payslip (TD-1211)

**Pre-condition.** CK2-26 landed (both edit `incomeNoteRows.ts`; the same builder takes both, one after the other).
**Scope (about 6 files).**
- `incomeNoteRows.ts` `need.*` choice: an earner whose occupation is in `INFORMAL_OCC` (served from `family.py:108`, never copied into the web) gets STR or support-letter advice, never payslip advice.
- Keys in all three languages; tests for each informal occupation and for a formal earner (unchanged).

**Acceptance.** No informal earner sees payslip advice; formal earners are unchanged.
**Build model.** Sonnet. **Review.** Opus. **Owner phone check.** Yes, with CK2-26. **Complexity.** Small. **Risk.** A mixed household (one formal, one informal earner) shows both kinds of advice: the test covers it.

## 7. TD map

| TD | Short | Phase |
|---|---|---|
| TD-1173 | Raw codes in `_render_qa` / `_answered_summary` | Guna 2.0 GUN-02 (already planned there); CK2-16 and CK2-18 build on it |
| TD-1180 | No dedupe across askers (owner 1a: warn) | CK2-01 (server), CK2-02 (form) |
| TD-1181 | Box hides closed asks | CK2-01 (served), CK2-02 (shown) |
| TD-1182 | Parent IC asked twice | CK2-08 |
| TD-1183 | Officer upload closes only its own item | CK2-11 |
| TD-1184 | 101 re-asks of a held paper | CK2-00 (measure F1), CK2-11 |
| TD-1185 | Three title word sets; officer prompt untranslated | CK2-03 (after Guna GUN-01 to GUN-03) |
| TD-1186 | Picker lacks four types | CK2-03 (existing types), CK2-12 (pension statement); new doc types by Q3 |
| TD-1187 | doc_type not validated | CK2-01 |
| TD-1188 | Pension uses the payslip slot | CK2-12 |
| TD-1189 | EPF and slip optional; owner rule | CK2-10 (label), CK2-13 (stop EPF when it adds nothing, Q4) |
| TD-1190 | Support document for informal earners | CK2-13 |
| TD-1191 | Birth certificate / guardianship tests | CK2-08 |
| TD-1192 | Officer free text sent as identity | CK2-03 |
| TD-1193 | Sick parent | CK2-13 |
| TD-1194 | No-contact maintenance | CK2-13 |
| TD-1195 | Stated vs documented income gap | CK2-13 |
| TD-1196 | OKU | CK2-13 (Q7) |
| TD-1197 | Rent and debt | CK2-13 (Q10; may be closed "won't do" by the owner) |
| TD-1198 | Pension cut-off on new cases | CK2-00 (read the decision), CK2-12 (Q6) |
| TD-1199 | Late gaps | CK2-14 (Q2) |
| TD-1200 | GET creates items | CK2-04 |
| TD-1201 | Profile staleness | CK2-16 |
| TD-1202 | Finals before the interview | CK2-00 (trace F2), CK2-15 |
| TD-1203 | `_render_qa` filter | CK2-16 |
| TD-1204 | Scores and verdict into sponsor text | CK2-15 |
| TD-1205 | Confirm and document facts missing from the profile | CK2-16 |
| TD-1206 | 337 stalled pre-submit cases | CK2-04 covers only Check 2's part (a test that no machine ask is raised pre-submit). The expiry rule and the count change are OUT OF SCOPE: pipeline and queue work with its own owner rule. |
| TD-1210 | A declaration with an amount shown as a payslip | CK2-26 |
| TD-1211 | Informal earners told to bring a payslip | CK2-27 |
| TD-1212 | Card and agenda built from two lists | CK2-22 |
| TD-1213 | One fact, four texts; two IC wordings | CK2-22 |
| TD-1214 | "Interview" items never asked for a closing paper first | CK2-23 |
| TD-1215 | An upload does not make Check 2 look again | CK2-24 |
| TD-1216 | No issue date on the declaration read | Gopal 2.0 GOP-04 link; not built here |
| TD-1217 | A certified IC photocopy read as not genuine | Owner ruling 16 Dec 2026 (D1): CK2-25 (accept a copy whose name and number match the other papers; with or straight after TD-1162), CK2-22 (no line for an accepted copy, one conflict wording), CK2-23 (photo ask on a conflict copy only) |
| TD-1218 | A dry run of the query-email job still writes asks | Section 12; with or after CK2-04 |

## 8. Overlap with Guna 2.0 and the build order

**Files both plans touch.**

| File | Guna 2.0 | This plan | Rule |
|---|---|---|---|
| `serializers_admin/detail_blocks.py` `get_resolution_items` | GUN-06 adds an `addendum` field | CK2-01 serves closed asks and flags; CK2-04 removes the syncs | CK2-01 first; GUN-06 rebases on CK2-01; CK2-04 after GUN-06 or rebased |
| `OutstandingPanel.tsx` + admin resolution TS type | GUN-07 "Added later" marker | CK2-02 splits and renames it | CK2-02 first; GUN-07 lands in the new components |
| `profile_inputs.py`, `gap_engine.py` | GUN-02 fixes TD-1173 (`question_text`); GUN-06 addendum | CK2-15, CK2-16, CK2-18, CK2-19 | GUN-02 first; then CK2-16 and CK2-18 |
| `views/resolution.py` | GUN-04, GUN-06 | CK2-04 (one door), CK2-05 | CK2-04 before GUN-04 if both are ready; otherwise the later one rebases |
| `resolution.py`, `check2_specs.py`, code sets | GUN-01 coverage test over five code sets | CK2-07 and CK2-08 moves codes between sets | CK2-07 and CK2-08 updates the GUN-01 coverage test in the same change |
| `query_item_titles.TITLES` | GUN-01 to GUN-03 | CK2-03, CK2-13 | Guna owns the card words; this plan adds codes only |
| `halatuju-web/src/messages/{en,ms,ta}.json` | many keys | many keys | Rebase; the i18n gate catches a lost key |
| `ActionCard.tsx`, `lib/actionCentre.ts` | GUN-01 to GUN-03 | CK2-03, CK2-06, CK2-10 | CK2-06 after Guna GUN-01 to GUN-03 |
| `test_a36_profile_goldens.py` | lead refresh | CK2-16 | Lead refresh once, after both |

**Round 2: files shared with other work.**

| File | Other work | This plan | Rule |
|---|---|---|---|
| `views_admin/interviews.py` | (this plan) CK2-18, CK2-20 | CK2-22 replaces `_NEEDS_INTERVIEW_AMBERS` | CK2-22 first; CK2-18 and CK2-20 build on the served list |
| `genuineness/ic.py` | TD-1162 (signature score; owner ruled) | CK2-25 reads its stored result through `ic_copy_match`; CK2-22 and CK2-23 key on CK2-25's answer | No `ic.py` change in this plan. The IC-copy rule is cross-document and lives in `ic_copy_match.py` (verdict layer, `verdict_engine` bump). TD-1162 makes the one `ic` version bump and must land a front-side copy with a readable number at `suspect`, never `not_ic`, and a typed or text-only page below the copy floor; any live-path tamper sign rides that same bump |
| `genuineness/declaration_doc.py` | Gopal 2.0 GOP-04 (income slots) | TD-1216 (issue date) | Not built here; a reader change done beside GOP-04 |
| `incomeNoteRows.ts`, `IncomeWizard.tsx` | Gopal 2.0 GOP-04 advice for income slots | CK2-26, CK2-27 | CK2-26 and CK2-27 before GOP-04 if ready; otherwise the later one rebases. Gopal advises; the card advice stays the card's |
| `upload_read.py` (597 lines) | Gopal 2.0 leaves it untouched on purpose | CK2-04 (swap at 371-372), CK2-24 (one more call after 389) | Net zero lines each, or split first |

**Recommended order (at most two builders at once).**

1. After v3.2.0: **CK2-00** (owner and helper, no builder; the owner also answers Q12, which CK2-04 and CK2-07 need; D1 and D2 are already decided, D1 by the owner ruling of 16 Dec 2026 on IC copies; the owner answers Q15 here). Then **CK2-15 after CK2-00's banned-word approval** (high, sponsor-facing, independent; untangle, approved 16 Dec 2026: CK2-15's pre-condition is the owner's approval of the banned-word list from CK2-00, so it does not run beside CK2-00). In parallel: **Guna GUN-01**.
2. **Guna GUN-02 / GUN-03** (fixes TD-1173). In parallel: **CK2-01**. Then **CK2-26**, then **CK2-27** (one Opus builder; money, and families see the wrong advice today), once the lead has answered Q11.
3. **CK2-02**, then **CK2-03**. Then Guna GUN-06 and GUN-07 can land on the new box at any later point. **CK2-22** (display only) runs beside CK2-03.
4. **CK2-04**, **CK2-05**, **CK2-06**, **CK2-07**, **CK2-08**: the handover, one at a time (one Opus builder). **CK2-17** (Sonnet) can run beside it.
5. **CK2-25** (with or straight after TD-1162, in the same Opus lane as TD-1162; after v3.2.0), then **CK2-23**, then **CK2-24** (straight after CK2-08, same Opus lane), then **CK2-10**, **CK2-11**, then **CK2-12**, **CK2-13**, **CK2-14** (as owner rules arrive). CK2-23 goes before CK2-13 because both add Check 2 asks on income, and CK2-13's clarifies should see CK2-23's closing asks in the ledger. CK2-25 goes before CK2-23 so the photo ask reaches only conflict copies.
6. **CK2-16** and **CK2-18**, **CK2-19**, **CK2-20** (after Guna GUN-02 and CK2-22). **CK2-21** if CK2-00 says so. **CK2-09** whenever F4 reaches zero.

**Untangle (approved 16 Dec 2026; `docs/plans/2026-12-16-untangle-roadmap.md`, section 5 holds the combined step table, which the HalaTuju lead schedules from).** This plan's own chain is kept (CK2-01, then CK2-02 and CK2-03, then CK2-04). The untangle phases are added around it, and these points change:
- CK2-26 and CK2-27 wait for untangle UNT-04 (it moves `card_chips_income.py` first).
- CK2-22 runs after untangle UNT-02 (they share `detail_blocks.py` and `views_admin/interviews.py`), not beside CK2-03.
- CK2-04 to CK2-08 run after untangle UNT-03.
- CK2-25 runs after untangle UNT-05 and UNT-04.
- CK2-10 runs after untangle UNT-09.
- `model_table.py` and `model_versions/verdict_engine.json` (CK2-04, CK2-25, CK2-26): the rebase exception in the untangle plan's section 5. The phase that merges second recomputes its digest after the rebase and takes the next version.
- The untangle UNT-01 parity golden (untangle plan, section 2): CK2-01, CK2-04, CK2-22, CK2-25, CK2-26 and any other phase that changes a recorded output or a served key, or adds a `build_verdict` caller, re-records the golden (and the payload files and jest snapshot when served keys move) in its own diff; its reviewer reads that diff, and each change is listed for the owner.

Outside this plan: TD-1216 (the declaration issue date) goes with Gopal 2.0 GOP-04. TD-1162 (the IC signature score) stays outside: it makes the one `ic` reader bump. The owner ruling on IC copies is built inside this plan as CK2-25 (cross-document, `verdict_engine` bump), in TD-1162's lane; it does not change `ic.py`.

## 9. Facts and open facts

| # | Fact | Value | Source |
|---|---|---|---|
| — | Officer typed document asks that duplicated | 130 of 235 (55%) | Study, TD-1180 |
| — | Interview sessions; with no slots; started before slots | 403; 48 (42 offline); 41 | Study |
| — | Suggester runs in six months | 46 | Study (usage source 'gap_spotter') |
| — | Delete rates: anomaly, AI gap, device | 37%, 38%, 42% | Study |
| — | Coverage in the best 160 reviews | aid 92, siblings 91, expenses 89, course 86, housing 82, earner work 81 (%) | Study |
| — | Backend files branching on source; test files naming a source | about 20; 69 | Code read, 16 Dec 2026 |
| F1 | Of the roughly 101 re-asks, how many held an unreadable or stale paper | OPEN | CK2-00 probe |
| F2 | Which path wrote the six early finals | OPEN | CK2-00 probe |
| F3 | Declines whose note points at an upload failure | OPEN | CK2-00 probe |
| F4 | Open `source='system'` items today whose code is in `CODE_TO_TICKET`, by family (the post-award tasks are not counted) | OPEN | CK2-00 probe; re-probe before CK2-09 |
| F5 | Real tokens and cost per "Suggest" press | OPEN (estimate about US$0.01) | CK2-18 usage log; CK2-19 paid test |
| F6 | Live anon sponsor profiles holding a score, band, verdict word or "[deleted]" | OPEN | CK2-00 probe |
| F7 | Whether `reference_letter` and `bank_statement` are already in `DOC_TYPES` | OPEN | CK2-03 builder |
| F8 | Whether the cockpit payload already serves slot, booking and note facts | OPEN | CK2-17 builder |
| — | Declaration-read payslip-slot papers (last 3 months, submitted) | 155 applications; 140 with an amount; 118 of 171 papers with an empty period; 18 with a self-employed parent (60 across `INFORMAL_OCC`) | Round 2 study (relayed by the lead; not re-counted) |
| — | Suspect parent ICs (last 3 months) | 35, most reading like photocopies | Round 2 study (relayed; not re-counted) |
| — | Unresolved codes missing from the agenda | `income_declared_probable` (`verdict_income_salary.py:249, 581`), `income_salary_unsure` (`:419`) | Code read, 16 Dec 2026 |
| — | Not unresolved (evidence only) | `income_salary_probable` (`:421`); `utility_percapita_*`, `household_size_confirm` (`verdict_engine.py:231-233, 245`) | Code read, 16 Dec 2026 |
| — | Upload re-runs the prediction but not Check 2 | `upload_read.py:371-372` calls `sync_resolution_items` only | Code read, 16 Dec 2026 |
| — | Narrative gloss cost today | none: `VERDICT_CASE_SUMMARY_ENABLED` off in production | `docs/deployment.md:517` |
| F9 | Whether `card_notes.py` belongs to a model | CLOSED: it is in no `model_table.py` list, and no `verdict_engine` file imports it. CK2-26 proves the rename display-only by test, or adds it to `verdict_engine` with a bump | Code read, 16 Dec 2026 (review S4) |
| F10 | Whether any `income_open_reason.open_reasons` code ends in "confirm at interview" | ANSWERED: every `open_reasons` item is `CARD_ONLY` (lead ruling 2026-12-12); its fallback can be `income_unverified_needs_interview`. Left out of the interview-bound rows; a change needs a lead ruling (Q11) | Code read, 16 Dec 2026 (review S3) |
| F11 | The ask code for "does the family hold an STR" (an existing STR doc request, or a new confirm). Round 3 F-B: an existing code only while its own trigger is live, else a new closing-ask code | OPEN | CK2-23 builder |
| F12 | Whether `verdict_narrative.py` is pinned to a model or prompt version | OPEN | CK2-22 builder |
| F13 | Which papers carry each person's name and IC number (for the IC-copy rule) | ANSWERED: per person in section 3.11. Name test fuzzy (`relationship_name_match`, `vision/names.py:328`); number test exact (`nric_match`, `vision/names.py:195-198`; `nric_close` does not count). Every paper must pass the three source guards (genuine only, a separate file, not the card's own text; section 3.11). Gap: a non-earning sibling, a non-earning parent with no genuine birth certificate, or a non-earning guardian (the guardianship letter is not scored): the `unmatched` answer, Q15. A member whose papers exist but fail the guards is `unproven`, not Q15 (IC narrow review round 2, F1) | Code read of `vision/schemas.py`, 16 Dec 2026 |
| F14 | Whether a live IC read stores a tamper sign | ANSWERED: no. The default path stores no `defect_code` (`genuineness/ic.py:23-24`, `:115-116`), so "signs of editing" cannot be told on live reads; the match is the only check until TD-1162's bump. Flagged to the lead | Code read, 16 Dec 2026 |
| F15 | Whether `identity.card_is_genuine` should count an accepted copy as genuine | CLOSED (IC narrow review round 1, S1): no. `card_is_genuine` (`identity.py:60-69`) stays on the stored status, so an accepted copy never locks the IC (`identity.py:140-148`) or aligns the name (`identity.py:312-318`, `:396`); the card shows "accepted" while the lock stays off. A change needs an owner ruling. `parent_ic_sources._genuine` is removed from this row: it tests the source papers, not the IC | Code read, 16 Dec 2026 |
| F16 | Suspect student and family-member ICs by CK2-25 answer (`accepted`, `unmatched` by gap kind, `unproven`, `conflict`, `pending`) under section 3.11. "Markers false" (below the card-face floor) is counted apart from "markers absent" (a legacy result, read as `unproven`, reason `no_markers`). Copies accepted only through a payslip or EPF are counted apart, for the F4 decision (Q16). Cards whose own read is unfinished or failed on our side (`card_deferred`, `card_busy`, `card_read_failed`) are counted apart, with how many of them hold a card-read conflict that now waits (round 3, R3-1) | OPEN | CK2-00 probe (counts only; before Q15, Q16 and the CK2-25 band-move list) |

## 10. Risks

1. **A missed ask in the handover (identity).** If a code that the system raised is not raised by Check 2, a family is never asked for a paper the verdict needs. Mitigation: parity tests per phase (CK2-04, CK2-07, CK2-08), an adversarial review per phase, the owner's phone check, and the CK2-09 re-probe.
2. **A duplicate ask during the changeover.** A legacy open system item and a new Check 2 twin. Mitigation: the ledger treats an open legacy item as "already asked" (CK2-07 and CK2-08 acceptance 3).
3. **The read-only GET hides a trigger.** Some asks may only ever have been raised by a reviewer opening the case. Mitigation: the CK2-04 review walks every row of its "Callers today" table; "Check again" calls the door; the daily email sweep calls it too, but only for cases in their email window with the switch on, so it is not a full sweep (CK2-04 risk).
4. **Sponsor text leak (TD-1204).** It is already possible today. Mitigation: CK2-15 first after v3.2.0; F6 tells the owner if any live text is affected (a fix of live text is an engine re-run on the owner's yes, never a hand edit).
5. **Paid runs.** A `PROMPT_VERSION` bump re-drafts every unedited profile. This plan never bumps it without the owner. The CK2-19 paid test is about 5 presses.
6. **Clashes with Guna 2.0.** Both plans edit the same files (section 8). Mitigation: the order in section 8; whoever lands second rebases; the coverage test is updated in CK2-07 and CK2-08.
7. **Optional labels on needed papers.** Mitigation: CK2-10's eligibility guard.
8. **File size.** `check2_queries.py` (414), `profile_inputs.py` (426), `pool.py` (476), `cockpitStages.ts` (471), `resolution.py` (466), `upload_read.py` (597). Each phase checks room and splits first.
9. **Ask fatigue and loops (CK2-23, CK2-24).** More asks before the interview, and a feedback loop that could ask again and again. Mitigation: the chain cap, no re-ask after a decline, once per code per application (per-member asks use member codes), and an adversarial review of the email path.
10. **Bands move (CK2-26).** Removing the amber Date chip lifts some cards. Mitigation: the informal cap test, the replay list for the owner, and the owner's yes before release.

## 11. Owner questions

At most two options each; the recommended option comes first.

**Q1. Open system asks at the handover.** **ANSWERED 17 Dec 2026: (a).**
(a) **Recommended.** Leave them to finish: no data change; Check 2 treats them as already asked; the old code is removed once none are open.
(b) Migrate the open rows to Check 2 in one data step.
*Why (a):* (b) edits live identity-path rows, and the two unique rules make a clash possible.

**Q2. New gaps found at the interview or later (TD-1199).** **ANSWERED 17 Dec 2026: (a).**
(a) **Recommended.** Show the reviewer a "new gap" line in the box, and the reviewer sends the ask.
(b) Let Check 2 ask the student by itself for a safe list of document gaps until QC decides.
*Why (a):* the reviewer is already in the case at that stage, and (a) never surprises a student mid-interview.

**Q3. New document types (TD-1186).** **ANSWERED 17 Dec 2026: (a).** If `reference_letter` or `bank_statement` are not yet known document types:
(a) **Recommended.** Add them later, each with its own reader entry and sample, as a separate item.
(b) Let the reviewer ask for them as free text only, as today.

**Q4. EPF when it adds nothing (TD-1189), and where the two optional lists disagree (CK2-10).** **ANSWERED 17 Dec 2026: (a).**
(a) **Recommended.** Stop asking EPF when the earner's income is already proven by a payslip or the family's own STR; keep it optional otherwise. Where the lists disagree, "optional" wins only if the gate does not need the paper.
(b) Keep asking EPF from every earner, labelled optional.

**Q5. Pension proof (TD-1188).** **ANSWERED 17 Dec 2026: (a).**
(a) **Recommended.** Its own document type, slot and sample (CK2-12).
(b) Keep the payslip slot, but show a pension sample and words.

**Q6. Pension asks on cases after 10 Dec 2026 (TD-1198).** **ANSWERED 17 Dec 2026: (a).** The lead reads the job-split decision first; if the cut-off was not meant to stop new cases:
(a) **Recommended.** Restore the pension ask for new cases, with a regression test.
(b) Keep the cut-off; pension is left to the reviewer.

**Q7. OKU (TD-1196).** **ANSWERED 17 Dec 2026: (a).**
(a) **Recommended.** A profile line for the reviewer only; no new ask.
(b) An optional OKU card ask.

**Q8. "Couldn't save" (section 3.8).** **ANSWERED 17 Dec 2026: (a).** If the CK2-00 count shows real cases:
(a) **Recommended.** Build the no-PII failed-upload log, kept 180 days, with a count in the box.
(b) Fix the upload error messages only; no log.

**Q9. Lead-owned files.**
- CK2-16 needs a goldens refresh (`test_a36_profile_goldens.py`).
- CK2-07 and CK2-08 may touch the Card Points KEY doc, but only if a consent blocker turns out to read asks.
(a) **Recommended.** The lead does the goldens refresh after CK2-16, and amends the KEY doc only if the CK2-07 and CK2-08 builder finds a blocker that reads asks.
(b) Let the phase's Opus builder do it, with the lead's review.

**Q10. New clarifies (TD-1193, TD-1194, TD-1195, TD-1197).** **ANSWERED 17 Dec 2026: (a).**
(a) **Recommended.** Approve three now as reviewer facts only: the sick parent's JKM/PERKESO/medical paper (optional), maintenance paid/unpaid/unknown, and the income gap clarify (the owner sets the threshold). Close TD-1197 (rent and debt) as "won't ask".
(b) Approve them one at a time later.

**Q12. Should every sync point also run Check 2? (CK2-04, CK2-07; changes when students are emailed.)** **ANSWERED 17 Dec 2026: (a).** Today the Check 2 half runs only at submit, the student list (when live), the email sweeps and two jobs. An upload, a document removal, a results re-file and a route switch run the system half only. Once codes move into Check 2 (CK2-07 and CK2-08), those points must run both halves or the moved codes stop being raised and closed there.
(a) **Recommended.** From CK2-07 the door runs both halves at every sync point. Emails keep today's rules: only when `CHECK2_STUDENT_QUERIES_ENABLED` is on, the family quiet rule, and the Completed stage only (`auto_queries_allowed`). Effect: a student can be told of a Check 2 ask sooner (at an upload, not at the next sweep), and a few asks that are never raised today (the case left Completed before any Check 2 point) will be raised.
(b) Keep Check 2 at today's points only; the system-only points stay system-only until CK2-24. Moved codes are then raised and closed only at those points, so an upload no longer closes them at once.
*Why (a):* the moved codes behave as they do today (raised and closed at every point), and the email rules do not change.

**Q13. Fallen away (owner ruling 16 Dec 2026).** It asked for the wording shown when the IC is not the real card. The owner then ruled that a certified or clear copy is accepted when its name and number match the other papers (`docs/decisions.md:24`). An accepted copy shows no IC line, and a conflict copy shows CK2-22's conflict wording, which names the conflict. So no fallback wording is needed. The number is kept so later references stay right.

**Q14. Tiers of the moved codes and of the IC photo ask (CK2-07, CK2-08, CK2-23; round 2; photo part reworked for the owner ruling of 16 Dec 2026).** **ANSWERED 17 Dec 2026: (a).** Moved codes keep today's tiers (section 6.9, "Tiers"); the owner confirms them. The IC photo asks `ic_photo` and `{m}_ic_photo` are raised only for a conflict copy (CK2-23, CK2-25), so their tier covers only that case.
(a) **Recommended.** Same tiers as today: the 17 visible and the 6 hidden document codes stay Important (the hidden ones are kept from holding by `CHECK2_HIDDEN_CODES`); the confirms are Important by kind. The photo asks are Important, and exist only for a conflict copy: an accepted copy raises no ask, so it never holds a case or sends an email.
(b) The owner sets the tiers row by row.
*Why (a):* the move is a parity move; a tier change would change what holds a case or reaches an email. A conflict copy (a wrong number, signs of editing, a name or number that does not match) is a real identity doubt, so its photo ask is Important.

**Q15. An IC that no other paper carries, by nature (CK2-25; new, 16 Dec 2026; reworked after the IC narrow review rounds 1 and 2).** The owner ruling accepts a copy when its name and number match the other papers. Some ICs have no paper of any kind that could carry that person's name and number: a non-earning brother or sister (the STR names only the recipient, `vision/schemas.py:192`), a non-earning guardian (the guardianship letter is not scored, so it never counts), or a non-earning parent with no genuine birth certificate on file. This is the `unmatched` answer, and it is the only case Q15 covers. A member whose papers exist but fail the guards is `unproven`: it is shown exactly as today (suspect line and anomaly, no photo ask) and is not part of this choice. These ICs are not idle: a sibling's or parent's IC is often asked on the STR route to settle whose STR it is (`{m}_ic_for_str_*`, `check2_specs.py:132`, `:223`; raised at `check2_queries.py:195-196` from `income_str_ownership.str_check2_ic_asks`, `:190-194`), and STR ownership drives the income route and band. A name the student typed is not a paper (section 3.11), so it cannot be the match. The CK2-00 counts (F16) show how many cases fall here before you answer.
(a) **Recommended.** The third state, "unmatched: no paper carries it". No phone-photo ask, no suspect line on the card or the agenda, and a reviewer-only note "No other paper carries this IC". It is never counted as genuine, so the Type chip, the bands and any reader that needs a positive verdict (the STR ownership check, the IC lock) stay exactly as today.
(b) Treat it as a conflict and ask for a phone photo of the real card (CK2-23).
*Why (a):* nothing that decides money or identity moves: every reader that needs a genuine IC still sees today's status, so (a) only removes a line that says "doesn't look genuine" when nothing is in conflict. (b) would send a photo ask to most families with a non-earning sibling, for a doubt no paper raised.

**Q16. How guard 3 gets the card's text (CK2-25; new, IC narrow review round 2, F4; an owner or lead decision).** Guard 3 (section 3.11) compares a payslip's or EPF's kept text with the card's own kept text, to stop a combined IC + payslip scan from vouching for itself. That text lives only in `ocr_keep`, whose reads are pinned ("THE ONE READ PATH", the owner's choice of 28 Nov 2026).
(a) **Recommended: option (y).** `ocr_keep.ids_with_kept_text_like` gains a `same_as_doc` option (the card's id). `ocr_keep` compares the texts in memory and returns ids only; no text leaves it. The only caller is a new wrapper in `vision/ic.py`, and two new pins say so: `same_as_doc` is used only in `vision/ic.py`, and the wrapper is called only from `ic_copy_match` (round 3, R3-4). The wrapper and `ids_with_kept_text_like` are also added to the `verdict_engine` pins in `model_table.py`. The `READERS` pin for `vision/ic.py` in `tests/test_ocr_keep.py` and the "THE ONE READ PATH" docstring are updated in the same commit. This changes the one-read-path allow-list the owner chose on 28 Nov 2026: that reader moves from once per IC read to every verdict build.
(b) Option (z): no text read. A payslip or EPF can then only veto a number, never accept one. A birth certificate or STR still counts on guards 1 and 2.
*Why (a):* it keeps far more matching copies accepted (most parent copies are matched only by a payslip), and the privacy rule stays explicit and tested (ids only, one named caller). (b) is safe but leaves most of those copies `unproven`, so the ruling of 16 Dec 2026 would help few families. The F16 counts show the difference before you answer.

**Decided by the owner, 16 Dec 2026 (reply "1a. 2a.", `docs/decisions.md` line 18, commit a3bc9e3b2): D1 = (a) and D2 = (a).** They are kept below as the record and are no longer open. D1 was then replaced the same day by a later owner ruling (`docs/decisions.md:24`, reply "ok").

**D1 (DECIDED (owner, 16 Dec 2026): accept a certified or clear copy when name and IC number match the other papers). Certified IC photocopies (TD-1217; identity; linked to TD-1162).** Today a photocopy marked as a certified true copy reads as suspect, and the agenda says "doesn't look like a genuine card".
- **The ruling (`docs/decisions.md:24`).** A certified or clear photocopy of an IC is accepted when the name and IC number match the other papers on the case (STR, payslips, results slip, birth certificate and the rest; per person in section 3.11). It covers the student's IC and every family member's IC. The cross-paper match is trusted, not a stamp alone. The IC stays suspect only on a conflict: a wrong or unreadable number, signs of editing, or a name mismatch. Only then does Check 2 ask for a phone photo of the real card (CK2-23). Built as CK2-25, with or straight after TD-1162. Identity rails apply (Opus build, adversarial review, owner phone check), after v3.2.0.
- **Replaced: the earlier D1 = (a)** ("Check 2 first asks for a phone photo of the real card; if the student cannot give one, the certified copy is shown with one honest wording, 'certified photocopy, not the card'"). It is kept here only as the record. Q13, which set that wording, fell away.
- The old option (b), "accept a certified copy as genuine by a change in `genuineness/ic.py`", is NOT what was ruled: the ruling trusts the match across papers, which `ic.py` cannot see (section 3.11).

**D2 (DECIDED: a). May a typed answer ever change a colour?** (CK2-23; for example "the family has no STR" or "the business makes about RM800 a month").
(a) **Recommended.** No. Typed answers go to the reviewer and the interview list as facts; documents decide every chip and band.
(b) Allow a typed answer to change a colour in set cases.
*Why (a):* it keeps the owner's rulings that need stays on auditable income evidence (`halatuju_need_signal_principle`) and that uploaded documents decide the route, never a tap (`halatuju_documents_decide_route`).

**Q11. Lead-owned files touched by round 2 (a lead question, not the owner's).**
- CK2-26 removes a Date chip, so the Card Points KEY doc (`docs/card-points-system.html`) must be amended.
- If CK2-22 or CK2-23 adds a new code (for example a new STR confirm, F11), `eval/replay/vocab_engine.py` (and the code list in `lens_gap.py`) need the new code.
- `CARD_ONLY` items (every `income_open_reason.open_reasons` item, F10) are left out of the interview-bound rows and never get a closing ask, by the lead ruling of 2026-12-12. Any change to that (for example letting Check 2 ask for the paper behind an officer card reason) needs a new lead ruling first; no builder makes it.
(a) **Recommended.** The lead amends the KEY doc before CK2-26 goes live and adds any new code to the vocab list in the same release; the builder lists both in its hand-back.
(b) Let the phase's Opus builder edit them, with the lead's review.

Also at CK2-00, the owner signs off:
- the picture (the prototype);
- the question-type library (section 3.6);
- the device wording;
- the banned-word list for the sponsor scan (CK2-15);
- the tiers of the moved codes (Q14): the 17 visible and 6 hidden document codes Important, the confirms Important by kind.

## 12. Not settled in this plan

- The verdicts `still_unclear` and `new_concern` were never used. Should they be removed? Not asked; raise with the owner at CK2-20.
- The gap engine's own prompt version: whether `interview_gaps` carries one in `ai_registry`. The CK2-18 builder checks.
- The exact 38-query budget after CK2-01 adds closed items: the CK2-01 builder measures it, and it must not rise.
- Reviewer agenda lines (CK2-20): dropped by the owner on 16 Dec 2026; there is no "+ Add your own question" button.
- TD-1218: `send_due_query_emails.py:50` sits in the `--dry-run` branch, so a dry run calls `sync_check2_queries` and can write asks. CK2-04 keeps this as it is today (parity); the recommended fix is a read-only dry run, to be done with CK2-04 or on its own.

## Review log

- 16 Dec 2026: draft written by a planning helper (docs only). Needs the adversarial plan review (owner ruling 2a) before CK2-00.
- 16 Dec 2026, round 2: folded in the owner ruling "confirm at interview is not a way out" (commit 46bb69f35) and the card-versus-interview study. Added sections 3.9 to 3.11, phases CK2-22, CK2-23, CK2-24, CK2-26, CK2-27, TD-1210 to TD-1217, facts F9 to F12, risks 9 and 10, owner decisions D1 and D2, and lead question Q11. CK2-22 to CK2-25 is its own family, not folded into CK2-08, because CK2-07 and CK2-08 is a parity move and CK2-22 to CK2-25 changes behaviour. Study counts were relayed by the lead and not re-counted. The adversarial plan review covers round 2 too.
- 16 Dec 2026, Review round 1 (round 3 of writing; DONE, in two helper passes). Rebased on origin/main first (one conflict in `technical-debt.md`, TD-1209 against TD-1210 to TD-1217, both kept). Each fix checked against the code:
  - B1: section 3.2 scopes F4 to codes in `CODE_TO_TICKET` and keeps `uniq_system_resolution_per_code`, because `resolution_postaward.py:38` and `vircle.py:76-78` write `source='system'` rows and rely on it. CK2-05's guard allow-lists those two files. Pass 2: CK2-09's pre-condition and acceptance now count only open system items whose code is in `CODE_TO_TICKET`; CK2-09 and the section 4 `models/review.py` row keep the constraint (a partial unique on the two post-award codes is an optional later tidy); F4 reworded.
  - B3 and N2: CK2-04 has the full "Callers today" table (fourteen call sites in twelve files, with order and gate), drops the wrong `services/querying.py` caller, puts every caller on the door in CK2-04, keeps the `queries_live` gate, notes that jobs need the flag passed in, and adds owner question Q12 on emails. Pass 2: CK2-04's phone check walks each kind of caller; its risk text names the paths that relied on the cockpit GET and says the daily sweep is not a full sweep (`query_emails.py:102`: email window, not yet told, switch on). Found: `send_due_query_emails.py:50` sits in the `--dry-run` branch, so a dry run writes asks today (noted in the table; parity kept).
  - D1 and D2 are marked decided in section 11; Q12 added. Pass 2: sections 2, 3.9 (design 4), 3.11, the CK2-22 and CK2-23 pre-conditions and section 8 step 1 now say decided; section 8 step 1 asks Q12 at CK2-00.
  - Pass 2, B2: CK2-07 and CK2-08 has "Per-code rules that move with the codes" (CARD_ONLY; no re-nag for moved codes, the `check2_queries.py:343-353` re-open turned off for them; `CHECK2_HIDDEN_CODES` for codes outside `STUDENT_DOC_REQUEST_CODES`; `after_document_deleted` also re-opens the Check 2 twin) and acceptance 8, five cases with two syncs in a row.
  - Pass 2, S1: CK2-24 adds one door call after `upload_read.py:389`, net zero lines; the swap at 371-372 is CK2-04's.
  - Pass 2, S2: the loop guard is "once per code per application" (3.9 design 5, CK2-24, risk 9, TD-1215), as `uniq_check2_resolution_per_code` is on (application, code); per-member asks need member codes.
  - Pass 2, S3: F10 answered (every `open_reasons` item is `CARD_ONLY`); 3.9 and CK2-22 leave them out; Q11 says a change needs a lead ruling. `ic_low_confidence` and `document_not_genuine` are not in `CODE_TO_TICKET` and surface both as anomalies (`anomaly_engine.py:358-415`) and as verdict items (`verdict_ladder.py:193-215`); the CK2-22 builder confirms which the agenda and card read before the D1 photo ask is keyed.
  - Pass 2, S4: F9 closed (`card_notes` is in no model list; no `verdict_engine` file imports it). CK2-26 proves the rename display-only by test, or adds it with a bump; the Date chip change bumps `verdict_engine`; `card_chips_income.py` (598) splits first if it must grow.
  - Pass 2, S5: CK2-26 acceptance 3 (dropping the amber Date chip never lifts an informal-only card past Probable) and 4 (ruling 2A, with its code homes).
  - Pass 2, N3: CK2-15's scan returns rule names only, stores nothing, logs only the application id and the rule name; acceptance 4 tests it.
- 16 Dec 2026, Review round 2, part A (each cite checked against `halatuju_api/`; parts B and C follow):
  - R2-B1 (i): CK2-07 and CK2-08 rule (e), held while the IC is busy; two acceptance cases ("not raised while busy", "not closed while busy").
  - R2-B1 (ii): CK2-07 and CK2-08 rule (c) now applies `CHECK2_HIDDEN_CODES` and `needs_officer_eye` in `queries_sla._holding_q` and `query_items.open_student_items`; the visible/hidden table is pinned (acceptance 9); CK2-07 names the five offer codes one by one.
  - R2-B1 (iii): every moved code keeps its tier (acceptance 10); `test_ask_tiers` rows and counts move; tiers added to the CK2-00 sign-off and to owner question Q14.
  - R2-S1: CK2-04 model guard (`results_route.py` is a `verdict_engine` file, so CK2-04 bumps it) with the per-phase bump list; CK2-04 acceptance 9.
  - R2-S6: CK2-05 guard keys on `source`, lists the legitimate `resolved_by` checks and the `ResolutionItem` creates, and fails a create with no `source=`.
  - N1: constraint lines corrected to 96-98 (`uniq_system_resolution_per_code`) and 100-102 (`uniq_check2_resolution_per_code`).
  - N2: re-open branch in `check2_queries.py` is 343-353; `docs/deployment.md` flag text is 398-410.
- 16 Dec 2026, Review round 2, part B (cites trusted from the split; `family_quiet_sync.py:109` and its flag print checked here; part C follows):
  - R2-S2: CK2-04 "Callers today" gains six indirect-caller rows (assignment, `income_route_follow`, `upload_read`, `after_lock_read`, `views/documents.py`, `results_route`), the per-job flag rule, acceptance 10 (one sync per upload, or repeats proved harmless) and 11 (indirect callers and the two no-door jobs).
  - R2-S3: CK2-24 and section 3.9 design 5: a closing ask resolved by an upload that did not settle the code is never re-opened; the code goes to the agenda; cycle test and acceptance 5.
  - R2-S4: the 3.9 table rewritten for D2a: every closing ask is a paper upload or goes to the interview; the STR row leads to an STR upload (`income_proof_missing` or a new code, F11); "yes, another earner" is a fact only; `household_size_confirm` changes nothing.
  - R2-S5: CK2-23 keeps the phone-photo ask with codes `ic_photo` and `{m}_ic_photo`, its raise rule, tier (Q14) and decline rule, acceptance 6 to 8; fallback wording follows Q13 (added in part C); CK2-22 is Opus with adversarial review and an owner phone check, in the 6.1 row and the phase text.
- 16 Dec 2026, Review round 2, part C (DONE; round 2 is complete):
  - Q13 added to section 11 (wording when the IC is not the real card), with the sentence that the owner is also asked whether a certified or clear photocopy with a matching name and number should be accepted (that would replace D1a). Q14 was already in place; order is Q12, Q13, Q14.
  - Self-check 1 (plan against `docs/decisions.md` of 16 Dec and the rules index): one conflict. D1 in section 11 and TD-1217 said "certified photocopy, not the card itself"; the owner's record (`docs/decisions.md` line 18) says "certified photocopy, not the card". Both now use the owner's words and point to Q13 for the final wording. No conflict with ruling #374/2A: informal or declared income stays Probable at best, a clean family STR is Certain, and the 3.9 table has no typed answer that moves a colour (D2a). The `income_salary_unsure` row keeps "none; to the interview at once" (part B). Cool-off rule (only optional uploads skip the wait): the plan keeps today's email rules (Q12), so no change.
  - Self-checks 2 and 3: every phase has a goal, scope, acceptance, build model and review type. Lead-owned files are named in section 2, Q9 and Q11; a general line at the top of section 6 now sends any needed change to a lead-owned file or a golden to the lead.
  - Self-check 4: the same line says every build phase starts only after v3.2.0.
  - New TD-1218: `send_due_query_emails.py:50` in the `--dry-run` branch writes asks. Recorded in section 12.
- 16 Dec 2026, Review round 3 (NON-BLOCKING; folded in):
  - F-A (should-fix): CK2-07 and CK2-08 rule (c) gains "Notify parity": hidden moved codes stay out of `new_asks` on create and re-open, so they never bump `query_raised_notified_at` (`check2_queries.py:311`, `:407-412` against `resolution.py:246-247`, `:280-281`); acceptance 1, 4 and 8 and the risk line carry the parity check, flag on and off.
  - F-B (should-fix): a closing ask reuses an existing code only while that code's own trigger is live, else a new closing-ask code excluded from the verdict reconcile (section 3.9 design 5, CK2-23 scope and test, F11); CK2-24 tells `resolved_by='system'` from a student upload.
  - Tiers: CK2-07 and CK2-08 keeps moved codes out of `DOC_SPECS` or updates `test_ask_tiers.py:74-75` openly; moved `source='check2'` codes outside `DOC_TIERS` still read Important via `weight_for`.
  - N-1: CK2-12 cites ruling pc1 (`docs/decisions.md`, TD-1079) and adds acceptance 4 (pension counted exactly as a payslip).
  - N-2: 3.9 row 1 reads "declaration only" (a penghulu letter is itself an `income_support_doc`).
  - Cite check (read-only): every cite named in the round 3 brief matched the code; no number changed.
- 16 Dec 2026, IC rework for the owner ruling (`docs/decisions.md:24`, reply "ok": a certified or clear IC photocopy is accepted when its name and IC number match the other papers). Docs only; no code, no database, no AI call.
  - Section 1 (TD-1217 line) and section 3.11 rewritten: the ruling, where the rule lives, per-person matching papers, the name and number tests, the gap, the known limit, what stays.
  - Where the rule lives: a new pure cross-document module (`ic_copy_match.py`, working name) in the `verdict_engine` model, not `genuineness/ic.py`, because `ic_genuineness` sees only the image bytes (`genuineness/ic.py:88-117`). The one `ic` version bump stays with TD-1162.
  - New phase CK2-25 (6.25a; 6.1 row; code layout rows; model-guard bullet; build order step 5): built with or straight after TD-1162, in the same Opus lane, before CK2-23. `VERDICT_ENGINE_VERSION` bump and digest; band moves, the KEY doc, replay settings and goldens go to the lead.
  - Section 3.9: the `ic_low_confidence` row raises its closing ask only on a conflict copy; design 1 and 6 note that an accepted copy shows no IC line.
  - CK2-22: the "one honest wording per Q13" fallback dropped; what the card and agenda show for (i) an accepted copy and (ii) a conflict copy; build model stays Opus.
  - CK2-23: `ic_photo` and `{m}_ic_photo` conditional on a conflict copy (needs CK2-25); per member; acceptance 6 and 8 fixed; new acceptance 9 and tests (a matching certified copy raises no ask and no suspect line; a mismatching copy raises exactly one ask).
  - Section 11: D1 rewritten as decided by the ruling, the old D1 = (a) noted as replaced; Q13 marked fallen away (number kept); Q14 covers the photo-ask tier for the conflict case only; new Q15 (an IC no other paper carries; two options, (a) recommended).
  - Section 7 (TD-1217 row), section 8 (the `genuineness/ic.py` overlap row, step 1, step 5, the "Outside this plan" line) and section 9 (F13 to F15) updated. TD-1217 in `docs/technical-debt.md` now carries the ruling as its fix.
  - Older review-log lines that mention Q13 and the old D1 = (a) are kept as the record.
- 16 Dec 2026, IC narrow review round 1: BLOCKING (B1, B2, S1-S7, N1-N5); all folded in. Docs only; each cite checked against the code.
  - B1: section 3.11 and CK2-25 now use the parent-card source guards (genuine only, a separate file, not the card's own text; `parent_ic_sources.py:1-37`, `:82-96`, `vision/ic.py:48-71`) for every person, with the veto (`corroboration_failure`); the student's four papers get the same guards; a support letter plays no part (not scored, and copied from the IC under test); `parent_ic_sources._genuine` left out of F15; guard tests added.
  - B2: a card-face floor (`has_face_photo` and one of `has_kad_pengenalan` or `has_identity_card`, `genuineness/ic.py:111`); a score floor after TD-1162; TD-1162 gets the second property (a typed or text-only page lands below the copy floor) in section 3.11, section 8 and `docs/technical-debt.md`; floor tests added.
  - S1: `card_is_genuine` stays on the stored status; an accepted copy never locks the IC or aligns the name; the card shows "accepted" while the lock stays off; F15 closed.
  - S2: Q15 rewritten: (a) a third state "unmatched", no ask, no suspect line, a reviewer note, never counted as genuine; (b) a conflict with the photo ask. The reason now names the STR-ownership use of `{m}_ic_for_str_*`. Gap list adds a non-earning guardian and a member whose only papers fail the guards.
  - S3: the parent IC anomaly is keyed per member (a `member` param and a per-member findings key, one i18n text); the parity exception is stated; a two-member test added.
  - S4: one per-application source snapshot, built once and passed down; CK2-25 acceptance 6 keeps the applicant-detail GET at or below 38 queries.
  - S5: a fourth answer `pending` (deferred second opinion, busy render, a source read owed, or a fault): no status change, no ask; CK2-23 and CK2-25 tests and acceptance added.
  - S6: CK2-23 states conflict to accepted with an open photo ask resolves as system (intended), and accepted to conflict after the ask was used goes straight to the agenda; tests both ways.
  - S7: CK2-00 gets the F16 counts-only probe; the owner sees it before Q15 and the band-move list.
  - N1: `other` and `unspecified` count as tamper signs (fail closed); `not_official_copy` does not, as a copy is what the ruling accepts.
  - N2: CK2-25's pre-condition says CK2-22 and CK2-25 can land in either order; TD-1162 is outside this plan.
  - N3: the interim CK2-22 wording is "IC not yet matched to the other papers".
  - N4: a parent's income proof reuses `student_income_ic_check`'s `proof_name_status` and `proof_nric_status`, with a guarded proof only.
  - N5: CK2-25 pins `relationship_name_match` and the guard functions in `vision/parent_ic_checks.py` and `vision/ic.py` under `verdict_engine`.
- 16 Dec 2026, IC narrow review round 2: BLOCKING (F1, F2; F3-F8); all folded in (commits 7ed63b8fe, bf11d65d1).
  - F1: a member whose papers fail the guards is `unproven` (shown as today, fails closed), not `unmatched`; Q15 covers only "no paper, by nature". The veto reads every number on every paper, whatever its status.
  - F2: `pending` gets named predicates (`ic_second_opinion_deferred`, `ic_busy_read_owed`, `deferred_by_us` with `service_retry_open`), so it always ends and hides nothing.
  - F3: the parent IC wording and key per member (`parent_ic_low_confidence@<member>`), one conflict wording on the card and the agenda.
  - F4: guard 3's text source named; options (x), (y), (z) checked; the one-read-path change goes to the owner or lead as Q16.
  - F5: `ic_photo` and `{m}_ic_photo` join a named no-re-open set in the `check2_queries` re-open branch (343-353).
  - F6: `ic_copy_match` reads only through `document_snapshot`; no new snapshot, no query added; a query pin.
  - F7: the veto is deliberately broader than `_corroborating_sources`; CK2-25 does not reuse its `veto_numbers`.
  - F8: for doc type `ic`, `ic_copy_match` never calls `parent_ic_sources` (its named-earner fallback is wrong for the student's own card); a test pins it.
  - Other: a legacy result with no stored markers is `unproven` (reason `no_markers`), never accepted and never a fresh conflict; F16 counts "markers absent" apart from "markers false", `unmatched` apart from `unproven`, and payslip or EPF-only accepts apart.
  - Cite check: all brief cites correct. Plan drift fixed: `interview_completeness.py` `:107` is `:106`; the `check2_queries` re-open branch is 343-353 (not 342-353).
- 16 Dec 2026, IC narrow review round 3 (the last): BLOCKING (R3-1); R3-1 and R3-5 folded in (pass A). Docs only; each cite checked against the code.
  - R3-1: a failure on our side never makes a photo ask. On a card whose own read is not finished (deferred second opinion, busy-owed, or a read that failed on our side or never ran), every signal read off the card (a number or name that differs, `ic_nric_mismatch`, a number that is not 12 digits) waits as `pending`, as the code already does (`read_errors.py:132-140`; `identity_checks.py:207-211`; `blockers.py:46-70`). Only independent signals beat `pending`: the card-face floor, a tamper code (both from the separate genuineness call, `vision/ic.py:356-361`), and two other papers that differ from each other. A service-side `vision_error` or a read that never ran is `pending` inside the 72-hour sweep window (`services/read_retry.py:66`, `:174-187`), then `unproven` (`card_read_failed`), never a conflict. Section 3.11 (table, predicates, precedence, veto), the 3.9 row, CK2-23 (raise rule, tests turned round, acceptance 10), CK2-25 (rules 3 to 9, reason codes, pins, tests, acceptance 7), F16 and TD-1217 updated.
  - R3-5: no `{m}_ic_photo` while a `{m}_ic_for_str_*` ask for that member is wanted or open (`check2_queries.py:194-195`; `check2_specs.py:131-133`), so an unreadable card gets one ask. CK2-23 scope, test, acceptance 12 and the 3.9 row updated.
  - IC narrow review round 3 pass B: R3-2, R3-3, R3-4, R3-6, R3-7 folded in.
  - R3-2: the bare legacy finding attaches only when exactly one member has the anomaly and that card was uploaded before the session's `submitted_at` (else `updated_at`); `missing_agenda_items` reads a `{key: legacy_key}` side map because `agenda_keys` returns strings. Test added.
  - R3-3: one memo per request and per IC (on the snapshot in the detail GET, in the serializer context on the student read); a suspect-parent-IC plus payslip budget fixture; `STUDENT_READ_BUDGETS` named in acceptance 6.
  - R3-4: pins on `same_as_doc` (keyword scan) and on the wrapper's callers (`ic_copy_match` only); wrapper and `ids_with_kept_text_like` added to the `verdict_engine` pins; Q16 (a) says so.
  - R3-6: `serializers/documents.py` named as not a `verdict_engine` file in CK2-25 scope, with a `get_authenticity` pin.
  - R3-7: file count made honest (about 27); section 4 wording matches F6; `verdict_ladder.py` added to CK2-25 scope and tests; `parent_ic_sources` docstring update added; the name for the birth certificate parent test comes from `_bc_parent_identity`.
- **IC part: 3 narrow review rounds done; all findings folded in; a 4th round only on the owner's yes.**
