"""ACCESS-BY-SWITCHES S6c (TD-663): a LEFTOVER `finance` / `qc` row, met before D3 relabels it, is safe.

The S6c image may serve before `retire_legacy_labels` (D3) runs (`docs/plans/s6c-deploy-order.md`), so the code
reads a leftover row as its successor (`staff_permissions.label_of`): an `admin` / `reviewer` with its STORED
keys, never more. Proved on every door `test_access_matrix` sweeps (its world, its routes, its bodies), for the
access world's `finance_a` and `qc_a`, in three shapes that must answer EXACTLY alike:
  * as the world makes them (NULL keys: the shape `test_access` holds to the manifest);
  * as D1 left every team row in production: the keys written out as the list the label read
    (`LEGACY_PRESETS`), the label still retired (the S6c image before D3);
  * the same row once D3 has relabelled it (`label_of`), the keys untouched.
So there is no lockout before D3 and no gain from it. (`test_access_matrix.test_access` holds the same two rows to
their manifest columns, unchanged by S6c, so neither moved against what they held before S6c either.)
"""
import pytest
from django.core.cache import cache
from django.db import transaction

from apps.courses import staff_permissions as sp
from apps.courses.models import PartnerAdmin
from apps.scholarship.tests import test_access_matrix as matrix

#: The access matrix's routes and its module-scoped world (one build for this module too).
PAIRS, world = matrix.PAIRS, matrix.world

LEFTOVER = ('finance_a', 'qc_a')


SHAPES = ('as built', 'D1 list', 'after D3')


def _code(world, role, route, method, shape):
    cache.clear()
    with transaction.atomic():
        row = getattr(world, role)
        rows = PartnerAdmin.objects.filter(pk=row.pk, role=row.role)
        if shape != 'as built':
            assert rows.update(permissions=list(sp.LEGACY_PRESETS[row.role])) == 1
        if shape == 'after D3':
            assert rows.update(role=sp.label_of(row.role)) == 1
        code = world.call(role, route, method).status_code
        transaction.set_rollback(True)
    return code


@pytest.mark.django_db
def test_the_leftover_rows_are_what_they_say(world):
    assert {getattr(world, r).role for r in LEFTOVER} == set(sp.LEGACY_LABELS)
    assert all(getattr(world, r).permissions is None for r in LEFTOVER)   # the D1 list is written per call


@pytest.mark.django_db
@pytest.mark.parametrize('route,method', PAIRS, ids=lambda v: v if isinstance(v, str) else None)
def test_a_leftover_row_answers_as_its_relabelled_self(world, route, method):
    got = {role: tuple(_code(world, role, route, method, shape) for shape in SHAPES) for role in LEFTOVER}
    moved = {role: dict(zip(SHAPES, codes)) for role, codes in got.items() if len(set(codes)) != 1}
    assert not moved, f'{method.upper()} {route}: a leftover row answers differently across D1 / D3: {moved}'


@pytest.mark.django_db
@pytest.mark.parametrize('role', sorted(sp.LEGACY_LABELS))
def test_a_leftover_row_on_its_own_preset_is_not_custom(role):
    """Display only (S6c part 2d): a leftover row holding exactly what its retired label held (D1's list,
    `LEGACY_PRESETS`, plus the v2 part 0097 stored, `LEGACY_V2_PRESETS`) is not "Custom" and shows no chips; it is
    weighed against its own label, as at S6b, never against its successor's preset. A key beyond it is a chip."""
    from apps.courses import staff_permissions_v2 as v2
    from apps.scholarship.tests.factories import make_admin, make_org
    org = make_org()
    on_preset = [*sp.LEGACY_PRESETS[role], *v2.LEGACY_V2_PRESETS.get(role, ())]
    row = make_admin(role, owning_org=org, permissions=on_preset)
    assert row.permissions == on_preset                       # the factory stored exactly the list
    assert (sp.is_custom(row), sp.preset_diff(row)) == (False, ([], []))
    held = list(sp.resolve(row))
    row = make_admin(role, owning_org=org, permissions=[*on_preset, 'surveys.edit'])
    assert sp.is_custom(row) and sp.preset_diff(row) == (['surveys.edit'], [])
    assert list(sp.resolve(row)) == held                      # display only: the old keys are the same


@pytest.mark.django_db
def test_a_leftover_finance_row_may_mentor():
    """S6c (as built in part 2): `staff_mentor.eligible` reads the label through `label_of`, so a signed-in
    leftover `finance` row may mentor as the Admin it reads as (and a `qc` row as a Reviewer).
    Owner, 9 Dec 2026 (choice A): Admin is Admin. An ex-Finance person who reads as Admin may be added as a
    mentor by an org admin; nothing makes them one automatically. The 1 Nov 2026 'finance never mentors' rule
    ended with the Finance label."""
    from apps.scholarship import staff_mentor
    from apps.scholarship.tests.factories import make_admin, make_org
    org = make_org()
    for role in ('finance', 'qc'):
        assert staff_mentor.eligible(make_admin(role, owning_org=org)), role
