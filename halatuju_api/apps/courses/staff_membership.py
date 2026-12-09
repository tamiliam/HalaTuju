"""THE STORED ROLE MEMBERSHIP (ACCESS-BY-SWITCHES S6a, read since S6b, 6 Dec 2026).

Brief `docs/plans/2026-12-06-s6-membership-brief.md` ("Where membership lives", "Join and Leave", "Labels
and tables from membership"). One `TeamRoleMembership` row per person per team role JOINED (`admin`,
`reviewer`, `org_admin`), kept as history: `left_at` NULL while they are in it.

S6b: THE READERS ASK THIS TABLE. `staff_tables.in_admins` / `in_reviewers` (so the tables, the chips, the
Add sheet, plan add / remove, `groups_to_leave`) read the OPEN rows (`roles_of`); a switch never places
anyone in a role (owner Q8) and every switch off never takes anyone out of one (owner Q5). S6c (TD-632): the
lead tier (`is_lead_tier`) reads the open `org_admin` row too, never the label.

  roles_of       the roles ``admin`` holds an open row for: from `annotate` (no query), `prefetch` (one
                 query for a list) or, failing both, one query.
  annotate       a queryset with the three open-row flags, read in the SAME query (the frozen budgets).
  in_role        a `Q` for "holds an open ``role`` row", to narrow a `PartnerAdmin` queryset.
  join / leave   THE WRITERS: Add / Remove, a first sign-in (`join_invited`), a role switch
                 (`switch_label`). Each opens or closes exactly one row, inside the caller's transaction.
  close_all      an archive: every open row closed. Restore joins nothing (they join again at sign-in).
  erase_history  an ERASE (a person with no records is deleted): their rows go first, on purpose — the
                 member FK is PROTECT so that nothing else can.
  derived_roles / sync   the S6a DERIVED rule, kept ONLY for the D1 seed (and a pre-S6b invitee's first
                 sign-in, the same seed late) and as a test oracle. No other writer
                 calls `sync` any more: with the readers on this table it would be circular.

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
ROLES = (ADMIN, REVIEWER, ORG_ADMIN)
#: The membership role a TABLE is (Team -> Admins / Reviewers -> Add / Remove).
OF_TABLE = {staff_tables.ADMINS: ADMIN, staff_tables.REVIEWERS: REVIEWER}
#: The membership role an account LABEL meant, for the two writers that still switch a label
#: (`staff_lifecycle.change_role`, the Django admin's save): they leave the old role and join the new one.
#: A leftover retired label (`staff_permissions.LEGACY_LABELS`, before D3) is read as its successor (`of_label`).
OF_LABEL = {'admin': ADMIN, 'reviewer': REVIEWER, sp.LEAD_ROLE: ORG_ADMIN}


def of_label(label):
    """The membership role an account ``label`` means (`OF_LABEL`, a retired label read as its successor)."""
    return OF_LABEL.get(sp.label_of(label))
_FLAG = {ADMIN: '_m_admin', REVIEWER: '_m_reviewer', ORG_ADMIN: '_m_org_admin'}
_CACHE = '_open_roles'


def _model():
    from .models_staff import TeamRoleMembership
    return TeamRoleMembership


def _actor_id(by):
    """The `PartnerAdmin` id of ``by`` (who joined or left them), or None — a sign-in, the D1 seed, a
    Django-admin save (a stand-in object, not a staff row)."""
    from .models_staff import PartnerAdmin
    return by.pk if isinstance(by, PartnerAdmin) else None


#: THE MEMBER TEST. Its one home is `staff_permissions.may_hold_roles` (S6b A2: the key doors read it too,
#: and this leaf imports that module, never the other way); named here for the readers that ask it here.
may_hold_roles = sp.may_hold_roles


def derived_roles(admin):
    """The team roles ``admin`` is in by TODAY'S DERIVED rule, as a set (see the module docstring)."""
    if not may_hold_roles(admin):
        return set()
    return seat_roles(staff_tables.seated(admin))


def seat_roles(seat):
    """`derived_roles` without its member gate: the roles the pre-S6b rule gives this row as it reads
    (the test factory's D1 shape for a fixture person; never a reader)."""
    roles = set()
    if _derived_lead(seat):
        roles.add(ORG_ADMIN)
    elif _derived_admin(seat):
        roles.add(ADMIN)
    if _derived_reviewer(seat):
        roles.add(REVIEWER)
    return roles


def _derived_lead(admin):
    """The PRE-S6c lead rule (the `org_admin` label, never a super): the D1 seed and the test oracle only.
    Every reader asks `staff_permissions.is_lead_tier`, which reads the open row (TD-632)."""
    return admin is not None and not admin.is_super and admin.role == sp.LEAD_ROLE


def _derived_admin(admin):
    """The PRE-S6b Admins rule (a team member holding an admin key or a stored v2 page key): the D1 seed
    and the test oracle only. No reader asks it (owner Q8: a key no longer seats anyone)."""
    return staff_tables.seed_admin(admin)   # v2 is read only through staff_tables (V2_IMPORTERS)


def _derived_reviewer(admin):
    """The PRE-S6b Reviewers rule (the org admin added to Reviewers, a reviewer / QC label, or a team
    member holding `review` / `qc`): the D1 seed and the test oracle only (owner Q5)."""
    if getattr(admin, 'is_active', True) and sp.lead_reviews(admin):
        return True
    if not staff_tables.team_member(admin):
        return False
    return (sp.label_of(admin.role) == REVIEWER   # the seed's reading of the pre-S6b label, nowhere else
            or bool(set(staff_tables.REVIEWER_KEYS) & set(sp.on_record(admin))))


def open_roles(admin):
    """The roles ``admin`` holds an OPEN row for, as a set — ALWAYS one query (the writers' fresh read)."""
    if admin is None or admin.pk is None:
        return set()
    return set(_model().objects.filter(partner_admin_id=admin.pk, left_at__isnull=True)
               .values_list('role', flat=True))


def _open_q(role, ref='pk'):
    from django.db.models import Exists, OuterRef
    return Exists(_model().objects.filter(partner_admin_id=OuterRef(ref), role=role, left_at__isnull=True))


def annotate(qs):
    """``qs`` (`PartnerAdmin`) with each row's open-membership flags, read in the SAME query, so a page
    reading `roles_of` for every row adds no query (the frozen budgets)."""
    return qs.annotate(**{_FLAG[r]: _open_q(r) for r in ROLES})


def annotate_holder(qs, rel='assigned_to'):
    """``qs`` (any model with an FK ``rel`` to `PartnerAdmin`, e.g. an application's holder) with the
    holder's three open-membership flags in the SAME query (`adopt_holder` hands them to the holder)."""
    return qs.annotate(**{f'_h_{r}': _open_q(r, f'{rel}_id') for r in ROLES})


def adopt_holder(obj, rel='assigned_to'):
    """Give ``obj``'s joined holder the flags `annotate_holder` read, so `roles_of` costs no query."""
    holder = getattr(obj, rel, None)
    if holder is not None and all(f'_h_{r}' in obj.__dict__ for r in ROLES):
        for r in ROLES:
            setattr(holder, _FLAG[r], obj.__dict__[f'_h_{r}'])
    return obj


def in_role(role):
    """A `Q` for the people holding an OPEN ``role`` row (a list's filter: the Reviewers list)."""
    from django.db.models import Q
    return Q(_open_q(role))


def prefetch(admins):
    """One query for a list: every row's open roles, kept on the instance (`roles_of` reads it)."""
    rows = [a for a in admins if a is not None and a.pk is not None]
    by_id = {a.pk: set() for a in rows}
    if by_id:
        for pid, role in (_model().objects.filter(partner_admin_id__in=list(by_id), left_at__isnull=True)
                          .values_list('partner_admin_id', 'role')):
            by_id[pid].add(role)
    for a in rows:
        setattr(a, _CACHE, frozenset(by_id[a.pk]))
    return admins


def roles_of(admin):
    """The roles ``admin`` is IN (an open row), as a frozenset: `prefetch`'s or `annotate`'s reading when
    the instance carries one, else one query (never cached: a writer elsewhere may have moved them)."""
    if admin is None or admin.pk is None:
        return frozenset()
    held = admin.__dict__.get(_CACHE)
    if held is not None:
        return held
    if all(f in admin.__dict__ for f in _FLAG.values()):
        return frozenset(r for r in ROLES if admin.__dict__[_FLAG[r]])
    return frozenset(open_roles(admin))


def _remember(admin, role, now_in):
    """Keep an instance's prefetched / annotated reading true after a join or leave on it."""
    held = admin.__dict__.get(_CACHE)
    if held is not None:
        setattr(admin, _CACHE, frozenset(held | {role}) if now_in else frozenset(held - {role}))
    if _FLAG[role] in admin.__dict__:
        setattr(admin, _FLAG[role], now_in)


def join(admin, role, *, by=None, invitation=None):
    """``admin`` JOINS ``role`` (an open row; ``by`` and the ``invitation`` — instance or id — that brought
    them, when one did). Idempotent: an open row already there is kept. True when a row was opened.
    Inside the writer's own transaction, after its write."""
    if role not in ROLES:
        raise ValueError(f'unknown membership role {role!r}')
    model = _model()
    if model.objects.filter(partner_admin_id=admin.pk, role=role, left_at__isnull=True).exists():
        _remember(admin, role, True)
        return False
    model.objects.create(partner_admin_id=admin.pk, role=role, joined_by_id=_actor_id(by),
                         invitation_id=getattr(invitation, 'pk', invitation))
    _remember(admin, role, True)
    return True


def leave(admin, role, *, by=None):
    """``admin`` LEAVES ``role``: its open row closed (``left_at`` now, ``left_by`` = ``by``), kept as
    history. True when a row was closed."""
    if role not in ROLES:
        raise ValueError(f'unknown membership role {role!r}')
    n = _model().objects.filter(partner_admin_id=admin.pk, role=role, left_at__isnull=True).update(
        left_at=timezone.now(), left_by_id=_actor_id(by))
    _remember(admin, role, False)
    return bool(n)


def switch_label(admin, old_label, new_label, *, by=None):
    """A LABEL switch (`change_role`, the Django admin's save): leave the old label's role and join the
    new one's (`OF_LABEL`). A switch inside one role (Reviewer <-> QC) moves nothing; a label that is no
    team role (a mentor login, "No group") joins or leaves nothing on its side. Returns ``(joined, left)``."""
    old, new = of_label(old_label), of_label(new_label)
    if old == new:
        return [], []
    left = [old] if old is not None and leave(admin, old, by=by) else []
    joined = [new] if new is not None and join(admin, new, by=by) else []
    return joined, left


def sync(admin, *, by=None, invitation=None):
    """⚠ S6b: THE D1 SEED ONLY (and test oracles) — no writer calls it: the readers now ask these rows,
    so a sync from the derived rule would be circular. Make ``admin``'s open rows say what `derived_roles` says: a missing role is JOINED (``by``, and the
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
    writes), then `join` opens that ONE membership row (``joined_by`` = the inviter). Not best-effort:
    the caller (`invitations.arrive`) runs it in the first-seen transaction, so a failure leaves nothing
    half-joined.

    JOINS NOTHING (fix A3): with no open ``invitation`` (expired, cancelled or absent: the join lapsed with
    it, bare or labelled alike), or for a revoked or archived row (a suspended person never joins at
    sign-in; `may_hold_roles` still keeps a suspended MEMBER's seats, so a Restore gives them back).
    A NON-bare account with an open invitation is a mentor or source login (no team role: `sync` joins
    nothing) or a row INVITED BEFORE S6b, labelled and never signed in, so never seeded by D1: its first
    sign-in is seeded by D1's own rule (`sync`), so it joins what it was invited to. Returns
    ``(joined, left)``."""
    if invitation is None or not admin.is_active or admin.archived_at is not None:
        return [], []
    invited = getattr(invitation, 'role', '') or ''
    role = sp.label_of(invited)   # S6c: an old finance / qc invitation joins its successor...
    if not (admin.role == staff_tables.BARE_ROLE and staff_tables.joins_at_sign_in(role)):
        return sync(admin, by=getattr(invitation, 'invited_by', None), invitation=invitation)
    # ...holding its OWN label's starting keys, as at S6b (`join_permissions`; review round 1, F2)
    admin.role, admin.permissions = role, staff_tables.join_permissions(invited)
    admin.save(update_fields=['role', 'permissions'])
    joined = of_label(role)
    opened = join(admin, joined, by=getattr(invitation, 'invited_by', None), invitation=invitation)
    return ([joined] if opened else []), []


def membership_count():
    """How many membership rows exist, open or closed: the D1 seed refuses to write while any does (S6b
    review R3, once only: `seed_role_memberships.existing_rows`)."""
    return _model().objects.count()


def close_all(admin, by):
    """An archive: every open row of ``admin`` closed (``left_by`` = ``by``). Returns how many."""
    if admin is None or admin.pk is None:
        return 0
    n = _model().objects.filter(partner_admin_id=admin.pk, left_at__isnull=True).update(
        left_at=timezone.now(), left_by_id=_actor_id(by))
    if _CACHE in admin.__dict__:
        setattr(admin, _CACHE, frozenset())
    for flag in _FLAG.values():
        if flag in admin.__dict__:
            setattr(admin, flag, False)
    return n


def erase_history(admin):
    """An ERASE (a person with no records, deleted): their rows are deleted, so the PROTECT on the member
    lets the delete through. Only the two erase paths call this (`views_staff.AdminDeleteView`,
    `mentor_invite.delete_mentor`); an archive keeps the rows (`close_all`)."""
    if admin is None or admin.pk is None:
        return 0
    return _model().objects.filter(partner_admin_id=admin.pk).delete()[0]
