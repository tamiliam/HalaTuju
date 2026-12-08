# S6b deploy order: only members hold keys

ACCESS-BY-SWITCHES S6b (7 Dec 2026). Brief: `docs/plans/2026-12-06-s6-membership-brief.md`. Sits beside
`docs/plans/s6a-deploy-order.md`, which must be complete first (D1 run, its read-only check at 0).

## The rule in one line

Owner, 6 Dec: Invite > Sign-in > Membership > Role. From S6b (review finding A2) a row that has never
signed in holds NO keys: `staff_permissions.resolve` (the old keys behind `has_perm` and the B40 scope)
and `staff_permissions_v2.effective_v2` (the page doors) both answer nothing unless the row is a member
(`staff_permissions.may_hold_roles`: `first_seen_at` set, not archived). A super is exempt.

So a labelled row with `first_seen_at` NULL that today reads its label's preset loses every key the
moment S6b goes live, until its first sign-in (`admin/role` runs `invitations.arrive`). A colleague who
HAS used the console but whose `first_seen_at` was never stamped (sign-ins were recorded only from
2026-08-03, commit 91d2e5c74) would be locked out. A backfill command was planned for them and removed
on 8 Dec 2026: the lead's read-only live count found 0 such rows (every console open since 3 Aug stamps
`first_seen_at` through `admin/role`), and the 2 rows made after that date are invitees who join on their
own next real sign-in. Probe (a) below is the check.

## The order

S6b adds NO migration. Every probe below is read-only (`BEGIN READ ONLY ... COMMIT;`), counts or ids
only, from a scratchpad script. Never `set_session(readonly=True)` through the pooler.

0. **Preconditions.** S6a is live; D1 (`seed_role_memberships`) has been run once, on the S6a image
   (`docs/plans/s6a-deploy-order.md`); the lead's read-only check for 0 team NULLs has passed.
   ⚠ D1 is ONCE ONLY. The "run it again" advice in `s6a-deploy-order.md` (if D1 errors) holds only on
   the S6a image, before S6b. On the S6b image `seed_role_memberships --apply` refuses whenever ANY
   `team_role_memberships` row exists (review R3); its dry run still reports.
1. **The two read-only probes below, BEFORE the publish** (plain SQL; no image needed). Since the
   backfill command was removed (8 Dec), nothing has to run on the S6b image before the services, so the
   job does NOT have to be moved first: the publish builds both services and the api build's own
   `SyncReleaseJob` step moves the `release-decisions` job to the S6b image after `Deploy`.
   - (a) The count split BY ROLE must be 0 for every role, or exactly the known open invitees (provisioned
     but never signed in, or no Supabase account at all: genuine invitees, which D2 leaves alone too). Any other row is a person who would lose their keys: stop and
     tell the owner.
   - (b) The ids of org_admin invitees whose open invitation has EXPIRED. The owner decides whether to
     cancel them before the deploy: a pre-S6b expired invitee can still sign in (the invitation's time
     limit is enforced only in the web app), and on S6b their first sign-in would make them a member with
     their label's keys.
2. **Publish the S6b services** (api and web, one push to `live`). The job follows the api image.
3. **Later: D2 `prune_never_signed_in`** (S6b-2d). S6b is safe live without it (see "Without D2" below). On its own day and only on the owner's yes, on the `release-decisions` job (it follows the api image, so after step 2 it is the S6b image;
   it needs the job's `SUPABASE_URL` / `SUPABASE_SERVICE_ROLE_KEY`). It touches only team rows (`admin`,
   `finance`, `qc`, `reviewer`, `org_admin`, `member`) with `first_seen_at` NULL; never a super, mentor,
   source or partner row. Bucket 1 (active, open invitation) becomes a bare invitee (`member`, no keys, open
   memberships closed; the invitation keeps its role, they join at sign-in). Buckets 2 (revoked, or active
   with no open invitation) and 3 (archived) are deleted as People -> Delete does: row, invitations,
   history, then the unused login after the commit.
   - **Dry run first (read-only, the default).** It prints one line per row by id (bucket, role, active,
     archived, open invitation, intended role, login plan, login used, mentor) and the totals:
     `gcloud run jobs execute release-decisions --region asia-southeast1 --wait --account tamiliam@gmail.com
     --project gen-lang-client-0871147736 --args=manage.py,prune_never_signed_in`.
     Expected: **3 updates (bucket 1), 2 deletes (1 in bucket 2, 1 in bucket 3)**, no `REFUSE(...)`, and the
     job execution SUCCEEDS (exit 0). Any refusal makes the job execution FAIL (a non-zero exit, a dry run too)
     and the log ends in `dry run: REFUSED: N row(s) ... (ids ...)`; each refused row's line names its reasons:
     a stored sign of use in any bucket (`last_seen_at`, a staff activity row such as a first sign-in or an
     accepted invitation, an accepted invitation, their own profile), mentoring a scholar now, in bucket 1
     an active mentor record (even with no scholars), and in buckets 2/3 a footprint, a group, or a login
     not proven unused (read failed, gone, another id or email, or a sign-in). A failed execution writes nothing: show the owner those ids. The S6 brief's count 4 (invitees holding a case) = 0 is
     the expected proof.
   - **Apply only on the owner's yes,** with the counts the dry run showed:
     `--args=manage.py,prune_never_signed_in,--apply,--expect-update,3,--expect-delete,2` (same command
     otherwise). If the counts differ, or any refusal holds (every check is made again under the locks), it
     writes nothing and the execution fails. One transaction; each bared invitee gets a permission-history
     row (what they held before); the AUDIT lines are logged after the commit. A login that cannot be
     removed after the commit is reported (`login=failed`: remove it by hand in Supabase Auth) and the row
     stays deleted; a login shared with a student, alias or sponsor stays (`login=kept`).
   - A second run is a no-op (0 / 0).

```sql
-- (a) never-signed-in labelled rows, by role
BEGIN READ ONLY;
SELECT role, count(*)
  FROM partner_admins
 WHERE is_active
   AND archived_at IS NULL
   AND role IN ('admin', 'finance', 'qc', 'reviewer', 'org_admin')
   AND first_seen_at IS NULL
 GROUP BY role
 ORDER BY role;
COMMIT;

-- (b) ids only: org_admin invitees whose open staff invitation has expired
BEGIN READ ONLY;
SELECT pa.id
  FROM partner_admins pa
 WHERE pa.is_active
   AND pa.archived_at IS NULL
   AND pa.role = 'org_admin'
   AND pa.first_seen_at IS NULL
   AND EXISTS (SELECT 1 FROM invitations i
                WHERE i.partner_admin_id = pa.id
                  AND i.audience = 'staff'
                  AND i.accepted_at IS NULL
                  AND i.revoked_at IS NULL
                  AND i.expires_at < now())
 ORDER BY pa.id;
COMMIT;
```

The role list is every labelled non-super role `resolve` keys: the team roles
(`staff_permissions.TEAM_ROLES`: `admin`, `finance`, `qc`, `reviewer`) and the organisation admin
(`staff_permissions.LEAD_ROLE`: `org_admin`). `partner`, `source_partner`, `mentor` and `member`
("No group") resolve to nothing whether signed in or not, so they are not counted. A revoked row
(`is_active` false) cannot sign in at all and is not counted.

## Without D2 (S6b live, D2 not yet run)

Safe. D2 only tidies. Until it runs: a never-signed-in row holds NO keys on S6b (`may_hold_roles`), so it can
do nothing; an archived row cannot hold keys either. A pending invitee (bucket 1) keeps its old label until
it signs in, then joins its invited role as on S6b. A bucket-2 row (no open invitation) that signs in becomes a
member with its label's keys (the A3c rule below), which is no more than it could do before S6b. The one
visible effect: a never-signed-in row with an OPEN membership (a dual write since S6a) may be listed on a
Team table with no keys until D2 closes it; probe (c) counts them.

```sql
-- (c) never-signed-in rows that hold an open membership, by role
BEGIN READ ONLY;
SELECT m.role, count(*)
  FROM team_role_memberships m
  JOIN partner_admins pa ON pa.id = m.partner_admin_id
 WHERE m.left_at IS NULL
   AND pa.first_seen_at IS NULL
 GROUP BY m.role
 ORDER BY m.role;
COMMIT;
```

## A3c behaviour change (tell the owner)

At first sign-in, a LABELLED row with no open staff invitation (expired, cancelled, or none) joins no
role: no `team_role_memberships` row is opened, so it sits at no table. It keeps its label, and after
sign-in it is a member, so it reads its label's keys again; but it appears on no Team table and needs a
Resend or an Add (Team -> Admins / Reviewers) from an organisation admin to join a role. This
is the first-sign-in rule, so it needs no step here.
