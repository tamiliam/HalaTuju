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
2026-08-03) would be locked out. The backfill stamps them first (owner Q3: any sign of use counts).

## The order

S6b adds NO migration. Every probe below is read-only (`BEGIN READ ONLY ... COMMIT;`), counts or ids
only, from a scratchpad script. Never `set_session(readonly=True)` through the pooler.

0. **Preconditions.** S6a is live; D1 (`seed_role_memberships`) has been run once, on the S6a image
   (`docs/plans/s6a-deploy-order.md`); the lead's read-only check for 0 team NULLs has passed.
   ⚠ D1 is ONCE ONLY. The "run it again" advice in `s6a-deploy-order.md` (if D1 errors) holds only on
   the S6a image, before S6b. On the S6b image `seed_role_memberships --apply` refuses whenever ANY
   `team_role_memberships` row exists (review R3); its dry run still reports.
1. **Build the S6b image. Point ONLY the `release-decisions` job at it.** The services (api, web) stay
   on the S6a image.
2. **`backfill_admin_seen`, report only, on that job** with an args override (recipe in
   `docs/deployment.md`). It lists, by id only, each row it would stamp, the invitation `arrive` would
   accept and the role it would join, and the revoked rows it leaves alone. The report judges each
   invitation at the stamp, exactly as `--apply` does (review R2). The lead reads it.
3. **`backfill_admin_seen --apply`, on the owner's yes,** on the same job image. Each stamp goes through
   `invitations.arrive` (one transaction per row; a failure writes nothing and is counted unreadable).
   Re-runnable.
4. **The two read-only probes below.**
   - (a) The count split BY ROLE must be 0 for every role, or exactly the known open invitees that the
     backfill leaves alone (provisioned but never signed in, or no Supabase account at all: genuine
     invitees, which D2 leaves alone too). Any other row is a person who would lose their keys: stop and
     tell the owner.
   - (b) The ids of org_admin invitees whose open invitation has EXPIRED. The owner decides whether to
     cancel them before the deploy: a pre-S6b expired invitee can still sign in (the invitation's time
     limit is enforced only in the web app), and on S6b their first sign-in would make them a member with
     their label's keys.
5. **Deploy the S6b services:** api; also web, if the web half rides in the same train.
6. **D2 `prune_never_signed_in`,** when it exists (S6b-2d). Not before.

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

## A3c behaviour change (tell the owner)

At first sign-in, a LABELLED row with no open staff invitation (expired, cancelled, or none) joins no
role: no `team_role_memberships` row is opened, so it sits at no table. It keeps its label, and after
sign-in it is a member, so it reads its label's keys again; but it appears on no Team table and needs a
Resend or an Add (Team -> Admins / Reviewers) from an organisation admin to join a role. The backfill
report (step 1) shows these rows as "invitation none · joins nothing".
