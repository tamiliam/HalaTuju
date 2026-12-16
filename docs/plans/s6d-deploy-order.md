# S6d deploy order: the Mentor switch

ACCESS-BY-SWITCHES S6d (9 Dec 2026; owner ruling Q6, closes TD-919). Brief:
`docs/plans/2026-12-06-s6-membership-brief.md` (Mentor switches, D4, the S6d phone check). Sits beside
`docs/plans/archive/s6c-deploy-order.md`, which must be live first. The data step is the D4 command
`store_mentor_switches` (`apps/scholarship/management/commands/store_mentor_switches.py`).

## D4 at a glance: ONLY on the owner's own yes, given at run time

A yes for the publish is not a yes for D4. Run it after the S6d publish, on the `release-decisions` job (full
steps, probes and what it writes: step 4 below).

1. Dry run first (read-only, the default; it prints `mentor_logins=N staff_mentors=N stored=N to_write=N`):

   ```
   gcloud run jobs execute release-decisions --region asia-southeast1 --wait --account tamiliam@gmail.com \
     --project gen-lang-client-0871147736 --args=manage.py,store_mentor_switches
   ```

2. Apply, with each number copied from the dry run's totals line (it writes nothing and fails if any differs):

   ```
   gcloud run jobs execute release-decisions --region asia-southeast1 --wait --account tamiliam@gmail.com \
     --project gen-lang-client-0871147736 \
     --args=manage.py,store_mentor_switches,--apply,--expect-mentor-logins,N,--expect-staff-mentors,N,--expect-stored,0
   ```

## The rule in one line

A mentor now has ONE switch, ON by default: **"Mentor assigned students"** (`mentor.assigned`; part 3b, owner
ruling 10 Dec 2026, replacing part 1's two switches `mentor.log` and `mentor.notes`). It is the reviewer's
"Review assigned students" for mentors: "Meet and support the scholars assigned to them: open their files, log
meetings and concerns, add activity notes." Switched OFF, the mentor is treated exactly like a reviewer whose
`review` is off: they cannot be given new scholars, and every mentor door for the scholars they hold refuses (My
students list and page, file reads, meetings, concerns, activity notes). The switch only ever takes away: it is
asked on top of a current assignment, so holding the key without an assignment grants nothing. Nobody's access
changes when S6d is published, while D4 runs, or after D4, until someone deliberately switches a mentor off.

A second key, **"Super mentor"** (`mentor.super`; part 3c, owner ruling 10 Dec 2026), sits after it and is
OFF by default. It is the mentor's equivalent of the reviewer's `qc`. It is **not active yet**: it grants no power
anywhere (no scope, door, list filter or escalation code reads it; the powers come in S6e / S6f). Only the
Mentors editor, the Changes history and the access matrices read it.

## Part 3b: the reviewer mirror (owner, 10 Dec 2026: "mentoring similar to reviewing; consistency is key")

What happens to a reviewer today, and what the mentor now does:

| Reviewer (`review`) | Mentor (`mentor.assigned`) |
|---|---|
| Taking `review` from someone with open cases is REFUSED 409 `has_open_cases` (`open_cases=n`), on a dry run and a save (`staff_permissions_admin._refuse_stranding`); the Permissions tab shows the refusal and Save is disabled; the cases are never moved | Switching it OFF for a mentor with current scholars is REFUSED 409 `has_scholars` (`affected_scholars=n` and `scholars_now=n`), on a dry run and a save (`mentor_switches_admin._refuse_mentor_stranding`); the assignments are never moved. Hand the scholars to another mentor first. Switching ON is never refused |
| The message names the person and the count ("<name> has N open case(s) assigned … hand the cases to someone else first"), never a student | The same shape ("<name> has N current scholar(s) assigned … hand the scholars to another mentor first"), never a scholar |
| Doors: no `review` answers 403 "Your admin role cannot perform this action." before any lookup (`_deny_role`) | Doors: 403 with the same sentence before any lookup, a real file and a made-up one alike (`mentor_desk.mentor_of` returns None) |
| Assign: a person who may not review is refused 400 `not_reviewer` (`services/assignment.py`, on the locked row) | Assign: refused 400 `mentor_switched_off` on the Mentoring tab (`mentoring.refusal_for_mentor`, re-asked on the locked login row); the picker leaves them out |
| History: one `StaffPermissionChange` row, kind `edit`, through `staff_permissions_admin.record` | The same writer, kind `edit`; before / after hold the Mentor key |
| Who may change: `_refuse_target` (an org admin's, a super's or a referral partner's set is fixed: 400 `not_editable`) | A mentor-only login: the Mentors door's own rule; someone also on Admins or Reviewers: `_refuse_target` as well (400 `not_editable`) |
| An admin with `see_all` / Manage scholar files keeps reading every case | An admin who also mentors keeps every Mentoring-tab power (`scholars_scope` reads `holds_scholars_key` first) |

**Deviations from the reviewer** (one line each):
- The 409 carries `affected_scholars` (the brief's name) beside `scholars_now` (the name the Remove / Revoke `has_scholars` refusal already uses, as `open_cases` is shared on the reviewer side).
- The mentor plan (200) carries `affected_scholars`; the reviewer plan carries no count. Because a switch-off with scholars is refused, it is always 0 on a 200.
- The assign refusal has its own code (`mentor_switched_off`) where the reviewer's folds into `not_reviewer`; the reviewer side also says which fact when it can (`reviewer_paused`).
- History rows hold only the Mentor key (before / after), not the person's whole set: the Mentors door changes only that part (part 3's design).
- Who may change, for a fellow organisation admin: the Mentors door answers 400 `not_editable`; the Team editor's own door answers 404 first (its own fence, `staff_fence`). The rule underneath is the same (`_refuse_target`).
- The web words `has_scholars` from en/ms/ta strings (`admin.mentors.switches.error.has_scholars.{one,many,some}`); the reviewer's Permissions tab shows the server's English sentence. The UI is part 4.
- The menu still shows My students to a mentor switched off (`/me`'s `mentoring` flag reads Mentors membership): part 4.

## Part 3c: the Super mentor key (owner, 10 Dec 2026; switch only, no powers yet)

- **Key** `mentor.super`, in `staff_permissions.MENTOR_KEYS` after `mentor.assigned`. Label "Super mentor"; hint
  "See the mentoring of every scholar in the organisation, and review and act on what mentors escalate. Off by
  default."; tag "Not active yet" with the line "It does nothing yet: it starts working when this feature is
  built." (en/ms/ta under `admin.mentors.switches`; ta not marked reviewed).
- **Read rule:** no marker means OFF (`MENTOR_DEFAULT_ON` is `mentor.assigned` alone); with the marker it reads
  what is stored. The opposite of `mentor.assigned`, where no marker means ON.
- **Not active yet flag:** the box on `GET admin/mentors/<id>/` carries `inactive: ["mentor.super"]`
  (`staff_permissions.MENTOR_INACTIVE`), so the web can mark it "Not active yet". The UI is part 4.
- **Switching it off is never blocked.** The `has_scholars` block and `affected_scholars` stay tied to
  `mentor.assigned` only. The same refusals otherwise, and the same `not_stored` fail-closed rule.
- **It never moves another key**, and a NULL row stays NULL only for the defaults (assigned on, super off).
- **Grants nothing (tested):** with it on, another mentor's scholar still answers 404 on every mentor door and
  stays out of My students and the Scholars list; with `mentor.assigned` off and super on, every door still
  answers 403.
- **A note for part 4:** a full-set PATCH from a client that sends only `mentor.assigned` stores super OFF (every
  key not sent is stored off). No client sends that today; the part 4 editor must send both keys.

**Deviations from the reviewer, part 3c** (one line each):
- `qc` implies `see_all`; `mentor.super` implies nothing (it is outside `IMPLIES` and every catalogue).
- `qc` is live; `mentor.super` is not active yet and grants no power (the powers come in S6e / S6f).
- Reviewer keys come from the preset; `mentor.super` is OFF by default (no marker reads off), unlike `mentor.assigned`.
- Taking `qc` away can be refused by its own separation rules; switching `mentor.super` off is never refused.
- `qc` sits in the reviewer's box on the Team editor's Permissions tab; `mentor.super` lives on the Mentors door only.
- The box serves an `inactive` list; the reviewer's box has no such flag.

## Part 4: deviations from the reviewer

One line each: what differs and why.
- The red refusal box sits in the sticky save bar (where the reviewer's own refusal box sits), not under the switches as in the approved picture: one place for a refusal on both tabs.
- The refusal is worded from en/ms/ta strings with the server's count (`admin.mentors.switches.error.*`); the reviewer shows the server's English sentence. The mentor tab is translated in full.
- Super mentor carries the "Not active yet" tag and an extra line, read from the box's `inactive` list; no reviewer key is inactive.
- A mentor-only login also gets the Add-to-table section under the box (D8): a reviewer is already on a table, a mentor-only login may not be.
- When `may_change` is false (own row, a fellow organisation admin) the tab shows fixed text, disabled switches and no save bar, the reviewer tab's fixed state.
- A revoked mentor, or one with no box, shows `admin.mentors.switches.none`; the reviewer tab shows a restore-first message. A mentor-worded restore-first line needs new strings in three locales and a revoked / stopped split, so it was left out of S6d.
- The /me `mentoring` flag still follows `mentors_now`, not the switch, so a switched-off mentor still sees "My students" in the menu (every door there refuses). Not fixable in S6d: it lives in `AdminRoleView`, which is off-limits. Moves to S6e (My students is merged into Scholars there).
- The Changes card shows only rows that moved a Mentor switch, and only to callers who may change the box (`may_change`); the Team editor shows every row to its editors. Round 3: the Mentors page must not show a person's other permission changes.

Fixed in round 3 to match the reviewer (no longer a deviation): a view-only reader (an `admin` label without `invitations.edit`) is served no box (`switches` null, `history` []) and sees the reviewer page's "not allowed" line, as the reviewer tab answers them 403.

## Where the switches live, and why old images stay safe

- **No migration.** No schema change. The switches are stored in the person's existing
  `PartnerAdmin.permissions` list (`partner_admins.permissions`, jsonb), as up to three entries:
  - `mentor.assigned`: the switch, when ON (part 3b; part 1's `mentor.log` / `mentor.notes` are gone and were
    never stored live: D4 has not run);
  - `mentor.super`: the Super mentor switch, when ON (part 3c; not active yet);
  - `mentor.stored`: the marker that this row's switches are stored.
- **The read rule** (`staff_permissions.mentor_switches_on_record`, the one reader): no marker (a NULL row, a
  list without `mentor.stored`, a row never touched since before D4, a later joiner) reads `mentor.assigned` ON, which is what
  every mentor could do before S6d, and `mentor.super` OFF (part 3c). With the marker, a missing key is OFF and stays off. So "switched off" is
  never mistaken for "not stored yet".
- **Old images stay safe.** The S6c image never reads these entries. The `mentor.*` keys sit outside every
  catalogue (`CATALOGUE_V2`, `V2_KEYS`, the old keys), and the readers drop what they do not know, so a row D4
  has written means nothing different to an older image. A rollback after D4 therefore needs no data step.
- **What moves the Mentor part.** Only joining or leaving Mentors (it is cleared, so a person on Mentors starts
  on) and the one Mentors door (below). A team-table Add or Remove on Admins or Reviewers, a relabel
  (`change_role`) and a page-permission save all carry it across unchanged.
- **ONE door changes every mentor's switch (S6d part 3).** The Mentors door, for a mentor-only login AND a
  mentor also on Admins or Reviewers alike; it calls the one write helper (`mentor_switches_admin.change_mentor_switches`, moved
  out of `staff_permissions_admin` in part 3b; its only caller).
  - Read: `GET admin/mentors/<id>/` serves `switches` (`{keys, held, inactive, may_change}`; null only for a mentor with
    no live login or no longer on Mentors) and `history` (the Changes card: the Team editor's own
    `_permission_history` rows, same shape; `[]` when `switches` is null; a super's address never reaches an
    organisation viewer).
  - Write: `PATCH admin/mentors/<id>/switches/` with `{"mentor_switches": [keys ON], "dry_run": false}`;
    answers `{id, admin_id, dry_run, changed, mentor_switches, affected_scholars}`.
  - Who: a super, or the org admin of the mentor's own organisation, holding the invitations power; not
    manageable answers 404, no power 403.
  - Refusals: `own_permissions` (403, a mentor never changes their own), `not_active`, `not_a_mentor`,
    `unknown_permission`, `bad_request`, `not_editable` (400, part 3b: someone also on Admins or Reviewers passes
    the Team editor's `_refuse_target`), `not_stored` and `has_scholars` (409), `not_found` (404), and the org
    fence.
    There is no `staff_mentor` refusal any more.
  - The Team page's Permissions tab (`admin/admins/<id>/permissions/`) has NO Mentor box: its GET serves no
    `mentor` field and its PATCH treats `mentor_switches` like any other unknown field (ignored beside
    `permissions`; alone it is `bad_request`).
- **409 `not_stored` (review round 2), a dry run too.** A STAFF row whose keys are NULL (its full
  preset: an org admin's NULL brings Organisation admin powers and every page key) or not a list stores no
  Mentor switch, as D4 refuses one; saving it on (no change) is not refused. A mentor login's NULL is normal
  and stores the Mentor part alone. The one write value (`staff_permissions.stored_with_switches`, both doors
  and D4) also fails closed if any key outside the Mentor part would move.
- **D4 and the one door cover the same rows (S6d part 3 check).** D4 takes every current mentor
  (`_member_rows` filtered by `mentors_now`): mentor logins and staff mentors. The door serves exactly the
  people on Mentors with a live login. Both write `stored_with_switches(admin, keys)`, so a row D4 stores is
  the row the door would store with the switch on. The switch is enforced for mentors also on Admins or Reviewers too: every
  mentor door asks `mentor_desk.mentor_of`, which reads `mentor_assigned_on` with no role check. An admin
  who holds "Manage scholar files" reads and writes through the Mentoring tab as an admin, which the switch never
  touches (by design, as `see_all` keeps an admin reading cases).
- **A mentor-only login** leaving Mentors (Deactivate, Revoke) clears its switches; Reactivate and a re-invite
  read the switch on (the same clear as for a mentor also on Admins or Reviewers, `staff_mentor._clear_switches`).

## The order

S6d adds NO migration. Every probe below is read-only (`BEGIN READ ONLY ... COMMIT;`), counts only, from a
scratchpad script. Never `set_session(readonly=True)` through the pooler.

0. **Preconditions.** S6c is live. The S6d land branch is named by the lead (the branch that carries
   `access-s6d` and its web part together).
1. **Read-only probes, BEFORE the publish** (plain SQL; no image needed). The lead re-runs them right before the
   publish.
   - (a) and (b) are the counts D4 will report (its dry run in step 4 must agree). The S6 brief counted 7 active
     mentor records with a login; the lead expects 3 of them to be mentor logins. Read the split here, never
     assume it.
   - (c) must be **0**: D4 refuses the whole run on a staff mentor whose keys are NULL or not a list.
   - (d) must be **0** before the publish (nobody holds the marker yet).

```sql
-- (a) current mentor LOGINS (role mentor): active, signed in, not archived, never a super, mentor not deactivated
BEGIN READ ONLY;
SELECT count(*) AS mentor_logins
  FROM partner_admins pa
  JOIN mentors m ON m.id = pa.mentor_id
 WHERE pa.role = 'mentor'
   AND pa.is_active
   AND pa.first_seen_at IS NOT NULL
   AND pa.archived_at IS NULL
   AND m.deactivated_at IS NULL;
COMMIT;

-- (b) current STAFF mentors (any other label, on Mentors): same rule, never a super
BEGIN READ ONLY;
SELECT count(*) AS staff_mentors
  FROM partner_admins pa
  JOIN mentors m ON m.id = pa.mentor_id
 WHERE pa.role NOT IN ('mentor', 'super')
   AND pa.is_active
   AND pa.first_seen_at IS NOT NULL
   AND pa.archived_at IS NULL
   AND m.deactivated_at IS NULL;
COMMIT;

-- (c) staff mentors D4 would REFUSE: NULL keys, or keys that are not a list. Must be 0.
BEGIN READ ONLY;
SELECT count(*) AS would_refuse
  FROM partner_admins pa
  JOIN mentors m ON m.id = pa.mentor_id
 WHERE pa.role NOT IN ('mentor', 'super')
   AND pa.is_active
   AND pa.first_seen_at IS NOT NULL
   AND pa.archived_at IS NULL
   AND m.deactivated_at IS NULL
   AND (pa.permissions IS NULL OR jsonb_typeof(pa.permissions) <> 'array');
COMMIT;

-- (d) rows already holding the marker (D4's --expect-stored). Must be 0 before the publish.
BEGIN READ ONLY;
SELECT count(*) AS stored
  FROM partner_admins
 WHERE jsonb_typeof(permissions) = 'array'
   AND permissions @> '["mentor.stored"]'::jsonb;
COMMIT;
```

   The dry run in step 4 is the authority on what D4 will do.
2. **Publish the S6d services** (api and web, one push to `live`, on the owner's yes). The api build's own
   `SyncReleaseJob` step moves the `release-decisions` job to the S6d image after `Deploy`. Nothing has to run on
   the image before the services. Between the publish and D4 every mentor reads the switch on (no marker), so
   nobody changes.
3. **Owner phone checks** (after the publish, before D4):
   - A mentor also on Admins or Reviewers and a mentor-only login alike: the Mentors page shows one switch, "Mentor assigned
     students", on, on the mentor's Permissions tab (part 4).
   - For a mentor holding a scholar, switching it off is refused ("hand the scholars to another mentor first").
   - For a mentor with no current scholar, switching it off works; their My students page then refuses (the menu
     link stays until S6e) and they cannot be picked on a scholar's Mentoring tab.
   - Switch it back on and everything works again.
4. **D4 on the owner's own yes, at run time, after the publish.** On the `release-decisions` job (it follows
   the api image, so after step 2 it is the S6d image).
   - **Dry run first (read-only, the default).** It prints the totals line
     `mentor_logins=N staff_mentors=N stored=N to_write=N`. Any refusal (a mentor also on Admins or Reviewers with NULL or non-list keys)
     makes the execution FAIL (non-zero exit, a dry run too), writing nothing:
     `gcloud run jobs execute release-decisions --region asia-southeast1 --wait --account tamiliam@gmail.com
     --project gen-lang-client-0871147736 --args=manage.py,store_mentor_switches`.
     Read the totals line against probes (a), (b) and (d).
   - **Apply only on the owner's yes, given at run time** (a yes for the publish is not a yes for D4), with N
     taken from the dry run:
     `--args=manage.py,store_mentor_switches,--apply,--expect-mentor-logins,3,--expect-staff-mentors,N,--expect-stored,0`
     (same command otherwise; replace each number with the dry run's). If any count differs from the plan, or
     anything moved since the plan, it writes nothing and the execution fails.
   - **What it writes:** for every current mentor whose row does not hold the marker yet, the Mentor part with
     the switch on: `mentor.stored`, `mentor.assigned` in `PartnerAdmin.permissions`, with `mentor.super` stored
     OFF (part 3c: not written). A mentor login's NULL becomes exactly those two entries; the list of a mentor also on Admins or Reviewers keeps every key it had and gets them
     appended. Nothing else: no role, no table, no membership, no page key.
   - It is one transaction: the rows are locked, the plan is made again under the lock and must be the same, and
     each row's keys, page keys, tables, switches and Custom flag are read again after its write. Any difference
     rolls it all back.
   - **A second run changes no row** (`to_write=0`; `stored` now equals the mentors written).
5. **After D4.** Re-run probe (d): it must equal the dry run's `mentor_logins + staff_mentors` (plus any already
   stored). Repeat the phone check's first line on one mentor also on Admins or Reviewers and one mentor-only login.

## If a probe is wrong

- (a) or (b) differs from the S6 brief count, or from the dry run: do not apply. Show the owner the counts; the
  dry run is the authority and the owner decides.
- (c) is not 0: do not apply. Show the owner the row ids (from a read-only id probe); D4 refuses the whole run
  until those rows hold a list.
- (d) is not 0 before the publish: stop. Something wrote the marker outside S6d; tell the lead before anything
  else.
- The apply fails (count mismatch or a moved row): nothing was written. Run the dry run again and take fresh
  counts with the owner's yes.

## Without D4 (S6d live, D4 not yet run)

Safe. D4 only writes down what is already read: a row with no marker reads `mentor.assigned` on and `mentor.super` off, exactly what every
mentor could do before S6d. The first time someone changes a mentor's switch on the Mentors door, that row gets the
marker anyway. So nobody is locked out and nobody gains anything; the owner can run D4 on a later day.
