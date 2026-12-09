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
