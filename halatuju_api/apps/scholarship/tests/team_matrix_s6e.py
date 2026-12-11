"""S6e sprint part 1a-D (owner, 11 Dec 2026, docs/decisions.md): the access-matrix cells of the mentor's Growth
review door, for `test_team_tables_matrix.py`. Kept here so the matrix file does not grow.

`POST scholars/<pk>/development/<mid>/review/` (`AdminScholarGrowthReviewView`) is a NEW route, so NEW cells;
nobody's existing cell moves. Its door is the Growth tab's own (`_file_for`, then a mentor or
`development.view`), so it is DERIVED from the Growth tab GET: a shape that GET refuses (403) is refused here the
same way. Past the door, ONLY the scholar's CURRENT mentor may write (`mentor_desk.review_own_task`, the
`mentor_of` gate); everyone else is the one 404 — an admin, super or organisation admin (who keep their own
door, `AdminModuleScholarView` .../review/), a mentor who is not hers, another organisation's caller. The probe's
application is a submitted case with no mentor and the module id is missing, so every shape that passes the
door reads 404: no shape of the matrix reaches the write. The current mentor's 200 is pinned where a mentored
scholar exists (`test_s6e_mentor_growth_review.py`; `test_access_matrix.py` MENTOR_ONLY_WRITES).
"""

S6E_GROWTH_GET = 'GET api/v1/admin/scholarship/scholars/<int:pk>/development/'
S6E_REVIEW_POST = 'POST api/v1/admin/scholarship/scholars/<int:pk>/development/<int:mid>/review/'


def s6e_added_cells(row):
    """`{probe: status}` the review door adds, from the shape's expected row (`row`): the Growth GET's
    refusal, else 404 (passed the door; not this scholar's current mentor, or nothing to review)."""
    return {S6E_REVIEW_POST: 403 if row[S6E_GROWTH_GET] == 403 else 404}
