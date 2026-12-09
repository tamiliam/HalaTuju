# S6c deploy order: the Finance and QC labels are retired

ACCESS-BY-SWITCHES S6c (9 Dec 2026). Brief: `docs/plans/2026-12-06-s6-membership-brief.md`. Sits beside
`docs/plans/s6b-deploy-order.md`, which must be live first. The data step is the D3 command
`retire_legacy_labels` (`apps/scholarship/management/commands/retire_legacy_labels.py`).

## The rule in one line

From S6c there are no Finance or QC roles. A leftover row that still says `finance` reads as Admin, and a
leftover `qc` row reads as Reviewer (`staff_permissions.LEGACY_LABELS`, `label_of`). Each keeps exactly the
switches it already stored. What a person can do is set by their switches, never by the old label. D3 then
rewrites the leftover labels so none is left.

## The order

S6c adds ONE migration, `courses/0104_retire_finance_qc_labels`. It changes the role choices only
(`sqlmigrate` shows no SQL). If Misc P6 lands first and takes 0104, renumber this one 0105 on top of it. Every
probe below is read-only (`BEGIN READ ONLY ... COMMIT;`), counts only, from a scratchpad script. Never
`set_session(readonly=True)` through the pooler.

0. **Preconditions.** S6b is live. The S6c land branch is named by the lead (the branch that carries
   `access-s6c` and `access-s6c-web` together). The migration above is the only one.
1. **Read-only probes, BEFORE the publish** (plain SQL; no image needed).
   - (a) and (b) are the counts D3 will report (its dry run in step 4 must agree). (c) must be 0, or the owner
     decides first: D3 refuses the whole run on any such row.
   - (d) to (g) must each read **0**, and the lead re-runs all four RIGHT BEFORE the publish (S6c review
     round 1). If one is not 0, stop and show the owner the count; do not publish.

```sql
-- (a) leftover finance / qc rows, by label and active state
BEGIN READ ONLY;
SELECT role, is_active, (archived_at IS NOT NULL) AS archived, count(*)
  FROM partner_admins
 WHERE role IN ('finance', 'qc')
 GROUP BY role, is_active, (archived_at IS NOT NULL)
 ORDER BY role, is_active, archived;
COMMIT;

-- (b) open staff invitations that still carry a retired label
BEGIN READ ONLY;
SELECT role, count(*)
  FROM invitations
 WHERE audience = 'staff'
   AND accepted_at IS NULL
   AND revoked_at IS NULL
   AND role IN ('finance', 'qc')
 GROUP BY role
 ORDER BY role;
COMMIT;

-- (c) rows D3 would REFUSE: NULL keys, or keys that are not a list. Must be 0.
-- (A super never carries these labels: `role` is the only super marker, so a super row is not in the list.)
BEGIN READ ONLY;
SELECT count(*) AS would_refuse
  FROM partner_admins
 WHERE role IN ('finance', 'qc')
   AND (permissions IS NULL
        OR jsonb_typeof(permissions) <> 'array');
COMMIT;

-- (d) an org_admin label (not archived; a super is never labelled org_admin) with NO open org_admin
-- membership: since S6c the lead tier reads the membership, so such a person would lose the lead pages.
-- Must be 0 (live on 9 Dec 2026: 0 of 2). The Django admin can make one: TD-NEW-django-admin-membership.
-- Rows never signed in are left out: an org admin invited before S6b holds no membership until first
-- sign-in, when sync gives it one (review round 2).
BEGIN READ ONLY;
SELECT count(*) AS label_without_membership
  FROM partner_admins pa
 WHERE pa.role = 'org_admin'
   AND pa.archived_at IS NULL
   AND pa.first_seen_at IS NOT NULL
   AND NOT EXISTS (SELECT 1 FROM team_role_memberships m
                    WHERE m.partner_admin_id = pa.id
                      AND m.role = 'org_admin'
                      AND m.left_at IS NULL);
COMMIT;

-- (e) an open org_admin membership on a row whose label is NOT org_admin: such a person would gain the
-- lead pages from S6c. Must be 0.
BEGIN READ ONLY;
SELECT count(*) AS membership_without_label
  FROM team_role_memberships m
  JOIN partner_admins pa ON pa.id = m.partner_admin_id
 WHERE m.role = 'org_admin'
   AND m.left_at IS NULL
   AND pa.role <> 'org_admin';
COMMIT;

-- (f) open finance / qc staff invitations, at any expiry and superseded or not. Must be 0 (read on 9 Dec
-- 2026: 0). One that is open joins at first sign-in as admin / reviewer with the retired label's own
-- starting keys (review round 1, F2); 0 means nobody is waiting on that path at the publish.
BEGIN READ ONLY;
SELECT count(*) AS open_retired_invitations
  FROM invitations
 WHERE role IN ('finance', 'qc')
   AND accepted_at IS NULL
   AND revoked_at IS NULL;
COMMIT;

-- (g) finance-labelled rows that hold an OPEN Reviewers membership: the shape review round 1's F1
-- fixed (a Remove from Reviewers). Must be 0 (read on 9 Dec 2026: 0). Finance rows on Admins (1 on 9 Dec)
-- are expected and are not a probe. qc rows are left out: Reviewers is a qc row's own table, the same
-- shape as at S6b (review round 2).
BEGIN READ ONLY;
SELECT count(*) AS finance_in_reviewers
  FROM partner_admins pa
 WHERE pa.role = 'finance'
   AND EXISTS (SELECT 1 FROM team_role_memberships m
                WHERE m.partner_admin_id = pa.id
                  AND m.role = 'reviewer'
                  AND m.left_at IS NULL);
COMMIT;
```

   The dry run in step 4 is the authority on what D3 will do. If (c) is not 0, stop and show the owner those row ids; D3 will not touch them.
2. **Publish the S6c services** (api and web, one push to `live`, on the owner's yes). The api build's own
   `SyncReleaseJob` step moves the `release-decisions` job to the S6c image after `Deploy`. There is no
   job-first step: nothing has to run on the image before the services.
3. **Owner phone checks** (after the publish, before D3):
   - A leftover finance person's Team row reads Admin, with the same switches they held before.
   - Their Guide shows the Payments sections only if they hold Approve payment runs.
   - A reviewer who holds the QC switch sees the QC chapter of the Guide.
   - An organisation admin can add the ex-finance person as a mentor (owner choice A, 9 Dec 2026).
   - Inviting someone with a retired label is not offered, and the server refuses it
     (`role_not_invitable`).
   - Team, the badge and the Guide say "Finance" nowhere.
4. **D3 on the owner's own yes, after the publish.** On the `release-decisions` job (it follows the api
   image, so after step 2 it is the S6c image).
   - **Dry run first (read-only, the default).** It prints one line per row by id and the totals; any refusal
     makes the execution FAIL (non-zero exit, a dry run too). It lists the open invitations with a retired
     label too, each as "left as it is":
     `gcloud run jobs execute release-decisions --region asia-southeast1 --wait --account tamiliam@gmail.com
     --project gen-lang-client-0871147736 --args=manage.py,retire_legacy_labels`.
     Live count on 9 Dec 2026: **1 active finance, 0 qc**. Read the totals line against probes (a) and (b).
   - **Apply only on the owner's yes**, with N taken from the dry run:
     `--args=manage.py,retire_legacy_labels,--apply,--expect-finance,N,--expect-qc,N,--expect-invitations,N`
     (same command otherwise). `--expect-invitations` is a count check only: the invitations are never
     rewritten. If the counts differ from the plan, or anything moved since the plan, it writes nothing and the
     execution fails.
   - **What it writes:** labels only. A `finance` row becomes `admin`, a `qc` row becomes `reviewer` (archived
     and never-signed-in rows too, so a Restore or a first sign-in never meets a retired label). An OPEN staff
     invitation with a retired label is LEFT AS IT IS (review round 1, F2): rewritten, it would join with the
     successor's starting keys, a gain for finance and a loss for qc. Left, it joins at first sign-in as the
     successor with the retired label's own starting keys, exactly as before S6c.
     One `role_change` history record per person, by the data-step actor 'migration'. Switches (keys) are not
     touched. No table is joined or left: a person's tables are their open memberships, and D3 changes none.
   - It is one transaction: the rows and the open invitations are locked (the organisation admins are not:
     a retired-label row is never one), every check is made again, and what each person holds is read again
     after the write. Any difference rolls it all back.
   - **A second run changes no row** (finance 0, qc 0; the invitations count is still reported, as they are
     never rewritten).
5. **Later, its own train: TD-NEW-s6c-mentor-check** (narrow the mentor-link DB CHECK, which still allows
   `finance` and `qc`). Only after D3 has run and probe (a) shows 0 leftover retired labels on staff rows (an
   open invitation never writes its label onto a row, so (b) does not hold it up).

## Without D3 (S6c live, D3 not yet run)

Safe. D3 only tidies the labels. Until it runs, a leftover row reads as its successor (`label_of`): a `finance`
row as Admin, a `qc` row as Reviewer, keeping the keys it already stores. So nobody is locked out and nobody
gains anything. The owner can run D3 on a later day.
