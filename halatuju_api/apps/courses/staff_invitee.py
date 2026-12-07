"""A never-signed-in invitee whose invitation is withdrawn is DELETED, not archived (S6b-2c, owner Q2).

Invite > Sign-in > Membership > Role. An invitee (a staff row with `first_seen_at` NULL) is not a member and
holds no role, so it holds no work: there is nothing to keep, and an archived husk would only block the
address. Two doors withdraw an invitee: Invitations -> Cancel and People -> Revoke. Both call `erase_locked`
INSIDE their transaction, with the row locked, and `scholarship_staff().retire_login` after the commit.

It erases exactly as People -> Delete does (`views_staff.AdminDeleteView`): the mentor link left
(`staff_mentor_leaves`), the role history (`staff_membership.erase_history`), the row (its invitations go
with it, `Invitation.partner_admin` is CASCADE), and the Supabase login only when it is ours and unused
(`staff_lifecycle.plan_login_retirement`).

Returns None, and writes nothing, when the row is not an erasable invitee (has signed in, archived, a source
or mentor login, or carries ANY footprint or group: a pre-S6b row that somehow holds a trace). The caller then
does what it did before (archive / revoke): a person who has signed in keeps today's behaviour unchanged.
"""
import logging

from django.db import DatabaseError, transaction

from . import staff_reinvite
from .staff_archive import Archived

logger = logging.getLogger('apps.courses.views_admin')


def is_invitee(row):
    """A never-signed-in, not-archived staff row (not a source or mentor login)."""
    return (row is not None and row.first_seen_at is None and row.archived_at is None
            and not row.is_source_user and not row.is_mentor and not row.is_super)


def erase_locked(caller, row):
    """Erase ``row`` (LOCKED by the caller, inside its transaction): an `Archived` (``error`` None and the
    login plan to carry out after the commit, or `login_cleanup_failed`), or None when it is not erasable."""
    from . import staff_membership, staff_tables
    from .views_admin import scholarship_staff, staff_mentor_leaves
    if not is_invitee(row):
        return None
    staff_footprint, staff_lifecycle = scholarship_staff()
    if staff_footprint.footprint(row) or staff_tables.groups_to_leave(row):
        return None
    plan, account = staff_lifecycle.plan_login_retirement(row)
    if plan == 'failed':
        return Archived('login_cleanup_failed', None, None, None, None)
    uid, pk, role = row.supabase_user_id, row.pk, row.role
    staff_mentor_leaves(row, by=(getattr(caller, 'email', '') or '')[:254])
    staff_membership.erase_history(row)
    row.delete()
    logger.info('AUDIT staff_invitee_deleted by=%s target=%s role=%s', getattr(caller, 'email', ''),
                pk, role)
    return Archived(None, None, plan, account, uid)


RECORD_ERRORS = (DatabaseError, RuntimeError, ValueError, OSError)   # what a failed invitation record can raise


def provision_and_record(record, reuse, admin, *, email, name, role, org, owning_org, gifts):
    """The account row and its invitation record in ONE transaction. Returns (made, invitation, record_failed).

    A record that cannot be written rolls the row back (or the restore of an archived one): nothing is left.
    `credential_issued` is FALSE for a Google invitee and on the already-registered branch, so the screen says
    "no reply", never "expired" for a password that never existed."""
    record_failed = False
    inv = None
    with transaction.atomic():
        made = staff_reinvite.provision_for_invite(
            reuse, email=email, name=name, role=role, org=org, owning_org=owning_org, gifts=gifts)
        if not made.error:
            try:
                inv = record(made.account, role, owning_org or org, invited_by=admin,
                             credential_issued=made.temp_password is not None)
            except RECORD_ERRORS:   # logged by `record`
                transaction.set_rollback(True)
                record_failed = True
    return made, inv, record_failed
