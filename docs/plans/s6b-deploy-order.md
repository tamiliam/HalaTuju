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

1. **`backfill_admin_seen`, report only**, through the `release-decisions` job with an args override
   (recipe in `docs/deployment.md`). It lists, by id only, each row it would stamp, its open invitation
   and the roles `arrive` would join. The lead reads it.
2. **`backfill_admin_seen --apply`**, on the owner's yes. Each stamp goes through `invitations.arrive`
   (one transaction per row; a failure writes nothing and is counted unreadable). Re-runnable.
3. **The read-only count below.** It must be 0, or exactly the known open invitees that the backfill
   leaves alone (provisioned but never signed in, or no Supabase account at all: genuine invitees).
   Any other row is a person who would lose their keys: stop and tell the owner.
4. **Then deploy S6b.**

Read-only probe only: `BEGIN READ ONLY`, counts only, from a scratchpad script. Never
`set_session(readonly=True)` through the pooler.

```sql
BEGIN READ ONLY;
SELECT count(*)
  FROM partner_admins
 WHERE is_active
   AND archived_at IS NULL
   AND role <> 'super'
   AND role IN ('admin', 'finance', 'qc', 'reviewer', 'org_admin')
   AND first_seen_at IS NULL;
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
