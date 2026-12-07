"""D2 (ACCESS-BY-SWITCHES S6b, owner rulings 6 Dec 2026): the team accounts that never signed in.

    python manage.py prune_never_signed_in                                          # dry run: report only
    python manage.py prune_never_signed_in --apply --expect-update 3 --expect-delete 2

Brief `docs/plans/2026-12-06-s6-membership-brief.md` (D2); order `docs/plans/s6b-deploy-order.md` (step 6). Owner
6 Dec: Invite > Sign-in > Membership > Role. A person who never signed in was never a member, so there is no
record to keep.

A row is NEVER SIGNED IN when `first_seen_at` is NULL and its role is a team role (`TEAM`); a super, a mentor
login, a source user and a referral partner are never touched (their roles are not in `TEAM`). Three buckets:

1. ACTIVE, not archived, with an OPEN staff invitation (a pending invitee): `role -> 'member'`, `permissions ->
   []`, any open membership row closed. The invitation keeps its intended role, so they join at first sign-in
   (`invitations.arrive`). Nothing is deleted. A row already in that shape is left alone (a re-run is a no-op).
2. Not archived, and revoked/inactive, or active with NO open invitation: DELETED as People -> Delete does
   (`views_staff.AdminDeleteView`): the mentor link left, the role history erased, the row (its invitations
   go with it: CASCADE), and its unused login retired AFTER the commit.
3. ARCHIVED (archived by Cancel under S1b): deleted the same way.

SAFETY. Dry run by default. The WHOLE run refuses, writing nothing, and ends in a `CommandError` (a
non-zero exit, a dry run too) when:
  * any row, in any bucket, shows a STORED SIGN OF USE (owner Q3: any sign of use counts as signed in;
    `signs_of_use`): a `last_seen_at`, any `StaffActivity` row they did (arriving included), an ACCEPTED
    invitation, or their own staff profile row (only their own profile screens create one);
  * any row still mentors a scholar (`staff_work.scholars_now`: open assignments `staff_mentor.leave` would
    end; owner: work is assigned only to someone with a role);
  * a bucket-1 row has an ACTIVE mentor record, even with no scholars (mentoring is role work; bucket 1 never
    calls `staff_mentor.leave`, which logs inside the transaction and writes no history);
  * a bucket-2/3 row has a footprint (`staff_footprint.footprint`), holds a group (`staff_tables.groups_to_leave`,
    or any open membership row), or its login is not PROVEN unused.
Every bucket-2/3 login is read BEFORE any write. Proof is: no UID at all, or a Supabase read that succeeded,
names the same `id` as the row's UID and the row's email, with an empty `last_sign_in_at`, and
`staff_lifecycle.login_plan_and_use` (the plan Delete uses) not seeing a sign-in or failing its own read.
FAILED, GONE, INERT, a different id or email, or a sign-in are all unknown: refused. A login shared with a
student, alias or sponsor (`login_plan_and_use` says 'kept') is proven unused by our own read: the row goes,
the login STAYS (the line says `login_plan=kept`). `--apply` needs `--expect-update N --expect-delete M`
matching the plan. The writes are ONE transaction, every check above (but the login read) made again under
the locks (Mentor, then the organisation's org admins, then the rows: the order Revoke takes); any change
since the plan rolls it all back. Bucket 1 writes one `StaffPermissionChange` per person (kind 'role_change',
the role and keys held before, by the data-step actor, as D1). The AUDIT lines (ids only) are logged only
after the commit. Logins are retired after the commit through `staff_lifecycle.retire_login` (a failure is
reported, never raised; the row stays deleted, as on Delete).
"""
import logging
from collections import Counter
from dataclasses import dataclass, field

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.courses.public import PartnerAdmin, lock_org_admins_of, staff_membership, staff_tables, supabase_admin
from apps.scholarship import (invitations, staff_footprint, staff_lifecycle, staff_mentor, staff_permissions_admin,
                              staff_work)
from apps.scholarship.models import Invitation, Mentor, StaffActivity, StaffPermissionChange, StaffProfile

logger = logging.getLogger('apps.scholarship.prune_never_signed_in')

#: The team roles D2 judges (brief count 1). Never `super`, `mentor`, `source_partner` or `partner`.
TEAM = ('admin', 'finance', 'qc', 'reviewer', 'org_admin', 'member')
BARE = staff_tables.BARE_ROLE
UPDATE, DELETE_REVOKED, DELETE_ARCHIVED = 1, 2, 3
DELETES = (DELETE_REVOKED, DELETE_ARCHIVED)
#: The bucket-1 history row's author (D1's `seed_role_memberships.BY_ROLE`: a data step, nobody pressed a button).
BY_ROLE = 'migration'
#: The login plans whose row may go once OUR read has proven the login unused ('kept': shared, it stays).
PROVEN_PLANS = ('delete', 'kill', 'kept')


@dataclass
class Row:
    admin: object
    bucket: int
    open_role: str = None        # the newest open staff invitation's role, or None
    plan: str = 'not read'       # the login plan (buckets 2/3): `login_plan_and_use`'s word
    account: object = None
    used: str = '-'              # 'no' (proven), 'yes', 'unknown: ...', or '-' (bucket 1: not read)
    mentor: str = 'no'           # 'no', or 'yes scholars=N' (a staff mentor and how many they mentor now)
    refusals: list = field(default_factory=list)


def _candidates():
    """Every never-signed-in team row, archived included on purpose (bucket 3). Read unlocked; the write
    re-reads each row under a lock."""
    return list(PartnerAdmin.objects.filter(first_seen_at__isnull=True, role__in=TEAM).order_by('id'))


def _open_invitation(admin):
    return (invitations.open_only(Invitation.objects.filter(audience='staff', partner_admin_id=admin.pk))
            .order_by('-created_at', '-pk').first())


def bucket_of(admin, has_open):
    """1, 2 or 3 for a never-signed-in team row; None when bucket 1's shape already holds (nothing to do)."""
    if admin.is_super:
        return None
    if admin.archived_at is not None:
        return DELETE_ARCHIVED
    if admin.is_active and has_open:
        if admin.role == BARE and admin.permissions == [] and not staff_membership.open_roles(admin):
            return None
        return UPDATE
    return DELETE_REVOKED


def signs_of_use(admin):
    """N3 (owner Q3: any sign of use counts as signed in): what the DATABASE holds that says this person came,
    whatever `first_seen_at` says. Names only, never a value."""
    out = []
    if admin.last_seen_at is not None:
        out.append('last_seen_at')
    verbs = sorted(set(StaffActivity.objects.filter(actor_id=admin.pk).values_list('verb', flat=True)))
    if verbs:
        out.append('activity ' + '+'.join(verbs))
    if Invitation.objects.filter(partner_admin_id=admin.pk, accepted_at__isnull=False).exists():
        out.append('accepted invitation')
    if StaffProfile.objects.filter(partner_admin_id=admin.pk).exists():
        out.append('own profile')
    return out


def _same_email(account, admin):
    return (account.get('email') or '').strip().lower() == (admin.email or '').strip().lower()


def read_login(row):
    """Read a bucket-2/3 login: fills ``plan`` / ``account`` / ``used`` and adds a refusal unless it is PROVEN
    unused. Our own read checks id, email and sign-in; `login_plan_and_use` (unchanged) then gives the plan
    Delete would carry out, and must not contradict it."""
    admin = row.admin
    uid = admin.supabase_user_id
    if not uid:
        row.plan, row.used = 'none', 'no'
        return
    account = supabase_admin.read_auth_user(uid)
    if not isinstance(account, dict):
        row.plan, row.used = str(account), f'unknown: {account}'
    elif account.get('id') != uid:
        row.plan, row.used = 'not read', 'unknown: id mismatch'
    elif not _same_email(account, admin):
        row.plan, row.used = 'not read', 'unknown: email mismatch'
    elif account.get('last_sign_in_at'):
        row.plan, row.used = 'not read', 'yes'
    else:
        plan, acct, used = staff_lifecycle.login_plan_and_use(admin)
        row.plan, row.account = plan, acct
        # 'kept' with `used` None: shared with a student / alias / sponsor, so not read there; ours proved it.
        row.used = 'no' if used is not True and plan in PROVEN_PLANS else f'unknown: plan {plan}'
    if row.used != 'no':
        row.refusals.append(f'login {row.used}')


def db_refusals(admin, bucket):
    """Every DB-only refusal for one row (the plan, and again under the locks). Words only."""
    out = []
    if signs := signs_of_use(admin):
        out.append('sign of use: ' + ', '.join(signs))
    if n := staff_work.scholars_now(admin):
        out.append(f'mentors {n} scholar(s)')
    if bucket == UPDATE and _active_mentor(admin):
        out.append('active mentor record')   # role work: never ended here (no history row; `leave` logs in-txn)
    # No sole-org-admin check: `staff_delete_rules.is_sole_org_admin` counts only SIGNED-IN org admins, so it
    # is False for every never-signed-in row, and a row with any sign of use is refused above (pinned in tests).
    if bucket in DELETES:
        if staff_footprint.footprint(admin):
            out.append('footprint')
        if staff_tables.groups_to_leave(admin) or staff_membership.open_roles(admin):
            out.append('holds a group')
    return out


def _active_mentor(admin):
    return admin.mentor_id is not None and Mentor.objects.filter(pk=admin.mentor_id, deactivated_at=None).exists()


def _mentor_word(admin):
    return 'no' if admin.mentor_id is None else f'yes scholars={staff_work.scholars_now(admin)}'


def plan_rows():
    """The whole plan, every bucket-2/3 login read, before anything is written."""
    rows = []
    for admin in _candidates():
        inv = _open_invitation(admin)
        bucket = bucket_of(admin, inv is not None)
        if bucket is None:
            continue
        row = Row(admin, bucket, inv.role if inv else None, mentor=_mentor_word(admin))
        row.refusals.extend(db_refusals(admin, bucket))
        if bucket in DELETES:
            read_login(row)
        rows.append(row)
    return rows


def line(row):
    a = row.admin
    return (f'id={a.pk} bucket={row.bucket} role={a.role} active={"yes" if a.is_active else "no"} '
            f'archived={"yes" if a.archived_at else "no"} open_invitation={"yes" if row.open_role is not None else "no"} '
            f'intended_role={row.open_role or "-"} login_plan={row.plan if row.bucket in DELETES else "-"} '
            f'login_used={row.used} mentor={row.mentor}'
            + (f' REFUSE({", ".join(row.refusals)})' if row.refusals else ''))


class Refused(CommandError):
    """The whole run refused: nothing written. A `CommandError`, so the job exits non-zero."""


def _lock_plan_rows(rows):
    """Inside the transaction: the Mentors first, then each row's organisation's org admins, then the rows, in
    id order (the order Revoke takes: `lock_mentor_of`, `lock_org_admins_of`, the target)."""
    pks = sorted(r.admin.pk for r in rows)
    mentor_ids = PartnerAdmin.objects.filter(pk__in=pks, mentor_id__isnull=False).values_list('mentor_id', flat=True)
    list(Mentor.objects.select_for_update().filter(pk__in=list(mentor_ids)).order_by('pk').values_list('pk', flat=True))
    for pk in pks:
        lock_org_admins_of(pk)
    return {a.pk: a for a in PartnerAdmin.objects.select_for_update().filter(pk__in=pks).order_by('pk')}


def _bare(admin):
    """Bucket 1 under the lock. N1: one history row with what they held before (role and keys), as D1 writes."""
    before_role, before = admin.role, staff_permissions_admin.history_held(admin)
    admin.role, admin.permissions = BARE, []
    admin.save(update_fields=['role', 'permissions'])
    staff_membership.close_all(admin, None)
    StaffPermissionChange.objects.create(
        target=admin, target_email=admin.email or '', organisation_id=admin.owning_organisation_id,
        kind='role_change', role=before_role, before=list(before), after=[], changed_by_email='',
        changed_by_role=BY_ROLE)


def _apply_plan(rows):
    """ONE transaction: each row re-read under a lock and re-judged; any change since the plan rolls it all back.
    Returns ``(logins to retire, AUDIT lines)``, both for after the commit."""
    retire, audit = [], []
    with transaction.atomic():
        locked = _lock_plan_rows(rows)
        for row in rows:
            admin = locked.get(row.admin.pk)
            if admin is None or admin.first_seen_at is not None or admin.role not in TEAM:
                raise Refused(f'REFUSED: row {row.admin.pk} changed since the plan. Nothing was written.')
            if bucket_of(admin, _open_invitation(admin) is not None) != row.bucket:
                raise Refused(f'REFUSED: row {admin.pk} changed bucket since the plan. Nothing was written.')
            if found := db_refusals(admin, row.bucket):
                raise Refused(f'REFUSED: row {admin.pk} changed since the plan ({", ".join(found)}). '
                              'Nothing was written.')
            if row.bucket == UPDATE:
                _bare(admin)
                audit.append(('AUDIT d2_invitee_bared target=%s', (admin.pk,)))
                continue
            uid, pk = admin.supabase_user_id, admin.pk
            staff_mentor.leave(admin)
            staff_membership.erase_history(admin)
            admin.delete()
            audit.append(('AUDIT d2_never_signed_in_deleted target=%s bucket=%s', (pk, row.bucket)))
            retire.append((pk, uid, row.plan, row.account))
    return retire, audit


def _login_note(word):
    if word == supabase_admin.FAILED:
        return ' (could not be removed: remove it by hand in Supabase Auth)'
    return ' (shared with a student, alias or sponsor: the login stays)' if word == 'kept' else ''


def prune(*, apply, expect_update=None, expect_delete=None, out=print):
    """Report, and with ``apply`` write. Returns ``(updates, deletes, logins)``. Raises `Refused` (a
    `CommandError`) on any refusal, in a dry run too, so the job exits non-zero."""
    rows = plan_rows()
    for row in rows:
        out(line(row))
    totals = Counter(r.bucket for r in rows)
    updates, deletes = totals[UPDATE], totals[DELETE_REVOKED] + totals[DELETE_ARCHIVED]
    out(f'totals: bucket1 (bared)={totals[UPDATE]} bucket2 (deleted)={totals[DELETE_REVOKED]} '
        f'bucket3 (archived, deleted)={totals[DELETE_ARCHIVED]}; updates={updates} deletes={deletes}')
    refused = [r for r in rows if r.refusals]
    if refused:
        raise Refused(('' if apply else 'dry run: ') + f'REFUSED: {len(refused)} row(s) may not be changed (ids '
                      f'{", ".join(str(r.admin.pk) for r in refused)}): show the owner. Nothing was written'
                      + ('.' if apply else ', and an --apply would write nothing.'))
    if not apply:
        out('dry run: nothing written. Re-run with --apply --expect-update N --expect-delete M.')
        return updates, deletes, []
    if (updates, deletes) != (expect_update, expect_delete):
        raise Refused(f'REFUSED: the plan is {updates} update(s) and {deletes} delete(s), not the expected '
                      f'{expect_update} and {expect_delete}. Nothing was written.')
    retire, audit = _apply_plan(rows)
    for message, args in audit:   # N2: only once the transaction has committed
        logger.info(message, *args)
    logins = []
    for pk, uid, plan, account in retire:
        word = staff_lifecycle.retire_login(uid, plan, account) if uid else plan
        logger.info('AUDIT d2_login_retired target=%s login=%s', pk, word)
        out(f'id={pk} login={word}{_login_note(word)}')
        logins.append((pk, word))
    out(f'applied: updates={updates} deletes={deletes}')
    return updates, deletes, logins


class Command(BaseCommand):
    help = 'D2: bare the pending invitees, delete the never-signed-in team rows (dry run unless --apply).'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='Write (default: a dry run).')
        parser.add_argument('--expect-update', type=int, help='Required with --apply: bucket-1 rows.')
        parser.add_argument('--expect-delete', type=int, help='Required with --apply: bucket-2 and 3 rows.')

    def handle(self, *args, **opts):
        if opts['apply'] and (opts['expect_update'] is None or opts['expect_delete'] is None):
            raise CommandError('--apply needs --expect-update N and --expect-delete M. Nothing was written.')
        prune(apply=opts['apply'], expect_update=opts['expect_update'], expect_delete=opts['expect_delete'],
              out=self.stdout.write)
