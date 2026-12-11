"""TD-851 (2026-12-02, lead ruling): the access-matrix cell the assign fence moves, for `test_team_tables_matrix.py`.
Kept here so the matrix file does not grow.

`GET assignable-admins/` with no `for` lists staff names and emails. It used to answer every admin row that
passed sign-in; it now asks the per-case assign picker's own door first (`surface_gates.may_assign`, the
`students.edit` key). So every shape that read it (200 in the frozen BEFORE fixtures) without that key is now
refused at the door: 403. Who keeps it is the PERMISSION, not the role label: a super, and an organisation
admin whose stored list holds the key. The rows sign-in already refused (an inactive row, a mentor login, the
source user) were 403 and stay so.

`TD851_SHUT` is not trusted as typed: `td851_shut` derives the same set from `may_assign` on the built
people, and `test_the_declared_changes_are_what_staff_tables_says` holds the two equal.
"""

TD851_PROBE = 'GET api/v1/admin/scholarship/assignable-admins/'
#: The shapes that read the plain list before TD-851 and hold no `students.edit`.
TD851_SHUT = ('admin', 'admin_see_all_spending', 'finance', 'partner', 'qc', 'reviewer', 'reviewer_admin_keys',
              'reviewer_admin_keys_other_org', 'admin_mentor', 'finance_custom', 'qc_spending', 'reviewer_mentor',
              'reviewer_payments_check')


def td851_moved_cells(shape, before):
    """`{probe: status}` TD-851 moves for `shape`, from its BEFORE row (`before`)."""
    return {TD851_PROBE: 403} if shape in TD851_SHUT and before[TD851_PROBE] == 200 else {}


def td851_shut(people, before):
    """The shapes whose plain-list cell TD-851 moves, DERIVED: they read it before (200) and the assign
    door (`surface_gates.may_assign`) now refuses them. `people` is `{shape: PartnerAdmin}`, `before` the
    matrix's `{shape: BEFORE row}`."""
    from apps.scholarship import surface_gates
    return {shape for shape, person in people.items()
            if before[shape][TD851_PROBE] == 200 and not surface_gates.may_assign(person)}
