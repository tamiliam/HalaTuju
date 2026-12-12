"""The Mentor switch (S6d, owner Q6, TD-919; part 3b, owner 10 Dec 2026: ONE switch, "Mentor assigned students",
the reviewer's "Review assigned students"): the rules behind the ONE Mentors door
(`views_admin/mentor_switches.py`, the fence and the HTTP shape). Moved here from `staff_permissions_admin` in
part 3b (that module was at its 600-line cap); the shared pieces (`PermissionChangeRefused`, `_refuse_target`,
`record`) stay there.

⚠ THE REVIEWER MIRROR (part 3b). Taking `review` from a reviewer who holds open cases is refused 409
`has_open_cases` (`staff_permissions_admin._refuse_stranding`, `open_cases=n`, a dry run too); the cases are
never moved. So switching "Mentor assigned students" OFF for a mentor who holds current scholars is refused
409 `has_scholars` (`affected_scholars=n`, and `scholars_now=n` as the Remove / Revoke `has_scholars` refusal
carries; a dry run too); the assignments are never moved. Hand the scholars to another mentor first. Once off, every mentor door refuses (`mentor_desk.mentor_of`) and no new scholar may be
assigned (`mentoring.refusal_for_mentor`: `mentor_switched_off`).

S6d 3c (owner, 10 Dec 2026): a SECOND key, "Super mentor" (`mentor.super`), the mentor's `qc`. Default OFF (no
marker reads it off), NOT ACTIVE YET (served in the box's `inactive`; it grants nothing until S6f), and switching
it off is never refused: it holds no scholars of its own, so `_refuse_mentor_stranding` asks `mentor.assigned`
only and `affected_scholars` counts for that key alone.
"""
from django.db import transaction

from .staff_permissions_admin import PermissionChangeRefused, _refuse_target, record, removals_capped

MENTOR_NOT_ON_MENTORS = 'not_a_mentor'   # S6d: Mentor switches sent for a person not on Mentors
#: S6d review 2: a STAFF row whose keys are NULL (its full preset) or not a list: no Mentor switch is stored there
#: (`staff_permissions.stored_with_switches` fails closed), as D4 refuses one. A mentor login's NULL is fine.
MENTOR_NOT_STORED = 'not_stored'
#: S6d 3b: switching "Mentor assigned students" off while the mentor holds current scholars (`has_open_cases`'s twin).
MENTOR_HAS_SCHOLARS = 'has_scholars'


def mentor_editor(target):
    """The Mentor box (S6d): ``{'keys': MENTOR_KEYS, 'held': [the ones on], 'inactive': [the keys not active
    yet]}`` for a person on Mentors (`staff_tables.in_mentors`), else None. Read off the record
    (`mentor_switches_on_record`). ``inactive`` (S6d 3c, `MENTOR_INACTIVE`) lists the keys that are switchable but
    do nothing yet (`mentor.super`), so the screen can tag them "Not active yet". Served by the ONE Mentors door
    (`views_admin.mentor_switches.switches_box`, S6d part 3)."""
    from apps.courses.public import staff_permissions as sp
    from apps.courses.public import staff_tables
    if not staff_tables.in_mentors(target):
        return None
    return {'keys': list(sp.MENTOR_KEYS), 'held': list(sp.mentor_switches_on_record(target)),
            'inactive': list(sp.MENTOR_INACTIVE)}


def _refuse_mentor_target(target, by):
    """Who may change a person's Mentor switch, behind the Mentors door's own fence (`_MentorsBase._target`:
    Team Change, TD-965 A2, and a mentor this caller manages). Never your own, never a revoked login, only a person on
    Mentors. S6d 3b (the reviewer mirror): a target that is NOT a mentor-only login (also on Admins or Reviewers)
    also passes the Team editor's own rule (`_refuse_target`), exactly as for their `review` key — so an
    organisation admin is refused `not_editable` changing a fellow organisation admin's switch; a super is not."""
    from apps.courses.public import staff_tables
    if by is not None and target.pk == by.pk:
        raise PermissionChangeRefused('own_permissions', 403, 'You cannot change your own permissions.')
    if not target.is_mentor:
        _refuse_target(target, by)
    if not target.is_active:
        raise PermissionChangeRefused('not_active', 400, 'This access is revoked. Restore it first.')
    if not staff_tables.in_mentors(target):
        raise PermissionChangeRefused(
            MENTOR_NOT_ON_MENTORS, 400, 'The Mentor switches are only for a person on Mentors.')


def _refuse_mentor_stranding(target, before, after):
    """The reviewer's `_refuse_stranding` for a mentor: switching "Mentor assigned students" OFF while the mentor
    holds current scholars (open assignments, `mentoring.scholars_now`) is refused 409 `has_scholars` with
    ``affected_scholars=n`` — a count only, nobody named. Else 0 (switching on, no change, nobody held): the
    plan's ``affected_scholars``. One count query, only on a switch-off. S6d 3c: it asks `mentor.assigned` ONLY;
    "Super mentor" holds no scholars of its own, so switching it off (or on) is never refused and counts 0."""
    from apps.courses.public import staff_permissions as sp
    from . import mentoring
    if sp.MENTOR_ASSIGNED not in before or sp.MENTOR_ASSIGNED in after or target.mentor_id is None:
        return 0
    n = mentoring.scholars_now([target.mentor_id]).get(target.mentor_id, 0)
    if n:
        raise PermissionChangeRefused(
            MENTOR_HAS_SCHOLARS, 409, f'{target.name} has {n} current scholar(s) assigned. Switching off "Mentor '
            'assigned students" would leave them unable to support those scholars, so hand the scholars to another '
            'mentor first.', affected_scholars=n, scholars_now=n)
    return 0


def switches_not_held(by):
    """TD-965 (owner, 12 Dec 2026): the Mentor switches ``by`` may NOT move, on or off: none for an organisation
    admin or a super; for anybody else (a Team Change holder, `removals_capped`) every switch that is not on for
    themselves (they are on Mentors and it reads on, `mentor_switches_on_record`). In `MENTOR_KEYS` order. The
    write's refusal and the served box's ``locked`` / ``may_change`` (A3) both read it."""
    from apps.courses.public import staff_permissions as sp
    from apps.courses.public import staff_tables
    if not removals_capped(by):
        return []
    held = set(sp.mentor_switches_on_record(by)) if staff_tables.in_mentors(by) else set()
    return [k for k in sp.MENTOR_KEYS if k not in held]


def _refuse_capped_switches(before, after, by):
    """TD-965 (owner, 12 Dec 2026): a Team Change holder without Organisation admin powers turns a Mentor switch
    on OR off only when it is on for themselves (`switches_not_held`). 403 'not_held', a dry run too; nothing
    moves."""
    from apps.courses.public import staff_permissions as sp
    locked = set(switches_not_held(by))
    moved = [k for k in sp.MENTOR_KEYS if (k in before) != (k in after) and k in locked]
    if moved:
        raise PermissionChangeRefused(
            'not_held', 403, 'You can only change a Mentor switch that is on for you.', keys=moved)


def change_mentor_switches(target_id, asked, *, by, dry_run=False):
    """S6d: save ``asked`` (the Mentor switches to be ON, a list drawn from `MENTOR_KEYS`) for a person on Mentors.
    Every key not asked is stored OFF; a missing key is never read as its default once saved (the marker).
    Returns ``(target, plan)``, ``plan = {'before', 'after', 'changed', 'affected_scholars'}`` (``before``/
    ``after`` lists of the keys on; ``affected_scholars`` the count of current scholars the change touches).
    Refusals (`PermissionChangeRefused`): bad_request, unknown_permission, not_found, own_permissions,
    not_editable (also on Admins or Reviewers, `_refuse_target`), not_active, not_a_mentor, 409 has_scholars
    (`MENTOR_HAS_SCHOLARS`) and 409 not_stored (`MENTOR_NOT_STORED`), both on a dry run too. Once saved the row
    holds the marker, so an off switch stays off."""
    from apps.courses.public import staff_permissions as sp
    from apps.courses.public import PartnerAdmin
    if not isinstance(asked, (list, tuple)) or not all(isinstance(k, str) for k in asked):
        raise PermissionChangeRefused('bad_request', 400, 'mentor_switches must be a list of switch names.')
    unknown = sorted({k for k in asked if k not in sp.MENTOR_KEYS})
    if unknown:
        raise PermissionChangeRefused(
            'unknown_permission', 400, f'Unknown permission: {", ".join(unknown)}.', unknown=unknown)
    with transaction.atomic():
        target = PartnerAdmin.objects.select_for_update().filter(pk=target_id, archived_at=None).first()
        if target is None:
            raise PermissionChangeRefused('not_found', 404, 'Admin not found')
        _refuse_mentor_target(target, by)
        before = sp.mentor_switches_on_record(target)
        after = tuple(k for k in sp.MENTOR_KEYS if k in set(asked))
        _refuse_capped_switches(before, after, by)
        plan = {'before': list(before), 'after': list(after), 'changed': before != after,
                'affected_scholars': _refuse_mentor_stranding(target, before, after)}
        if not plan['changed']:
            return target, plan
        try:
            stored = sp.stored_with_switches(target, after)       # the ONE write value; fails closed
        except ValueError:
            raise PermissionChangeRefused(MENTOR_NOT_STORED, 409, "This person's permissions are not stored as a "
                                          'list, so their Mentor switches cannot be saved. Nothing changed.') from None
        if dry_run:
            return target, plan
        PartnerAdmin.objects.filter(pk=target.pk, is_active=True).update(permissions=stored)
        target.permissions = stored
        record(target, plan['before'], plan['after'], by=by, kind='edit')
    return target, plan
