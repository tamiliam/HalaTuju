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

⚠ DELETION IS THE NARROW EXCEPTION (S6b-2c fix F1). An empty `first_seen_at` means "not recorded", NOT "never
signed in" (`models_staff`; the backfill was best-effort and skipped revoked rows): a review revoked a
labelled `admin` with a used login and erased them. So only a BARE row (`staff_tables.BARE_ROLE`, what an
S6b invite makes) is ever deleted, and only with positive proof its login was never used
(`staff_lifecycle.login_plan_and_use` gives ``used`` False): the row has no UID at all, or the same Supabase
read found the account with an empty `last_sign_in_at`. A read that FAILED (Supabase down), found it GONE
(removed by hand) or was INERT (no settings) proves nothing (round 2, G1): the caller suspends (Revoke) or
archives (Cancel) as before S6b-2c, and Cancel's archive still refuses on FAILED. This also keeps Revoke off
the roles Delete refuses (`staff_fence._DELETABLE_ROLES`, fix F2).
"""
import logging

from django.db import DatabaseError, transaction

from . import staff_reinvite
from .staff_archive import Archived
from .staff_fence import intended_role, manageable_as_invited
from .staff_invite_ceiling import may_invite_staff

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
    if not is_invitee(row) or not row.is_member:   # fix F1a: only a bare invitee (`staff_tables.BARE_ROLE`)
        return None
    staff_footprint, staff_lifecycle = scholarship_staff()
    if staff_footprint.footprint(row) or staff_tables.groups_to_leave(row):
        return None
    plan, account, used = staff_lifecycle.login_plan_and_use(row)   # the one Supabase read
    if used is not False:   # F1b / G1: signed in, or unknown (FAILED / GONE / INERT / not read): never delete
        # COUPLING: `staff_archive.archive_locked` reads `planned_login` (Cancel's fallback reuses this read)
        row.planned_login = (plan, account)
        return None
    if plan == 'failed':   # unreachable while FAILED gives used None; kept as the guard before any delete
        return Archived('login_cleanup_failed', None, None, None, None)
    uid, pk, role = row.supabase_user_id, row.pk, row.role
    staff_mentor_leaves(row, by=(getattr(caller, 'email', '') or '')[:254])
    staff_membership.erase_history(row)
    row.delete()
    logger.info('AUDIT staff_invitee_deleted by=%s target=%s role=%s', getattr(caller, 'email', ''),
                pk, role)
    return Archived(None, None, plan, account, uid)


def retire_after_erase(response, uid, plan, account):
    """After the commit, People -> Revoke's erased invitee loses its login (`retire_login`). Fix F3: a removal
    that fails is said on the reply, in People -> Delete's words, never a silent 200."""
    from .views_admin import scholarship_staff
    login = response.data['login'] = scholarship_staff()[1].retire_login(uid, plan, account)
    if login == 'failed':
        response.data['message'] += ', but their sign-in could not be removed — tell support.'
    return response


RECORD_ERRORS = (DatabaseError, RuntimeError, ValueError, OSError)   # what a failed invitation record can raise


def resend_record_failed(temp_password):
    """The Resend's 502 when its invitation record fails (fix F4). The password is reissued FIRST, because the
    record says whether a password was issued (`credential_issued`, which `credential_was_issued` reads back),
    so a record cannot honestly go first. When a password WAS reissued, the one in their last letter is dead:
    the answer says so and asks for Resend again, never "Nothing was sent"."""
    from rest_framework.response import Response
    error = ('Could not record the invitation. The password in their last letter no longer works; press '
             'Resend again.' if temp_password else 'Could not record the invitation. Nothing was sent; try again.')
    return Response({'error': error, 'code': 'invite_record_failed'}, status=502)


def resend_refusal(caller, target, invitations=None):
    """THE STAFF RESEND'S FENCE, ONE HOME (S6b: the Invitations list serves it per row as `may_resend`, so the
    page offers Resend exactly where `views_staff.AdminResendView` would act). None when ``caller`` may re-send
    ``target``'s invitation, else the first refusal the Resend answers, in its order: 'forbidden' (403, no
    `invitations.edit`: P2 / TD-964, owner 12 Dec 2026, was `manage_team`), 'not_found' (404,
    `manageable_as_invited` as the inviter: same organisation, and the intended role within the caller's
    ceiling, `staff_invite_ceiling`), 'not_active' (400), 'already_joined' (400),
    'no_intended_role' (409, no OPEN staff invitation). ``invitations``: the target's staff `Invitation` rows,
    newest first (`staff_fence.intended_role`); a list preloads them for all its rows, and with none given they
    are read here ONCE for a never-signed-in row (none for any other), never once per question."""
    if not may_invite_staff(caller):
        return 'forbidden'
    if invitations is None and target is not None and target.first_seen_at is None:
        invitations = list(target.invitations.filter(audience='staff').order_by('-created_at', '-pk'))
    if target is None or not manageable_as_invited(caller, target, invitations, as_inviter=True):
        return 'not_found'
    if not target.is_active:
        return 'not_active'
    if target.first_seen_at is not None:
        return 'already_joined'
    return None if intended_role(target, open_only=True, invitations=invitations) else 'no_intended_role'


def resend_refused(code, target):
    """The Resend's answer for a `resend_refusal` code: the same bodies and statuses it has always sent."""
    from rest_framework.response import Response
    if code == 'forbidden':
        return Response({'error': 'Super admin access required'}, status=403)
    if code == 'not_found':   # not found OR not manageable (cross-org / super target): 404, no existence probe
        return Response({'error': 'Admin not found'}, status=404)
    if code == 'not_active':   # switched off = cannot sign in, so a Resend would email a useless password
        return Response({'error': f'{target.name} cannot sign in — restore them first.', 'code': 'not_active'},
                        status=400)
    if code == 'already_joined':   # signed in = their password is their own (TD-440)
        return Response({'error': f'{target.name} has already signed in.', 'code': 'already_joined'}, status=400)
    return Response({'error': f'{target.name} has no invitation role to re-send.', 'code': 'no_intended_role'},
                    status=409)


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
