"""Permission slice P1 (owner rulings, 12 Dec 2026): the access-matrix cells the two moved doors change, for
`test_team_tables_matrix.py`. Kept here so the matrix file does not grow.

- TD-967: the Witness card's door (`PATCH applications/<pk>/witness/`) asks the Applications page's own
  `students.edit` (`surface_gates.may_work_students`), no longer Sources Change. A shape that passed the door
  with an empty body (400 `witness_org_required`) and holds no `students.edit` is now refused there: 403.
- TD-964 (ii): the Sources page's Remove (`POST source-users/<pk>/revoke/`) asks Sources Change, no longer
  Invitations Change. A shape refused at the door before (403) that holds `sources.edit` now passes it and
  meets the lookup (the probe's id names no source user): 404.
- P1 fix round 1: the witness door now asks the Applications page's own case-write gate FIRST
  (`_require_app_write`, as the sibling `students.edit` writes do), then the key. A shape outside the probe
  case's organisation fence that the key refused before (403) now meets the fence first: 404
  (`P1_FENCE_FIRST`). Same-organisation shapes out of write scope are refused 403, as before.
- The card's choices are a NEW read on the witness route (`GET`), the same door as the PATCH: 200 where the
  PATCH answers 400 (passed the door, empty body), else the PATCH's refusal.

Both moves land on the same people: the `admin`-label shapes, whose preset holds `sources.edit` and not
`students.edit`. `p1_moved_shapes` reads that off the two doors, and `test_perm_p1_gates.TestMatrixDeclarationIsDerived`
checks that of the stock labels only the `admin` preset is moved.
"""

P1_WITNESS = 'PATCH api/v1/admin/scholarship/applications/<int:pk>/witness/'
P1_WITNESS_GET = 'GET api/v1/admin/scholarship/applications/<int:pk>/witness/'
P1_REVOKE = 'POST api/v1/admin/source-users/<int:pk>/revoke/'
#: The matrix shapes that hold `sources.edit` and not `students.edit`.
P1_MOVED = ('admin', 'admin_mentor', 'admin_see_all_spending')
#: The matrix shapes outside the probe case's organisation fence (`_org_allows` false) and without
#: `students.edit`: refused by the key before (403), now by the case-write gate's fence (404).
P1_FENCE_FIRST = ('partner', 'reviewer_admin_keys_other_org')


def p1_moved_cells(shape, before):
    """`{probe: status}` P1 moves for `shape`, from its BEFORE row (`before`)."""
    if shape in P1_FENCE_FIRST and before[P1_WITNESS] == 403:
        return {P1_WITNESS: 404}
    if shape not in P1_MOVED:
        return {}
    cells = {}
    if before[P1_WITNESS] == 400:
        cells[P1_WITNESS] = 403
    if before[P1_REVOKE] == 403:
        cells[P1_REVOKE] = 404
    return cells


def p1_added_cells(row):
    """The new GET's cell, read off the row's (already moved) PATCH cell: same door, no body to refuse."""
    return {P1_WITNESS_GET: 200 if row[P1_WITNESS] == 400 else row[P1_WITNESS]}


def p1_moved_shapes(people):
    """`P1_MOVED`, DERIVED from the doors: an active person who holds Sources Change and not the Applications
    page's Change. `people` is `{shape: PartnerAdmin}`."""
    from apps.scholarship import surface_gates
    from apps.scholarship.views_admin.sources import _SourcesBase
    return {shape for shape, person in people.items()
            if person.is_active and _SourcesBase.may_open(person) and not surface_gates.may_work_students(person)}
