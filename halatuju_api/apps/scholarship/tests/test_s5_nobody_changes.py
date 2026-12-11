"""Sprint S5 (ACCESS-BY-SWITCHES, owner rulings 3 Dec): mentors add a plain note on a scholar they mentor NOW,
and NOBODY else's answer changes.

Brief `docs/plans/2026-11-25-s5-mentor-notes-brief.md`. Swept on the access matrix's world (`access_world`):
  * the activity POST opens by the CURRENT assignment (Q1 = B): the assigned mentor and a View scholars holder
    who mentors student A (Q5) write a note; an unassigned mentor, a past mentor and organisation B get 404;
  * every other scholar write refuses every mentor, except MENTOR_ONLY_WRITES (`test_access_matrix`, one entry:
    the S6e part 1a-D Growth review door, owner 11 Dec 2026, held the other way by
    `test_access_matrix.test_a_mentor_only_write_admits_only_her_mentor`);
  * for every other caller the note's answer and the served `can_write_activity` equal today's rule (S4's
    Manage scholar files on their own organisation, frozen below); the ONLY cells that differ are the
    mentors named in `GAINED`;
  * served equals the door: `controls.can_write_activity` is "a note is 201" and `controls.can_mark_staff_only`
    is "a Staff only note is 201", for every caller.
The shapes (kinds, "Staff only", names, the race with an End) are `test_mentor_scholars.TestTheMentorAddsANote`.
"""
from contextlib import contextmanager

import pytest
from django.core.cache import cache
from django.db import transaction

from apps.scholarship import surface_gates
from apps.scholarship.models import MentorAssignment
from apps.scholarship.tests import access_world
from apps.scholarship.tests import test_access_matrix as matrix
from apps.scholarship.tests.test_access_matrix import MENTOR_ONLY_WRITES

#: The access matrix's module world, built once for this module too.
world = matrix.world

NOTE_ROUTE = 'api/v1/admin/scholarship/scholars/<int:pk>/activity/'
FILE = '/api/v1/admin/scholarship/scholars/{}/'
ACTIVITY = '/api/v1/admin/scholarship/scholars/{}/activity/'
#: Every caller the sweep reads: the manifest's JWT columns and the switch callers beside them.
CALLERS = (*access_world.JWT_ROLES, *access_world.SCHOLAR_CALLERS, *access_world.WRITERS_WITHOUT_A_READ,
           *access_world.PAYMENT_CALLERS, *access_world.MONEY_CALLERS, *access_world.CREDIT_CALLERS,
           'admin_granted_a', *(r for r in access_world.MENTOR_CALLERS if r not in access_world.JWT_ROLES))
#: The ONLY callers whose answer moves with S5, each with its reason.
GAINED = {
    'mentor_a': 'the mentor of student A now: a plain note (Q1 = B, Q2)',
    'staff_mentor_view_a': 'View scholars without Manage, mentoring student A now: a plain note on A only (Q5)',
}
REFUSED = {401, 403, 404}


def _today(admin, app):
    """TODAY'S RULE, frozen as it stood before S5 (`base.may_write_file`, S4): Manage scholar files on a file of
    their own organisation (a super: every organisation)."""
    if admin is None or not surface_gates.may_manage_scholar_files(admin):
        return False
    return admin.is_super or app.owning_organisation_id == admin.owning_organisation_id


@contextmanager
def _as(world, role):
    """Each call rolled back. `staff_mentor_view_a` is made student A's mentor for the call (A has ONE open
    assignment, mentor_a's)."""
    cache.clear()
    with transaction.atomic():
        if role == 'staff_mentor_view_a':
            MentorAssignment.objects.filter(application=world.app_a, ended_at__isnull=True).delete()
            MentorAssignment.objects.create(application=world.app_a, mentor=world.staff_mentor_view_a.mentor)
        yield world.clients[role]
        transaction.set_rollback(True)


def _read(world, role):
    """``(served flags or None, note code, Staff only note code)`` for this caller on student A."""
    pk = world.app_a.pk
    with _as(world, role) as client:
        got = client.get(FILE.format(pk))
        controls = got.json()['controls'] if got.status_code == 200 else None
        flags = (controls['can_write_activity'], controls['can_mark_staff_only']) if controls else None
    with _as(world, role) as client:
        note = client.post(ACTIVITY.format(pk), {'kind': 'note', 'body': 'S5 sweep'}, format='json').status_code
    with _as(world, role) as client:
        staff_only = client.post(ACTIVITY.format(pk), {'kind': 'note', 'body': 'S5 sweep', 'internal': True},
                                 format='json').status_code
    return flags, note, staff_only


@pytest.mark.django_db
def test_mentor_notes_open_by_assignment(world):
    got = {role: _read(world, role)[1] for role in (*access_world.MENTOR_CALLERS, 'org_admin_b')}
    assert got == {'mentor_a': 201, 'mentor_unassigned_a': 404, 'mentor_past_a': 404,
                   'staff_mentor_view_a': 201, 'org_admin_b': 404}, got


#: Every other scholar write refuses every mentor, except MENTOR_ONLY_WRITES (left out of SCHOLAR_WRITE_PAIRS).
OTHER_WRITES = [p for p in matrix.SCHOLAR_WRITE_PAIRS if p != (NOTE_ROUTE, 'post')]


@pytest.mark.django_db
@pytest.mark.parametrize('route,method', OTHER_WRITES, ids=lambda v: v if isinstance(v, str) else None)
def test_every_other_scholar_write_still_refuses_every_mentor(world, route, method):
    got = {}
    for role in access_world.MENTOR_CALLERS:
        with _as(world, role):
            got[role] = world.call(role, route, method).status_code
    assert all(code in REFUSED for code in got.values()), f'{method.upper()} {route}: {got}'


def test_the_other_writes_are_served():
    assert len(OTHER_WRITES) == len(matrix.SCHOLAR_WRITE_PAIRS) - 1 and len(OTHER_WRITES) >= 7, OTHER_WRITES
    assert not {route for route, _ in OTHER_WRITES} & set(MENTOR_ONLY_WRITES), OTHER_WRITES


@pytest.mark.django_db
def test_nobody_changes_but_the_named_mentors_and_the_offer_equals_the_door(world):
    moved, broken = set(), {}
    for role in CALLERS:
        admin = getattr(world, role, None) if role not in ('anon', 'student_a', 'student_b', 'sponsor_a',
                                                           'sponsor_b') else None
        flags, note, staff_only = _read(world, role)
        before = _today(admin, world.app_a)
        now = note == 201
        if now != before or (flags is not None and flags[0] != before):
            moved.add(role)
        # served equals the door, for every caller
        if flags is None:
            if now or staff_only == 201:
                broken[role] = ('no file, yet a write', note, staff_only)
        elif flags != (now, staff_only == 201):
            broken[role] = (flags, note, staff_only)
        # a refusal is a refusal (never a 400 / 409 / 5xx for a caller with no right)
        if not now and note not in REFUSED:
            broken[role] = ('refused oddly', note)
        # today's writers keep the Staff only mark: the two flags agree for everyone but a mentor
        if role not in GAINED and flags is not None and flags[0] != flags[1]:
            broken[role] = ('Staff only differs from the note', flags)
    assert not broken, broken
    assert moved == set(GAINED), sorted(moved ^ set(GAINED))


@pytest.mark.django_db
def test_a_mentor_is_never_offered_or_allowed_staff_only(world):
    for role in GAINED:
        flags, note, staff_only = _read(world, role)
        assert (flags, note, staff_only) == ((True, False), 201, 400), (role, flags, note, staff_only)
