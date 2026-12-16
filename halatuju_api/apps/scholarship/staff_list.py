"""The Staff list's rows (Sprint M1a, 2026-11-10; owner O2, O3, O7, O9). Brief §3.

`GET admin/staff/` (`apps.courses.views_staff_list`) picks the people; this module says, per row, what the
Staff tab draws, in a FIXED number of queries for the whole page, never one per row:

  footprints          `staff_footprint.footprints` (one)
  unfinished work     `staff_work.unfinished_counts` (one per Admins registry entry, open cases, scholars)
  photos              `staff_photo.team_cards` (one, plus one batch signing call), `photo_url` ONLY: no phone
                      and no email on this list (O9, O16)
  sole org admins     `staff_delete_rules.sole_org_admin_ids` (none: counted from the rows, whole organisations)
  mentor records      two (assignments, sessions), only when a mentor login is on the page

Row fields:
  `kind`            `mentor` for a mentor's own login, else `staff` (a staff member who also mentors is staff)
  `groups`          the groups they sit in (`staff_tables.tables`). ⚠ LEAD (M1a): for a SUSPENDED row, the
                    groups a Restore gives back (read as if active), so Suspended never reads "No group"
  `manageable`      the write fence: `manageable_as_invited` for staff (TD-1017), `mentor_invite.manageable` for a
                    mentor login. A `team_read` reader who is neither a super nor an org admin: false
  `delete_never`    why no Delete is drawn, or None: `self`, `not_manageable` (also a role never deleted),
                    `sole_org_admin`, `in_a_group` (M2c, owner R2: still in a group, Mentors included — the
                    lead tier's own seat at Admins does not count, `staff_tables.groups_to_leave`),
                    `has_unfinished_work` (owner O7: anything still waiting on them)
  `delete_outcome`  what Delete does when it may: `erase` (no records) or `archive` (records; the web sends
                    `{"archive": true}`); None when `delete_never` is set
  `revocable`       the Suspend / Restore toggle (staff: `delete_fields`; a mentor login: manageable)
"""
from apps.courses import staff_tables
from apps.courses import staff_permissions as sp
from apps.courses import public as courses_public

from . import mentor_invite, staff_footprint, staff_photo, staff_work
from .models import MentorAssignment, MentoringSession

STAFF, MENTOR = 'staff', 'mentor'


def _groups(a):
    """The groups ``a`` sits in; a suspended row is read as if active (the groups a Restore gives back)."""
    return list(staff_tables.tables(staff_tables.seated(a)))


def _mentor_records(admins):
    """The mentor ids on the page with any assignment or session ever (two queries, none without one)."""
    ids = {a.mentor_id for a in admins if a.is_mentor and a.mentor_id is not None}
    if not ids:
        return set()
    return (set(MentorAssignment.objects.filter(mentor_id__in=ids).values_list('mentor_id', flat=True))
            | set(MentoringSession.objects.filter(mentor_id__in=ids).values_list('mentor_id', flat=True)))


def _never(caller, a, rules, work):
    if a.pk == caller.pk:
        return 'self'
    if not rules['may_delete']:
        # TD-965 R3: Team Change alone on a row it manages that still sits in a group (a seated Reviewer) reads
        # `in_a_group`, greyed with its hint. Organisation admins and supers are unchanged.
        seated = rules['manageable'] and staff_tables.team_edit_only(caller) and staff_tables.groups_to_leave(a)
        return 'in_a_group' if seated else 'not_manageable'
    if rules['alone']:
        return 'sole_org_admin'
    if staff_tables.groups_to_leave(a):      # M2c (owner R2): Delete only from "No group"
        return 'in_a_group'
    if staff_work.any_work(work):
        return 'has_unfinished_work'
    return None


def _staff_rules(caller, a, footprint, sole, invitations):
    """`delete_fields` (the Admins table's own answer) plus the fence: one rule for both screens. TD-1017: a bare
    invitee is judged by its intended role, as the People list (``invitations``: the page's one preload)."""
    fields = courses_public.delete_fields(caller, a, work=footprint, sole=sole, invitations=invitations)
    manageable = courses_public.manageable_as_invited(caller, a, invitations)
    may_delete = manageable and courses_public.deletable_now(caller, a, work={}, invitations=invitations)
    return manageable, {'may_delete': may_delete, 'alone': manageable and a.pk in sole,
                        'manageable': manageable,
                        'revocable': fields['revocable'], 'records': bool(footprint)}


def _mentor_rules(caller, a, footprint, records):
    """The mentor Delete's rule (`mentor_invite.delete_mentor`): the caller manages the mentor."""
    manageable = mentor_invite.team_manageable(caller, a.mentor)   # TD-965 A2: Team Change
    # TD-965 review round 2: Team Change alone never suspends or deletes a mentor (a mentor holds a role).
    ends = manageable and courses_public.may_suspend_or_delete(caller, a)
    return manageable, {'may_delete': ends, 'alone': False, 'manageable': manageable,
                        'revocable': bool(ends and a.pk != caller.pk),
                        'records': bool(footprint) or a.mentor_id in records}


def list_rows(caller, admins, archived_of=None):
    """The Staff list's row dicts, in ``admins`` order. With ``archived_of`` (TD-630) it returns
    `(rows, open cases held by archived people of it)`, counted in the same open-cases query."""
    admins = list(admins)
    works, cards = staff_footprint.footprints(admins), staff_photo.team_cards(admins)
    waiting = staff_work.unfinished_counts(admins, archived_of)
    if archived_of is not None:
        waiting, archived_open = waiting
    sole, records = courses_public.sole_org_admin_ids(caller, admins, whole=True), _mentor_records(admins)
    invites = courses_public.invitee_invitations(admins)   # TD-1017: none on this list today, so no query
    out = []
    for a in admins:
        footprint = works.get(a.pk, {})
        manageable, rules = (_mentor_rules(caller, a, footprint, records) if a.is_mentor
                             else _staff_rules(caller, a, footprint, sole, invites.get(a.pk, [])))
        never = _never(caller, a, rules, waiting[a.pk])
        out.append({
            'id': a.pk, 'kind': MENTOR if a.is_mentor else STAFF, 'mentor_id': a.mentor_id, 'name': a.name,
            'photo_url': cards[a.pk]['photo_url'],
            'last_seen_at': a.last_seen_at.isoformat() if a.last_seen_at else None,
            'groups': _groups(a), 'lead': sp.is_lead_tier(a), 'suspended': not a.is_active,
            'manageable': manageable, 'work': waiting[a.pk],
            'deletable': never is None, 'delete_never': never,
            'delete_outcome': None if never else ('archive' if rules['records'] else 'erase'),
            'revocable': rules['revocable'],
        })
    return out if archived_of is None else (out, archived_open)
