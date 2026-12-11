# TD-921 "Manage applications" switch, with [H] extra uploads — PLAN (no code built)

Read at commit `43ab1877a` only. API = `halatuju_api/apps`, S = `halatuju_api/apps/scholarship`,
C = `halatuju_api/apps/courses`, W = `halatuju-web/src`. Build order: AFTER Team Work's S6c (see §10).
Out of scope: the old [H] plan's section 3, "Remove keeps history". It is not part of TD-921.

---

## §1 Summary in plain words

- There is a new switch called **Manage applications**. Its key is `students.manage`.
- Whoever holds it may:
  - close an application before the award;
  - close an application after the award;
  - reopen a recorded decision, and cancel that reopen;
  - give a student extra uploads for one document ([H]).
- The old switch keeps only one power: turning down a shortlisted applicant. Its new label is **Reject applications**. The key stays `students.approve`.
- Super keeps everything. Every org admin gets the new key. A data step gives the key to everyone who holds `students.approve` today, so nobody loses close.
- My design never widens a close. Each close keeps today's write rule, and the new key is added on top. Only two things are new: reopen, and the numeric grant ([H]). Both are in bold in §3.
- [H] means a key holder may add 1 to 4 uploads to one document slot at a time, up to 8 extra per slot in total. Every grant is logged. The limits are named constants, and the owner has not yet confirmed them (§11 Q1).

---

## §2 The key

**Name: `students.manage`.**
- It lives on the same page as `students.view`, `students.edit` and `students.approve` (the Applications page), in C/staff_permissions_v2.py:60-69.
- It needs a new tier, `MANAGE = 'manage'`, added to the end of `TIERS` (C/staff_permissions_v2.py:31-32).
  - Why a new tier: `test_every_key_names_its_group_page_and_tier` requires that a key ends in `.{tier}` and that its tier is in `TIERS` (C/tests/test_permission_catalogue_v2.py:145-151).
  - No existing tier fits. "approve" is already taken by reject.
- Catalogue row: `'students.manage': (PROGRAMME, 'students', MANAGE, LEAD_ONLY)`, placed straight after `students.approve`.
  - It is lead-only, like `students.approve`. The flag is data only since M3c (C/staff_permissions_v2.py:34-38). An org admin may grant it only if they hold it (A12 `not_held`).
- Because of how the sets are built, the key falls into these on its own:
  - `GRANTABLE_V2` (:185)
  - `ORG_ADMIN_V2` (:199)
  - `ORG_ADMIN_SET` (:205)
  - `ORG_ADMIN_FULL` (:210)
  - `V2_KEYS` (:104)
- It implies `students.view` through the "higher tier implies view" rule. Check this at build, with `test_every_higher_tier_implies_its_view...`.
- It is NOT in `ADMIN_PRESET_V2` (:165). That set holds only org_read and admin_work keys.

| | en | ms | ta |
|---|---|---|---|
| New key, name | Manage applications | Urus permohonan | விண்ணப்பங்களை நிர்வகித்தல் |
| New key, desc | Close an application before or after an award, reopen a recorded decision, and let a student upload more copies of a document. | Tutup permohonan sebelum atau selepas anugerah, buka semula keputusan yang telah direkodkan, dan benarkan pelajar memuat naik lebih banyak salinan dokumen. | உதவித்தொகை வழங்குவதற்கு முன்போ பின்போ ஒரு விண்ணப்பத்தை மூடுதல், பதிவுசெய்த முடிவை மீண்டும் திறத்தல், ஒரு ஆவணத்தைக் கூடுதல் முறை பதிவேற்ற மாணவருக்கு அனுமதி அளித்தல். |
| `students.approve`, name (was "Reject or close applications") | Reject applications | Tolak permohonan | விண்ணப்பங்களை நிராகரித்தல் |
| `students.approve`, desc (was "Stop an application before an award.") | Turn down a shortlisted applicant before an award. | Tolak pemohon yang disenarai pendek sebelum anugerah diberi. | உதவித்தொகை வழங்கப்படுவதற்கு முன் தேர்வுப் பட்டியலில் உள்ள விண்ணப்பதாரரை நிராகரித்தல். |

- Message keys:
  - `admin.permLayout.approveAwards` is at W/messages/en.json:9105-9108, and at ms.json and ta.json :9105.
  - Keep the id and change only the values. This means less churn and no pinned-key test to change.
  - Add a new id `admin.permLayout.manageApplications`.
- `admin.permLayout.scholarsApprove` desc (en :9110) says "...and update or close a scholar's file". Its ms and ta also say "close" (tutup / மூடுதல்). Drop "or close" in all three, because a post-award close now also needs Manage applications.
- Tamil: the sandhi was checked against tamil-style-guide.md. "ஆவணத்தைக் கூடுதல்" takes a doubled க் after the ஐ case. "மாணவருக்கு அனுமதி" takes no doubling before a vowel. The owner should still read the ms and ta texts.
- Fix the stale comment at S/views_admin/lifecycle.py:172-176. It reads "`super` or `org_admin` ONLY ... A close from awarded / active / maintenance keeps the S6 gate: anyone `_require_app_write` lets through". Replace it with the new rule.
- Also fix the docstrings that quote the old label:
  - S/views_admin/base.py:135-136 ("Reject or close applications")
  - base.py:451, :496
  - S/surface_gates.py:105
  - C/staff_tables.py:191

---

## §3 WHO GAINS / WHO LOSES

Code proof for today:
- **Close before award**
  - The view gate is `_require_app_write`, which calls `may_write_case`. At the OPEN stage it needs a B40 scope, the own org, and (`qc` or the assignee) (S/views_admin/base.py:150-156).
  - The service also needs `pre_award_allowed = may_decide` = `students.approve` (lifecycle.py:183-185, closure.py:251-252).
- **Close after award**
  - `may_write_case` at the PAST_AWARD stage requires `may_write_file` (`scholars.approve`, own org) and `reads_case` (base.py:146-147).
  - The service has no key check for a post-award close (closure.py:183-252).
  - The web offers it on the scholar file by the served `close_reasons`, with `can_write = _can_review_app` (S/views_admin/scholars.py:172-173, S/scholars.py:370-406).
- **Reopen and cancel reopen**: super only (S/views_admin/verdict.py:207-217; cancel at about :485-503).
- **Ask again**: `AdminResolutionItemActionView`, gate `_can_review_app` (S/views_admin/resolution.py:88-103). It stamps `asked_again_at`, which lets ONE more upload in (S/document_replace.py:94-116, :148).
- **Reject**: `may_decide` (S/views_admin/applications.py:459).

Roles:
- "Org admin" holds `qc` and `students.approve` (`ORG_ADMIN_KEYS` C/staff_permissions.py:110, `ORG_ADMIN_SET`). A NULL row reads the full set (C/staff_permissions_v2.py:294-302).
- "Approve holder" means a team member who holds `students.approve`.
- "File manager" means a team member who holds `scholars.approve` (0101 stored it for every View scholars holder).

| Power | Who | Today | After | Change |
|---|---|---|---|---|
| Close before award | super | yes | yes | none |
| | org admin | yes (qc + approve) | yes (qc + manage, by data step or NULL read) | none |
| | approve holder who is qc or the assignee | yes | yes (data step gives manage) | none |
| | approve holder, neither qc nor assignee | **no** (base.py:155-156) | no | none (brief assumed yes) |
| | qc / assigned reviewer without approve | no (service refuses) | no | none |
| Close after award | super | yes | yes | none |
| | org admin (holds scholars.approve, 0099) | yes | yes (+ manage) | none |
| | file manager WITHOUT approve | yes | **no** unless granted manage | LOSS (accepted by brief) |
| | qc / assigned reviewer | no (reviewer link severed at award, base.py:131-133) | no | none |
| **Reopen a decision** | super | yes | yes | none |
| | **org admin** | **no** | **yes** | **WIDENING** |
| | **approve holder (gets manage by data step)** | **no** | **yes** | **WIDENING** |
| | everyone else | no | no | none |
| **Cancel a reopen** | **org admin / approve holder** | **no** (super only) | **yes** | **WIDENING (goes with reopen; brief silent)** |
| **Grant extra uploads ([H], 1-4 per grant, up to 8 per slot)** | super | no tool (hand SQL, TD-780) | yes | new power |
| | **org admin / approve holder** | **no** | **yes** | **WIDENING (new power)** |
| Ask again (+1 upload) | super | yes | yes | none |
| | qc, assignee (open case) | yes | Q2-A: yes, but no +1 upload. Q2-B: no | LOSS (accepted by brief) |
| | file manager (past award) | yes | Q2-A: yes, no +1. Q2-B: only with manage | LOSS |
| | approve holder (case ended pre-award) | yes | Q2-A: yes, no +1. Q2-B: yes (manage) | none / LOSS of +1 |
| Officer document request (+1 upload, own slot) | case writers | yes | yes (unchanged) | none. Flag: still a +1 route outside the key |
| Reject a shortlisted applicant | approve holder, org admin, super | yes | yes | none |
| Writes on a case that ended BEFORE award (cancel decline, reporting date, re-run read...) | approve holder | yes (base.py:152-153) | Lead pick: moves to `students.manage` (data step keeps every holder) | none live. Future "Reject only" grant does not write there |

---

## §4 API changes, file by file

1. **C/staff_permissions_v2.py**
   - Add `MANAGE` and extend `TIERS` (:31-32).
   - Add the catalogue row after :69, with a comment (TD-921, owner rule).
   - The derived sets update themselves (§2).
2. **C/staff_tables.py**
   - Add a new door `'manage_applications': ('students.manage',)` next to `'decide'` (:191).
   - Change the `decide` comment to "turn down a shortlisted applicant (TD-921: reject only)".
3. **S/surface_gates.py**
   - Add `may_manage_applications(admin)`, which returns `staff_tables.opens_door(admin, 'manage_applications')`.
   - Narrow the `may_decide` docstring (:104-106) to reject only.
4. **S/views_admin/base.py**
   - `may_write_case` PRE_AWARD_END (:152-153) uses `may_manage_applications` (lead pick, §11 note). Update the docstring at :125-141.
   - `served_write_flags` (:215-229):
     - `can_close_pre_award` = `can_write and may_manage_applications(admin)`
     - add `can_reopen_decision` = `may_reopen(admin, app)`
     - add `can_grant_uploads` = `may_grant_uploads(admin, app)`
   - Add the helpers `may_reopen(admin, app)` and `may_grant_uploads(admin, app)`. Both are: super, or (`may_manage_applications` and `org_allows` and `reads_application` or `reads_case`). They are the ONE home for those rules.
5. **S/views_admin/lifecycle.py**
   - `AdminCloseApplicationView` (:164-190) keeps `_require_app_write`, which is today's write rule, unchanged.
   - Before it calls the service, it refuses with `_deny_role()` unless super or `may_manage_applications(admin)`, for EVERY stage.
   - It passes `pre_award_allowed=True` only to holders. Keep the service guard as a second wall.
   - Rewrite the stale docstring (:172-176).
6. **S/closure.py**
   - No rule change.
   - Rename nothing. `pre_award_allowed` stays a second wall for the pre-award close.
7. **S/scholars.py**
   - `controls(...)` (:370-406) gets a new arg `can_close`. `close_reasons` is non-empty only when `can_close`.
   - In S/views_admin/scholars.py:172-176, pass `can_close = writes and _can_review_app(...) and may_manage_applications(admin)`.
8. **S/views_admin/verdict.py**
   - `AdminReopenDecisionView` (:207-227) and `AdminCancelReopenView` (about :485-503): replace `has_role(admin,'super')` with `may_reopen(admin, app)`.
   - Order of checks: `_scoped_application` first (404 / 403 as today), then `may_reopen`, then `_deny_role()`.
   - The QC send-back reopen (about :430, :462) is untouched.
9. **S/views_admin/resolution.py**
   - Depends on Q2.
   - Under A: no gate change.
   - Under B: action `reopen` additionally needs `may_manage_applications`. Waive and resolve are unchanged.
10. **S/document_replace.py**: under Q2-A, `human_asks` (:94-116) stops counting the `asked_again_at` stamp. Officer requests still count. The [H] changes are in §7.
11. **S/views_admin/applications.py:459**: no change (reject stays on `may_decide`). Update the comment.
12. **Manual and help (API-served copy, if any)**: none found. The Guide and FAQ are web pages (§5).

---

## §5 Web changes, file by file (each control hidden by the SAME key or served flag the API checks)

1. **W/lib/permissionLayout.ts:76**: the applications row gets `subs: [sub('students.edit','assign'), sub('students.approve','approveAwards'), sub('students.manage','manageApplications')]`.
2. **W/lib/pageDoors.ts:48**: add `manage_applications: ['students.manage']` next to `decide`.
3. **W/app/admin/scholarship/[id]/view.tsx:149-156**:
   - read the served `can_reopen_decision` and `can_grant_uploads`;
   - `closePreAward` already comes from the served `can_close_pre_award` (the API now computes it with the new key).
4. **W/lib/decisionReopenOffer.ts:21-24**: replace the input `isSuper` with `canReopen` (served). Update `ReopenHeaderControl.tsx:15-26` and `DecisionCard.tsx:24,32,111,117,139` (the cancel-reopen button at :139-142) to pass the served flag.
5. **W/components/admin/ScholarControls.tsx**: no logic change. It already follows the served `close_reasons`, which now include the key.
6. **W/lib/closeOffer.ts:44**: the post-award branch shows with no key. The cockpit uses only the pre-award branch (PostAwardPanels.tsx:347). Make `closeOffer` take the served flag for BOTH stages, so it is never key-blind again. Update closeOfferDrift.test.ts.
7. **W/lib/cockpitTrail.ts:78-86**: `canOrgReject` stays on `decide`. No change.
8. **Ask again**: there is NO "Ask again" control in the web at 43ab1877a. OutstandingPanel.tsx:228 calls only `'waive'`, and `resolution.ts:68` is an API client only. So there is no web change for Q2.
9. **[H] grant control**: see §7. It shows only when the served `can_grant_uploads` is true.
10. **Messages** (en/ms/ta): the `approveAwards` values, the new `manageApplications`, and the `scholarsApprove` desc. Also the [H] strings (§7).
11. **Guide and FAQ** (same change, per the FAQ-currency rule):
    - W/app/.../manual faq.tsx:139-149: the close FAQ names "Reject or close applications". Now it names both switches.
    - basics-statuses.tsx:43: "(only a super-admin can do this)" becomes "(anyone holding Manage applications)".
    - faq-reviewer-later.tsx:201 and role-reviewer.tsx:310: "a super-admin can reopen" becomes "someone with Manage applications can reopen".
    - role-org-admin.tsx:551: remove reopen and cancel-reopen from "What stays with the platform". Add a short "Manage applications" section (close both stages, reopen, extra uploads).
    - role-qc.tsx:44-86: the QC send-back is unchanged. Check the wording only.
12. **Sandbox and fixtures**: W/sandbox/servedKeys.ts:12 and t5cServedPayloads.json add `students.manage` where `students.approve` is listed for org admins. W/test/renderCockpit.tsx:113-194 adds the new served flags.

---

## §6 Migrations

Free numbers at 43ab1877a:
- courses: last is `0102_angka_giliran_11_pre_u_studied_at`. 0103 is reserved by another item (lead), so **0104**.
- scholarship: last is `0220_cohort_no_default_bars`. 0221 is reserved, so **0222**.

Re-check both after S6c lands (§10).

**A. courses `0104_grant_students_manage` (DATA, follows 0101's pattern exactly):**
- What it writes:
  - Every `partner_admins` row whose `permissions` is a JSON list holding `students.approve` and not `students.manage` gets `students.manage` APPENDED.
  - This covers any role: org admin lists stored by 0098 and team rows.
  - It removes nothing.
- What it leaves alone:
  - NULL or non-list org admin rows. They read `ORG_ADMIN_V2`, which now holds the key (C/staff_permissions_v2.py:294-302). Expect a count of 0 written for them.
  - Supers.
- Each changed row gets one `staff_permission_changes` row: kind 'edit', before and after, `changed_by_role 'migration'`, empty actor.
- `plan_row(role, stored)` is pure. The constants are FROZEN in the migration (KEY, SOURCE='students.approve', the roles).
- `test_td921_migration_0104` pins them to the live code, and pins the docstring SQL to `plan_row`, as `test_s4_migration_0101` does.
- The docstring carries the hand SQL: a PRE-CHECK (counts by role and active), a DATA block with `cut` (NULL on the first run), a RE-RUN PRE-CHECK, and a POST-DEPLOY CHECK (zero rows holding approve without manage, except those touched since the cutover).
- Old image: it ignores the unknown key. `stored_v2` reads only GRANTABLE_V2 keys (:246-260), and `org_admin_v2` reads only ORG_ADMIN_V2 keys (:294-302). So the first run is invisible to it and can go straight BEFORE the publish.
- After the new image carries all traffic, re-run ONCE with `cut` = the cutover. This catches rows the old image gave `students.approve` in the gap. It skips rows touched since (0101's `touched_since`), so a holder an org admin has since switched off stays off.
- Reverse: put back only rows that still hold exactly this migration's `after`, newest audit row per target. Delete only those audit rows. ⚠ Reverse only under the OLD image. Under the new one, a list without the key loses close.
- Dependency: `('courses', '0102_...')`, or 0103 if it has landed. Re-check this.

**B. scholarship `0222_document_slot_grants` (SCHEMA, additive):**
- AddField `DocumentSlotReplaces.granted`: PositiveSmallIntegerField, default 0.
- CreateModel `DocumentSlotGrant` (table `document_slot_grants`), with these fields:
  - `application` FK CASCADE
  - `doc_type`, `household_member`, `request_code` (same types as DocumentSlotReplaces, S/models/documents.py:196-220)
  - `extra` (1-4)
  - `granted_after` (the slot's total after this grant)
  - `reason` (TextField)
  - `granted_by` FK PartnerAdmin SET_NULL
  - `granted_by_email` (snapshot)
  - `granted_at` (auto)
  - Index on (application, doc_type).
- Reverse: Django's own reverse (drop the table and the column).
- Safe under the old image: it adds a column with a default, and a new table.

**What the owner's yes covers:**
1. Running 0222 (migrate job) and the 0104 DATA block by hand, straight before the publish.
2. The publish of halatuju-api and halatuju-web.
3. The one bounded re-run of the 0104 DATA block after the cutover.
4. The POST-DEPLOY CHECK.

The lead runs the read-only PRE-CHECK first and reports counts by role only, never names.

---

## §7 [H] extra uploads

- **Constants** (S/document_replace.py, next to :50-63):
  - `GRANT_MAX_EACH = 4` ("at most 4 per grant")
  - `GRANT_MAX_TOTAL = 8` ("at most 8 extra per slot in total")
  - Both are marked "owner to confirm (TD-921 Q1)".
- **Endpoint**: `POST api/v1/admin/scholarship/applications/<int:pk>/documents/allow-more/`.
  - Body: `{doc_type, household_member, request_code, extra, reason}`.
  - New view `AdminAllowMoreUploadsView` in a new small module `S/views_admin/upload_grants.py`, so no file passes 600 lines. S/upload_read.py is already at 592.
  - Route goes in S/urls.py next to :591.
- **Gate, in this order:**
  1. Signed in. If not: 401.
  2. App exists, else 404. Cross-org gives 404 (org fence).
  3. `may_grant_uploads(admin, app)` (§4.4). If not: 403.
- **Refusals:**
  - `extra` is not a whole number 1..GRANT_MAX_EACH: 400 `bad_extra`.
  - `reason` is shorter than 10 characters: 400 `reason_required`.
  - `doc_type` is not a known type, or `household_member` is not one of the household member choices (the same check as the student's own upload door; lead ruling 2026-12-10, a per-application roster check is debt TD-NEW-td921-bad-slot-global-member-choices), or `request_code` is not one of this application's codes: 400 `bad_slot`.
  - Case in a terminal state that is not reopened (closed / withdrawn / expired / rejected after decline sent): 409 `case_closed`.
  - Documents are locked for the student at this stage (the same rule as `documents_locked_refusal`, S/views/documents.py:186): 409 `documents_locked`, since a grant would be useless.
  - `granted + extra > GRANT_MAX_TOTAL`: 409 `grant_cap_reached` with `{left: GRANT_MAX_TOTAL - granted}`.
- **Write** (one transaction):
  - seed the counter row with `_counter` (:201-216);
  - `select_for_update` it;
  - `granted += extra`;
  - insert one `DocumentSlotGrant`.
  - The answer is `{granted, extra, uploads, allowed_left}`.
- **The log** (who, when, slot, count): `DocumentSlotGrant.granted_by` / `granted_by_email`, `granted_at`, (`doc_type`, `household_member`, `request_code`), `extra` and `granted_after`, plus `reason`. It is never edited or deleted by the app. The cockpit trail can read it (S/serializers or the documents payload: `grants: [{when, by_name, extra}]`, a name only, never an email to non-supers).
- **How the limit is computed after a grant** (SlotBook, :119-198). G = the sum of `granted` over the slot's member rows (read in `__init__` with `uploads`):
  - `allowed` = `n < UPLOAD_LIMIT + G` or `asked_again` (per Q2) or `_blocker_left > 0`
  - `_blocker_left` = `HARD_LIMIT + G - n` when it blocks consent
  - `replaces_left` = `min(REPLACE_LIMIT + G, max(0, UPLOAD_LIMIT + G - n))`, then the ask and blocker fall-backs as today
  - `support_only` is unchanged in shape.
  - Ceiling per slot: `UPLOAD_LIMIT + 8` = 12 (or 16 with the pre-consent blocker).
- **What the student sees**:
  - the slot opens again, with "N uploads left" from `replaces_left`;
  - no message is sent (staff tell her);
  - fix `scholarship.actionCentre.replaceLimit` / `replaceLimitSupport` (en.json:10477-10478, ms/ta :10516-10517). Today the ms and ta values are English, and the text says "3 replaces". New en: "You have used every upload for this document. Ask your reviewer if you need to send it again." The owner checks the ms and ta.
- **Staff screen**:
  - On the cockpit document row, at its limit, a button "Allow more uploads" opens a small dialog: a number 1-4, the reason, and the "N of 8 extra used" line.
  - The trail shows each grant as "{name} allowed {n} more uploads".
  - Shown only when `can_grant_uploads`.
  - **A Stitch mockup is needed first** (owner's visual yes) before Phase 4 codes it.

---

## §8 Tests

**New (API):**
- `C/tests/test_td921_key.py`:
  - the key is in CATALOGUE_V2 with tier `manage`, lead-only, in GRANTABLE_V2 / ORG_ADMIN_V2 / ORG_ADMIN_SET / ORG_ADMIN_FULL, not in ADMIN_PRESET_V2;
  - it implies `students.view`;
  - the door `manage_applications` maps to it.
- `S/tests/test_td921_no_widening.py`, per role (super, org admin list, org admin NULL, approve+qc, approve-only, manage-only, qc, assigned reviewer, file manager, finance, other-org org admin):
  - close before award: allowed exactly where today's rule AND the key hold;
  - close after award: file manager without the key gets 403, and with it gets 200;
  - reopen and cancel-reopen: 403 for everyone without the key; 404 cross-org;
  - reject: unchanged;
  - PRE_AWARD_END writes follow the key.
- `S/tests/test_td921_migration_0104.py`: frozen constants equal live; `plan_row` cases (list with approve, already has manage, NULL org admin untouched, super untouched, non-list); audit rows; idempotent; bounded re-run skips rows touched since; the reverse puts back only untouched rows.
- `S/tests/test_upload_grants.py`:
  - extra 1..4 accepted, 0 and 5 refused;
  - total cap at 8 (4+4 ok, then +1 refused with `left: 0`);
  - SlotBook `allowed` and `replaces_left` after a grant (with and without the blocker);
  - every grant writes one log row with who, when, slot, count;
  - cross-org 404; non-holder 403; closed case 409; bad slot 400;
  - a concurrent double grant cannot pass 8 (`select_for_update`).
- Ask again, per Q2: under A, `asked_again_at` no longer lifts the limit while an officer request still does; under B, the action `reopen` gives 403 without the key, and waive and resolve are unchanged.

**New (web):**
- `W/lib/__tests__/td921Parity.test.ts`: web = API parity. `pageDoors.DOOR_KEYS.manage_applications` equals the API door (extend officerGateDrift.test.ts:149). `permissionLayout` lists `students.manage`. Reopen, cancel-reopen, close and grant controls render only from the served flags, never from `isSuper`.
- The [H] dialog test: hidden without `can_grant_uploads`, the 1-4 picker, the cap line.

**Must change (deliberate pins on today's rule; list them for the lead, never delete them):**
- C/tests/test_permission_catalogue_v2.py:160-165, the lead-only set gains `students.manage`. Also :73, :334, :610 (re-read at build).
- C/tests/test_m2b_stored_v2.py:104: `len(ORG_ADMIN_V2) == 26` becomes 27.
- S/tests/test_m3_migration_0098.py:28-43, test_m3c_migration_0099.py:31-35, test_m4a_migration_0100.py:40-47: the frozen sets now differ from the live ones. Exclude `students.manage` as a later key, the way 0099 excludes `M3C_KEYS`.
- S/tests/test_decision_reopen.py:116 (non-super 403): this is a **deliberate conflict**. It stays for non-holders, and org admin now gets 200.
- S/tests/test_a111a_cancel_reopen.py: the same.
- S/tests/access_manifest.json:
  - :1153 cancel-reopen and :1566 reopen-decision: `allow` gains `org_admin_a`, plus any access_world member holding approve;
  - the close route: `admin_a` (file manager) loses the post-award close unless it holds the key;
  - the new allow-more route.
- S/tests/access_world.py:67, :383 (`approve_only_a`): give it the key in a twin, or add `manage_only_a`. S/tests/test_access_matrix.py:420+ replays the stages.
- S/tests/test_post_award_cut.py:224-263 and test_post_award_cut_round2.py:42: the post-award close by a file manager is now 403 without the key. **Deliberate conflict: list for the lead.**
- S/tests/test_m3b_gates_nobody_changes.py:46, :66, :103, :189 and test_m3c_granting.py:165: these pin "close = students.approve". Update them to the new key.
- S/tests/test_endpoints_disbursements.py:302 (re-read).
- test_a32_views_split_pinning.py: pin the new view module.
- S/tests/test_document_replace.py: the asked-again cases, under Q2-A.
- Web: permissionLayout.test.ts:63 (`...students.edit,students.approve,students.manage`), officerGateDrift.test.ts:149, decisionReopenOffer.test.ts:40 and its drift test, closeOfferDrift.test.ts, orgReject.test.ts (unchanged, re-run), view.decisionBar.test.tsx:38, the manual.test.ts wording pins.

---

## §9 Phases (one builder each, under about 100k tokens; build after S6c; ≤2 builders at once, and never at once with any S6 work)

| # | Model | What | Files | Targeted tests | Commit subject |
|---|---|---|---|---|---|
| P1 | **Opus** | Key, door, gates, close, reopen, PRE_AWARD_END, data migration | C/staff_permissions_v2.py, C/staff_tables.py, S/surface_gates.py, S/views_admin/base.py, lifecycle.py, verdict.py, scholars.py (view), S/scholars.py, C/migrations/0104_grant_students_manage.py, the tests in §8 (API key / no-widening / migration / must-change), access_manifest.json, access_world.py | test_td921_*, test_permission_catalogue_v2, test_m2b_stored_v2, test_m3*_migration_*, test_decision_reopen, test_a111a_cancel_reopen, test_post_award_cut*, test_m3b_gates_nobody_changes, test_access_matrix | `feat: TD-921 Manage applications switch - close, reopen (API + data step 0104)` |
| P2 | Sonnet | Web for P1 | permissionLayout.ts, pageDoors.ts, view.tsx, decisionReopenOffer.ts, ReopenHeaderControl.tsx, DecisionCard.tsx, closeOffer.ts, renderCockpit.tsx, sandbox servedKeys + fixture, messages en/ms/ta, the Guide/FAQ pages in §5.11 | the web tests in §8 + manual.test.ts | `feat: TD-921 web - Manage applications switch, served reopen/close flags, Guide` |
| P3 | **Opus** | [H] API + Ask again (per Q2) | S/models/documents.py, S/migrations/0222_document_slot_grants.py, S/document_replace.py, S/views_admin/upload_grants.py (new), S/urls.py, S/views_admin/resolution.py (Q2-B only), base.py (`may_grant_uploads`, served flag), the documents payload, access manifest/world, the pin test | test_upload_grants, test_document_replace, test_access_matrix, test_a32_views_split_pinning, test_code_standards | `feat: TD-921 [H] staff may allow more uploads (logged, capped)` |
| P4 | Sonnet | [H] web, AFTER the Stitch mockup is approved | the cockpit document row + new AllowMoreDialog.tsx, lib/admin-api client, messages (allow-more keys + the replaceLimit fix) | the dialog test, parity test | `feat: TD-921 [H] web - Allow more uploads on the cockpit document row` |

- Then an **Opus adversarial review** of P1-P4. Its brief: auth, no widening beyond §3's bold rows, web = API on every control, the migration reverse, the grant cap under a race.
- Then a **fresh Sonnet diff review**. At most 3 rounds.
- Then the full suite once through `test_queue.py`.
- Every brief ends with "Stop at 120k. Commit your work. Send back a split plan."

---

## §10 After S6c: re-check before the build

- The S6c changes to C/staff_permissions.py, C/staff_permissions_v2.py and W/lib/permissionLayout.ts. These are the same files TD-921 touches. Rebase §2 and §4.1 onto the new role defaults.
- Whether S6c changes `PRESETS`, `ADMIN_PRESET_V2`, `ORG_ADMIN_KEYS` or `invite_permissions`. The new key gets its defaults ONCE, on the S6c model:
  - org admin: on;
  - every preset: off (lead-only).
- Whether S6c changes how `qc` or the assignment works in `may_write_case`. The close rule in §4.5 builds on it.
- Migration numbers: courses after 0102 or 0103, and scholarship after 0220 or 0221. Take the next free pair, and fix 0104's dependency.
- Whether S6c rewrites access_world.py or access_manifest.json. Re-derive the §8 manifest rows.
- Whether S6c already renamed any permLayout message ids.

---

## §11 Owner questions (through the lead; my pick first)

> **ANSWERED: the owner typed "921 ok" in the lead session on 6 Dec 2026 (relayed by the lead).** That accepts:
> - the three widenings in §3: reopen, cancel-reopen, and the [H] grant, for org admins and `students.approve` holders;
> - the two losses in §3;
> - **Q1 = A**: at most 4 extra uploads per grant, at most 8 per document slot, as named constants;
> - **Q2 = A**: reviewers and QC keep "Ask again", but it adds no upload. Only a logged Manage-applications grant adds an upload;
> - the lead decisions below stand.
> Still true: plan only. Build after S6c is LIVE. The [H] cockpit control needs a mockup before its build.

- **Q1 — [H] limits.**
  - (A, pick) At most **4** extra uploads per grant, and at most **8** extra per document slot in total.
  - (B) At most 2 per grant, 4 per slot.
  - Both are named constants, so a later change is one line.
- **Q2 — "Ask again" after TD-921.**
  - (A, pick) Reviewers and QC keep "Ask again" (it also asks for confirmations and explanations), but it no longer lets an extra upload in. Only a logged Manage-applications grant does that.
  - (B, the brief) "Ask again" itself needs Manage applications, so reviewers and QC lose it.
- Lead decisions (not owner questions unless the lead wants them):
  - Cancel-reopen goes with reopen (bold widening in §3).
  - Writes on a case that ended before the award move from Reject to Manage (no live change, thanks to the data step).
  - Officer document requests keep their +1 upload. This is the one remaining extra-upload route outside the key: flag it.

---

## §12 Owner phone checks after live

1. Team > a member > Permissions: "Reject applications" and "Manage applications" both show in ms, en and ta. An org admin sees both ON.
2. As an org admin: close a submitted application, then reopen a recorded decision, then cancel that reopen. Each works.
3. As a team member WITH Manage scholar files but WITHOUT Manage applications: a scholar's file shows no Close button. (Use a test account; name no one.)
4. As a QC or reviewer: no reopen control, no close control, no "Allow more uploads".
5. [H]: on a test application at its upload limit, click "Allow more uploads" and give 4 with a reason. The student page shows 4 uploads left. A second grant of 4 works. A third is refused with "no extra uploads left".
6. The Guide's Reopened status line and the org admin page name "Manage applications", not "super-admin only".

---

## §13 Trailers

- Phone-check: yes (auth change: §12).
- Migration: courses 0104_grant_students_manage (DATA, hand SQL with the owner's yes, bounded re-run after the cutover); scholarship 0222_document_slot_grants (schema, additive).
- Services: halatuju-api, halatuju-web.

---

## §14 What I could not find or check

- Live counts: how many rows hold `students.approve` today, by role, and whether any org admin row is NULL. This needs the read-only PRE-CHECK, run by the lead. So the live size of each bold widening is unknown.
- Team Work's S6 or S6c branch. I did not read it, by rule. Every line number in C/staff_permissions*.py and permissionLayout.ts must be re-read after S6c.
- Whether access_world's `admin_a` holds `scholars.approve` (decides the manifest close rows).
- The internals of `staff_permissions_admin` (`asked_set`, `not_held`, `dependency_gaps`) for a new tier. I expect it to work by construction, but have not proven it.
- Whether any web drift test pins `TIERS` or the tier order, and how the permission editor lays out a fifth tier on one page.
- The exact cockpit file that draws a document row (for P4). The old plan named W/lib/cockpitTrail.ts, but that file only shows the trail.
- `docs` mentions of S6c. The grep result was too large to read within budget.
- The exact refusal for "documents locked" at the stage a grant is made. I named the rule (S/views/documents.py:186) but did not trace each status.
