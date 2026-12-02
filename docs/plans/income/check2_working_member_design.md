# Check 2 and every working member: read-only design advice (code at 03461db32)

Paths: API = halatuju_api/apps/scholarship (A/), web = halatuju-web/src (W/). No file edited, no DB touched.
Earlier work read first: working_member_logic_audit.md, income_ask_audit.md, income_roadmap.md (owner amendments of 28 Nov), family_roster_redesign_advice.md.

## A. What Check 2 asks today, per working member

"Working" in Check 2 = ROSTER OCCUPATION, not the ticks.
- `household_status_gaps` (A/income_engine/gaps.py:149-): father, mother, then the first roster entry of each role guardian / brother / sister. `member_income_status` (gaps.py:102-117) says "satisfied" for a NON_EARNING code (family.py:87), else "need_proof" unless `income_shown` is true (gaps.py:20-58, via `_member_income_documented`).
- Only the FIRST entry of a role is read (gaps.py docstring, the "older limit"). A second working sister is invisible.
- The ticks (`income_working_members`) are not read in Check 2. They are the Check 1 form's list (income_engine/relationships.py:283-290).

What is asked, per member (A/check2_queries.py `_gap_sets` 292-419, DOC_SPECS 100-143):

| Doc | Ask code | Who | Notes |
|---|---|---|---|
| Salary slip | `<m>_income_proof_missing` (doc_type salary_slip, member tag) | formal earner with no income shown | informal occupations are skipped (check2_queries.py:356-372) |
| Informal | clarify `informal_income_detail` (words), then household `declared_income_evidence_missing` (income_support_doc) | informal earner | needs a declared amount first; a letter alone is not "shown" (income_shown.py:181-215) |
| EPF | `<m>_epf_missing` (optional) | member with a slip, no EPF, slip shows a KWSP line or is unscored (income_engine/epf_evidence.py `employed_epf_members`); plus unemployed members with EPF corroboration | already "slip present, EPF optional" |
| IC | `<m>_ic_for_str_missing/_unreadable` (doc_type parent_ic, member tag; check2_queries.py:159-160) | only the STR owner | NO general "working member's IC" ask |
| Pension | `<m>_pension_proof_missing` (salary_slip slot) | after a "yes" | parents only |

Other places that speak about a member:
- Coach lines `income_ic_needed` / `income_proof_needed` (income_engine/advice.py:46,73-74; help_verdict.py:149-153; copy in help_engine.py:75,77,183,205). These are advice shown after an upload, not tickets. `income_ic_needed` fires only when a slip/EPF is tagged to a member with no IC (help_verdict.py:149-153), and says the IC "is required ... cannot be completed" (help_engine.py:77).
- `income_proof_needed` fires whenever the slip is missing, even when an EPF or declared+letter already shows income (advice.py:73-74 vs income_shown.py). Coach and gate disagree.
- No ask lives in optional_asks.py; that file only holds the decline logic (see C).
- `followups.py` and `gaps.py` hold the gap tests; `check2_queries.py` turns them into tickets.

## B. Slots and doc types per member today

- Doc types: IC = `parent_ic` ("Parent/Guardian IC"); slip = `salary_slip`; EPF = `epf`; informal letter = `income_support_doc`; relationship = `birth_certificate` (mother), `guardianship_letter` (guardian). A/models/documents.py:21-45.
- Member tag: `household_member`, choices father / mother / guardian / brother / sister (documents.py:74-90). Max length 10.
- Slot key is (doc_type, household_member, request_code) (documents.py:171-179; views/documents.py:94-98, 168-215). System Check 2 asks have request_code '' (ActionCard.tsx:183 gives a code only to `officer_` items), so a slip upload for "sister" lands in the one live (salary_slip, sister, '') slot.
- Can the Action Centre upload an IC for a brother, sister or guardian? The server accepts it (`parent_ic` plus member tag; nothing refuses it post-consent; `earner_tag` force-tags only before consent on the STR route). But the web only offers it where an open ask names `parent_ic`, i.e. the STR-owner IC asks. So today: only when that person owns the STR. Otherwise there is no IC card for them.
- A re-upload to an occupied slot REPLACES it: `_is_single_instance` is always True (views/documents.py:106-108), the old row is superseded. So an IC dropped into the slip card (case #913) replaces the slip. The reverse is also possible.
- Slip, EPF and letter reads are "blank tag counts too" on the STR route (`_cluster_docs`, identity_checks.py:243-270; epf_evidence.py uses `household_member__in=[member, '']`). On the salary route a blank tag is never attributed.
- One letter can serve everyone only if it is untagged: `income_support_docs` reads `members=[member, '']` (income_shown.py:150-154).

## C. Where "I don't have this" exists

- A/optional_asks.py: only 4 doc types have reason lists (epf, electricity_bill, water_bill, school_leaving_cert; REASONS at lines 17-46). `is_optional` needs `'optional': True` in DOC_SPECS (check2_queries.py:125-140). `decline` refuses anything else with `reason_not_allowed`.
- View: views/resolution.py:111-120 (POST with `reason`). Decline stores `declined_reason` / `declined_note` in `params`, status resolved, resolved_by student. The sync never re-opens it (check2_queries.py:531).
- Web: `DeclineOptional` (W/components/action-centre; ActionCard.tsx:113, 252-259) with the decline-reasons i18n.
- So no slip, IC, income-letter or STR ask can be declined today.
- What it takes (this is already roadmap Sprint 1b): drop the `optional` gate for every check2 doc ask; add a general reason list (do not have / cannot get now / choose not to give / other+note) plus per-type lists for slip, IC, letter; mark each spec with a tier; show "Student declined: reason" on the reviewer's Outstanding panel; check that no gate counts an open or declined ask. Size ~15-20 files. For a per-member ask nothing extra is needed, because the item already carries the member in `params`.
- One new wrinkle: if a decline closes an IC ask, the gap still fires (member has slip, no IC). The sync must keep it closed (is_declined) and the coach must not nag.

## D. The keyed-member problem

- Roles are five fixed keys (relationships.py:278; documents.py:81-83; family.py:WORKING_MEMBER_ROLES). Ticks are a list of those keys.
- Two working sisters share the (doc, sister) slot. A second sister's IC replaces the first's. Her slip replaces the first's. The roster entries carry no name (applications.py:720-723), so even the cards cannot say "which sister".
- Check 2 reads only the first entry of a role (gaps.py), so it never even asks for the second one.
- Smallest honest answer for point 1: "full documentation for every working MEMBER KEY" is deliverable now; "every working PERSON" is not. Say so in the build brief. Cases with two working siblings of the same sex lose or never ask for one person's documents. The fix (person keys) is the roster Option 2 and income-roadmap Sprint 6 plus 12 (names, a new member code). Do not start it here.
- An honest interim: when the roster holds 2 or more working entries of one role, ask the combined documents for the role and add a clarify "you listed two working sisters; we can hold one set of papers; please tell us about the other" (words, no upload). This keeps the reviewer informed without a keyed rework. Count it with SQL 5.

## E. Design advice for points 1-4

Common rules for both options:
- Check 1 is unchanged and keeps blocking. Everything here is Check 2.
- Tiers (owner, 28 Nov): IC = Important (identity, matches the slip); slip, EPF, letter = Important when it is the only proof, otherwise Useful (EPF after a slip is Useful). Nothing here is Required, because the gate waives other members once one cluster is complete (blockers.py:165-175).
- Info vs alert: the explanation "why we ask for her IC" goes in the (i) InfoTip. A yellow box is used only for an alert (a returned or unreadable document, or a name mismatch). A normal ask is a plain card, no yellow.
- Every ask here gets "I don't have this" plus reason (roadmap Sprint 1b). Prerequisite for both options.
- "Working" for Check 2 = the union of ticked members and roster-earning members (one function, used by the gate soft list, the chase list and the coach). Without this, point 1 stays split between two definitions.

### Option 1 (small, recommended first): one card per document, per member, with a smart package for income. About 8-10 files, 1-2 sprints.

What the student sees (Action Centre):
- If the member has some papers: only the missing one is asked.
  - Slip present, no IC: one card "Add <her> MyKad" (parent_ic, tagged). An (i) says why.
  - IC present, no slip, no EPF, no letter: ONE card "Show <her> income, any one way" with three small upload buttons (slip, EPF statement, letter) and one "I don't have this" button. This is the owner's package (point 3). Uploading any one closes the card. The three buttons upload into their own slots (salary_slip, epf, income_support_doc), so nothing is replaced by a wrong file.
  - Slip present: no income card; the existing optional EPF card (Useful, folded) stays.
  - Letter present and read: no further request (point 3). The letter needs a declared amount to count (income_shown.py); if there is none, the existing `informal_income_detail` clarify (words) asks for it, which keeps the code's own rule.
- If nothing at all is on file for the member (point 4): one card "<Her> papers": IC upload plus the same three-way income package, each part with "I don't have this" and a reason. It is one card per person, not one per document, so the list does not grow with the number of members.
- Wrong-slot trap closed: the card owns the IC slot, so the coach never needs to tell the student to put an IC into a slip card (coach `income_ic_needed` is demoted to a plain link to the IC part of the same card).

Server changes:
1. New system ask `<m>_ic_missing` (doc_type parent_ic, member tag), raised in `_gap_sets` for every working member (union definition) with no live IC for that member and with at least one income doc or an earning occupation. Mirror `_STR_IC_CODE` (check2_queries.py:159-160) and `_MEMBER_PROOF_CODE`. Auto-resolves when the IC lands.
2. Rework the proof ask into a package ask: keep the codes `<m>_income_proof_missing`, but let the card accept doc_type salary_slip, epf or income_support_doc. Add to the item params `accepts: ['salary_slip','epf','income_support_doc']`. Clearing already works on any income shown (`income_shown`).
3. Raise the proof ask for informal members too when NOTHING is shown, but as the package (letter first, with the declared-amount clarify). This replaces today's clarify-only path for them (check2_queries.py:356-372); keep `informal_income_detail` for the amount.
4. Fix `income_proof_needed` (advice.py:73-74) to read `income_shown`, so the coach agrees with the gate.
5. Decline: per-type reasons for slip, IC, letter; `is_optional` becomes "any check2 doc ask" (Sprint 1b).
6. Guard: refuse (or flag as wrong_doc, not supersede) an upload whose read says it is an IC when it went to the slip slot. Smaller than a full guard: keep the old file as a live row until the new one reads OK. Needs care (documents slot code).

Data changes: none for the asks. No migration. `MODEL_VERSION` bump only if doc recognition changes (it does not, unless guard 6 reads content).

Removed or merged: `income_ic_needed` coach text stops claiming "required"; the separate `<m>_income_proof_missing` plus `declared_income_evidence_missing` merge into the package card for a named member (the household-level letter ask stays for untagged letters).

Risks: eligibility/money-adjacent (what is "shown", what is asked, what a decline does), so adversarial review before the push and the owner's phone check on a case with a slip but no IC, and on a case with nothing. The coach and the gate must say the same thing. One ask per person grows the list; the "needed" and "optional" grouping from roadmap Sprint 2 should land first or together.

Limits: member keys only (D). The first roster entry per role only.

### Option 2 (fuller): a per-person "papers" card driven by the roster, person keys. About 25-35 files, 3-4 sprints. Do only after Option 1 and roadmap Sprints 6, 11, 12.

What the student sees: the same one-card-per-person, but the cards come from the roster, one per working person (two sisters = two cards, each named, e.g. "Sister 1: <name>"). The card shows a small checklist (IC, income in any one way) with ticks as papers arrive, the (i) tips, and per-line "I don't have this".

Server changes:
- A person key (e.g. `sister_2`) in `household_member` (max length 10, so `sister_2` fits) and a name field in `other_family_members` (roadmap Sprint 6); a new `relative` code (Sprint 12).
- `income_working_members` becomes per-person; `working_members`, the gate, the chase list, `income_shown`, `_cluster_docs`, and the coach all read person keys. `HOUSEHOLD_MEMBER_CHOICES` is a state-only migration.
- The data model for the cards needs a migration for the roster (additive JSON) and probably a backfill job to map old role-keyed documents to person 1.
- One definition of "working" for gate, chase, coach.

Risks: this reaches the verdict, the gate and identity (Opus build, adversarial review at each step, phone check). It overlaps almost entirely with roadmap Sprints 6, 11, 12 and roster Option 2, so it should be those sprints, not a separate one.

### Recommendation
Option 1, built after roadmap Sprint 1b (decline everywhere) and Sprint 2 (tiers), so the new cards arrive with the decline button and the Important/Useful grouping already in place. In the brief, state plainly that point 1 is delivered "per role key", with the two-same-role case flagged by a clarify (D) until the keyed rework. Owner rulings to ask first (three): (1) does a letter alone count for an informal member, or must an amount be declared too (today: both)? (2) is a member who is skipped at the gate (another earner complete) still chased for an IC in Check 2? (Recommended: yes, as Important, with decline.) (3) should an STR-household member still get the slip/IC package (today's rule, owner 2026-07-16: yes)? The audit's idea that a genuine STR household needs no further income asks conflicts with that ruling; confirm.

### Overlap with the approved family list build (roster Option 1)
Roster Option 1 adds "living at home" (i) tips, a split college stepper and the "Your story" mismatch alert. It does not touch documents, Check 2 or the member keys, so there is no code conflict. Two touch points: (a) `earning_members` / `_roster_occupations` (family.py) should be the single union definition; do the change there once. (b) The "Your story" mismatch alert and the new (i) tips use the same alert-vs-info rule; follow it here. Roadmap overlap: Sprint 1b (decline) is a prerequisite; Sprint 2 (tiers) is a prerequisite or companion; Sprint 3 ("join the double asks") merges the same slip+EPF asks that Option 1 changes, so merge those two sprints' work; Sprints 6, 11, 12 are Option 2.

## F. Read-only SQL (counts only; Postgres)

Tables: `scholarship_applications` (a), `applicant_documents` (d: columns application_id, doc_type, household_member, superseded_at; live = `superseded_at IS NULL`), `resolution_items` (r: application_id, source, code, kind, doc_type, status, params). Submitted = `profile_completed_at IS NOT NULL`. Confirm column names with `\d` first. NON_EARNING = homemaker, retired, unemployed, unable, deceased, no_contact (family.py:87).

```sql
-- 0. Base: submitted applications, by route
select income_route, count(*) from scholarship_applications
where profile_completed_at is not null group by 1;

-- 1. Roster-working parent with no live IC of their own (tagged)
select m.member, count(*) from (
  select a.id, 'father' as member from scholarship_applications a
   where a.profile_completed_at is not null and coalesce(a.father_occupation,'') <> ''
     and a.father_occupation not in ('homemaker','retired','unemployed','unable','deceased','no_contact')
  union all
  select a.id, 'mother' from scholarship_applications a
   where a.profile_completed_at is not null and coalesce(a.mother_occupation,'') <> ''
     and a.mother_occupation not in ('homemaker','retired','unemployed','unable','deceased','no_contact')
) m
where not exists (select 1 from applicant_documents d where d.application_id = m.id
   and d.doc_type = 'parent_ic' and d.household_member = m.member and d.superseded_at is null)
group by 1;

-- 2. Same for roster working guardian / brother / sister (first entry per role is what Check 2 reads)
select t.role, count(*) from (
  select a.id, e->>'role' as role
  from scholarship_applications a,
       jsonb_array_elements(case when jsonb_typeof(a.other_family_members::jsonb) = 'array'
                                 then a.other_family_members::jsonb else '[]'::jsonb end) e
  where a.profile_completed_at is not null
    and e->>'role' in ('guardian','brother','sister')
    and coalesce(e->>'occupation','') <> ''
    and e->>'occupation' not in ('homemaker','retired','unemployed','unable','deceased','no_contact')
  group by a.id, e->>'role'
) t
where not exists (select 1 from applicant_documents d where d.application_id = t.id
   and d.doc_type = 'parent_ic' and d.household_member = t.role and d.superseded_at is null)
group by 1;

-- 3. Ticked members (salary route) with no live IC
select m.member, count(*) from scholarship_applications a,
  jsonb_array_elements_text(case when jsonb_typeof(a.income_working_members::jsonb) = 'array'
                                 then a.income_working_members::jsonb else '[]'::jsonb end) as m(member)
where a.profile_completed_at is not null and a.income_route = 'salary'
  and not exists (select 1 from applicant_documents d where d.application_id = a.id
     and d.doc_type = 'parent_ic' and d.household_member = m.member and d.superseded_at is null)
group by 1;

-- 4. Ticked members with NO income paper of any kind (no slip, EPF or letter, tagged or blank-tagged letter)
select m.member, count(*) from scholarship_applications a,
  jsonb_array_elements_text(case when jsonb_typeof(a.income_working_members::jsonb) = 'array'
                                 then a.income_working_members::jsonb else '[]'::jsonb end) as m(member)
where a.profile_completed_at is not null and a.income_route = 'salary'
  and not exists (select 1 from applicant_documents d where d.application_id = a.id and d.superseded_at is null
     and d.doc_type in ('salary_slip','epf','income_support_doc') and d.household_member in (m.member, ''))
group by 1;

-- 4b. Ticked members with a slip but no EPF (the optional EPF ask population)
select m.member, count(*) from scholarship_applications a,
  jsonb_array_elements_text(case when jsonb_typeof(a.income_working_members::jsonb) = 'array'
                                 then a.income_working_members::jsonb else '[]'::jsonb end) as m(member)
where a.profile_completed_at is not null and a.income_route = 'salary'
  and exists (select 1 from applicant_documents d where d.application_id = a.id and d.superseded_at is null
     and d.doc_type = 'salary_slip' and d.household_member = m.member)
  and not exists (select 1 from applicant_documents d where d.application_id = a.id and d.superseded_at is null
     and d.doc_type = 'epf' and d.household_member in (m.member, ''))
group by 1;

-- 5. The keyed-member loss: roster entries of one role that are working, 2 or more per application
select t.role, count(*) from (
  select a.id, e->>'role' as role, count(*) as n
  from scholarship_applications a,
       jsonb_array_elements(case when jsonb_typeof(a.other_family_members::jsonb) = 'array'
                                 then a.other_family_members::jsonb else '[]'::jsonb end) e
  where a.profile_completed_at is not null and e->>'role' in ('guardian','brother','sister')
    and coalesce(e->>'occupation','') <> ''
    and e->>'occupation' not in ('homemaker','retired','unemployed','unable','deceased','no_contact')
  group by 1, 2
) t where t.n >= 2 group by 1;

-- 6. Open income asks now, by code (per-member proof, EPF, IC-for-STR)
select r.code, count(*) from resolution_items r
where r.source = 'check2' and r.kind = 'doc' and r.status = 'open'
  and (r.code like '%\_income\_proof\_missing' or r.code like '%\_epf\_missing'
       or r.code like '%\_ic\_for\_str\_%' or r.code = 'declared_income_evidence_missing')
group by 1 order by 2 desc;

-- 7. The wrong-slot trap: live slip rows with an IC read? (counts only; field name may differ, check `vision_fields` keys first)
select count(*) from applicant_documents d
where d.doc_type = 'salary_slip' and d.superseded_at is null
  and d.household_member in ('guardian','brother','sister')
  and exists (select 1 from applicant_documents s where s.application_id = d.application_id
     and s.doc_type = 'salary_slip' and s.household_member = d.household_member and s.superseded_at is not null);
-- (the last line counts slots whose slip was once replaced: a rough upper bound on supersede losses)
```

How to read: SQL 1 to 3 give the size of "member with no IC" (the size of the new IC ask). SQL 4 is the size of the "nothing at all" package (point 4). SQL 4b is the EPF-optional population (point 3). SQL 5 sizes the keyed-member loss. SQL 6 shows today's open load. Compare 3 against 2 and 1: the gap between roster-working and ticked members is the size of the "two definitions" problem.

## Split plan (stopped well under 120k)
1. Owner rulings (3 questions above) and the tier table (roadmap Sprint 2 draft). No code.
2. Run SQL 1-6 (Haiku, SELECT only) to size; decide if Option 1 is worth its size.
3. Prerequisite sprints: roadmap 1b (decline everywhere), then 2 (tiers).
4. Option 1 build in two phases: (a) `<m>_ic_missing` ask + coach fix + union "working" definition; (b) package card + informal path + wrong-slot guard. Opus build (money/eligibility), fresh Sonnet adversarial review, phone check on two cases.
5. Option 2 stays with roadmap Sprints 6, 11, 12.
