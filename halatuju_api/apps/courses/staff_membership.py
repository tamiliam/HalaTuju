"""THE STORED ROLE MEMBERSHIP, written beside the derived tables (ACCESS-BY-SWITCHES S6a, 6 Dec 2026).

Brief `docs/plans/2026-12-06-s6-membership-brief.md` ("Where membership lives", S6a). One
`TeamRoleMembership` row per person per team role JOINED (`admin`, `reviewer`, `org_admin`), kept as
history: `left_at` NULL while they are in it.

⚠ S6a IS A DUAL WRITE. Nothing READS these rows yet: the tables are still DERIVED
(`staff_tables.in_admins` / `in_reviewers`, the lead tier). Every writer that can move a derived table
calls `sync` INSIDE its own transaction, after its write, so the stored rows say what the derived rule
says (the S6a drift test holds stored == derived). S6b turns the readers to this table.

  derived_roles  what the DERIVED rule gives today: nothing for None, a super, an archived row or a row
                 that has never signed in (`first_seen_at` NULL: an invitee is not a member, owner 6 Dec);
                 else, read as a Restore would give them back (`staff_tables.seated`), `org_admin` for the
                 lead tier or `admin` for the Admins table, plus `reviewer` for the Reviewers table.
  sync           opens the missing rows and closes the extra ones (`left_at`, `left_by`).
  close_all      an archive: every open row closed.
  erase_history  an ERASE (a person with no records is deleted): their rows go first, on purpose — the
                 member FK is PROTECT so that nothing else can.

Revoke (suspend) never closes a row: `seated` reads a suspended person as a Restore gives them back.
The Mentor role is not here: its membership is the mentor record (`PartnerAdmin.mentors_now`).

⚠ THIS IS A LEAF, like `staff_tables`: it imports nothing from `apps.scholarship`, and the model only
inside a call.
"""
from django.utils import timezone

from . import staff_permissions as sp
from . import staff_tables

ADMIN = 'admin'
REVIEWER = 'reviewer'
ORG_ADMIN = 'org_admin'


def _model():
    from .models_staff import TeamRoleMembership
    return TeamRoleMembership


def _actor_id(by):
    """The `PartnerAdmin` id of ``by`` (who joined or left them), or None — a sign-in, the D1 seed, a
    Django-admin save (a stand-in object, not a staff row)."""
    from .models_staff import PartnerAdmin
    return by.pk if isinstance(by, PartnerAdmin) else None


def derived_roles(admin):
    """The team roles ``admin`` is in by TODAY'S DERIVED rule, as a set (see the module docstring)."""
    if (admin is None or admin.is_super or getattr(admin, 'archived_at', None) is not None
            or admin.first_seen_at is None):
        return set()
    seat = staff_tables.seated(admin)
    roles = set()
    if sp.is_lead_tier(seat):
        roles.add(ORG_ADMIN)
    elif staff_tables.in_admins(seat):
        roles.add(ADMIN)
    if staff_tables.in_reviewers(seat):
        roles.add(REVIEWER)
    return roles


def open_roles(admin):
    """The roles ``admin`` holds an OPEN row for, as a set (one query)."""
    if admin is None or admin.pk is None:
        return set()
    return set(_model().objects.filter(partner_admin_id=admin.pk, left_at__isnull=True)
               .values_list('role', flat=True))


def sync(admin, *, by=None, invitation=None):
    """Make ``admin``'s open rows say what `derived_roles` says: a missing role is JOINED (``by``, and the
    ``invitation`` — an instance or an id — that brought them, when one did), an extra one is LEFT
    (``left_at`` now, ``left_by`` = ``by``). Returns ``(joined, left)``, each a sorted list. Call it inside
    the writer's own transaction, after the write, with ``admin`` carrying what was written."""
    if admin is None or admin.pk is None:
        return [], []
    want, have = derived_roles(admin), open_roles(admin)
    joined, left = sorted(want - have), sorted(have - want)
    by_id = _actor_id(by)
    model = _model()
    if left:
        model.objects.filter(partner_admin_id=admin.pk, role__in=left, left_at__isnull=True).update(
            left_at=timezone.now(), left_by_id=by_id)
    inv_id = getattr(invitation, 'pk', invitation)
    for role in joined:
        model.objects.create(partner_admin_id=admin.pk, role=role, joined_by_id=by_id, invitation_id=inv_id)
    return joined, left


def join_invited(admin, invitation):
    """S6b (owner, 6 Dec: Invite > Sign-in > Membership > Role): the JOIN at the first sign-in. A BARE
    account (`staff_tables.invite_account`) whose accepted staff ``invitation`` intends a team role takes
    that role and its preset keys as an explicit list (`staff_tables.invite_permissions`, what an Add
    writes), then `sync` opens the membership row (``joined_by`` = the inviter). Not best-effort: the
    caller (`invitations.arrive`) runs it in the first-seen transaction, so a failure leaves nothing
    half-joined. A non-bare account (a mentor or source login, or a row invited before S6b) only syncs.
    Returns `sync`'s ``(joined, left)``."""
    role = getattr(invitation, 'role', '') or ''
    if admin.role == staff_tables.BARE_ROLE and staff_tables.joins_at_sign_in(role):
        admin.role, admin.permissions = role, staff_tables.invite_permissions(role)
        admin.save(update_fields=['role', 'permissions'])
    return sync(admin, by=getattr(invitation, 'invited_by', None), invitation=invitation)


def close_all(admin, by):
    """An archive: every open row of ``admin`` closed (``left_by`` = ``by``). Returns how many."""
    if admin is None or admin.pk is None:
        return 0
    return _model().objects.filter(partner_admin_id=admin.pk, left_at__isnull=True).update(
        left_at=timezone.now(), left_by_id=_actor_id(by))


def erase_history(admin):
    """An ERASE (a person with no records, deleted): their rows are deleted, so the PROTECT on the member
    lets the delete through. Only the two erase paths call this (`views_staff.AdminDeleteView`,
    `mentor_invite.delete_mentor`); an archive keeps the rows (`close_all`)."""
    if admin is None or admin.pk is None:
        return 0
    return _model().objects.filter(partner_admin_id=admin.pk).delete()[0]
