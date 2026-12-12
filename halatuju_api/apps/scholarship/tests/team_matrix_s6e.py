"""S6e sprint part 1a-D (owner, 11 Dec 2026, docs/decisions.md): the access-matrix cells of the mentor's Growth
review door, for `test_team_tables_matrix.py`. Kept here so the matrix file does not grow.

`POST scholars/<pk>/development/<mid>/review/` (`AdminScholarGrowthReviewView`) is a NEW route, so NEW cells;
nobody's existing cell moves. Its door is the Growth tab's own (`_file_for`, then a mentor or
`development.view`), so it is DERIVED from the Growth tab GET: a shape that GET refuses (403) is refused here the
same way. Past the door, ONLY the scholar's CURRENT mentor may write (`mentor_desk.review_own_task`, the
`mentor_of` gate); everyone else is the one 404 — an admin, super or organisation admin (who keep their own
door, `AdminModuleScholarView` .../review/), a mentor who is not hers, another organisation's caller. The probe's
cells are 403 or 404 because (1) the 403s are DERIVED from the Growth tab GET (the same door refuses the same
shapes), and (2) the probe's scholar has NO mentor, so no matrix seat is its current mentor and every shape that
passes the door reads the one 404 (`access_world` maps `mid` to a real module, module_a, so the 404 is the mentor
gate, not a missing module): no shape of the matrix reaches the write. The positive path (the current mentor
past the fence) is pinned in `test_access_matrix.py` MENTOR_ONLY_WRITES and `test_s6e_mentor_growth_review.py`.

S6e part 1c (12 Dec 2026): My students' four routes (`admin/mentor/students/...`) are REMOVED, so their BEFORE
cells are RETIRED (`S6E_RETIRED`, listed in the matrix's `RETIRED_CELLS`; the fixtures are never regenerated) and
the console's `/admin/my-students` page leaves `PAGE_ENDPOINT` (the web's own declared move: `test/s6eMoves.ts`).
A mentor reads its scholars in Scholars, whose cells did not move.
"""

S6E_GROWTH_GET = 'GET api/v1/admin/scholarship/scholars/<int:pk>/development/'
S6E_REVIEW_POST = 'POST api/v1/admin/scholarship/scholars/<int:pk>/development/<int:mid>/review/'


def s6e_added_cells(row):
    """`{probe: status}` the review door adds, from the shape's expected row (`row`): the Growth GET's
    refusal, else 404 (passed the door; not this scholar's current mentor, or nothing to review)."""
    return {S6E_REVIEW_POST: 403 if row[S6E_GROWTH_GET] == 403 else 404}
#: S6e part 1c: the retired My students cells (each route removed; the Scholars equivalents are in decisions.md).
S6E_RETIRED = (
    'GET api/v1/admin/mentor/students/',
    'GET api/v1/admin/mentor/students/<int:pk>/',
    'GET api/v1/admin/mentor/students/<int:pk>/modules/<int:mid>/file/',
    'POST api/v1/admin/mentor/students/<int:pk>/sessions/',
)
