"""TD-965 B2 and review round 1 (owner, 13 Dec 2026: "An admin has been given Team view. The person should be able
to view six tabs, but cannot change/edit anything."): the access-matrix cells for `test_team_tables_matrix.py`.
Kept here so the matrix file does not grow.

The Team page's reads all ask Team View (`team.view`) alone now: the Members list (`GET admin/staff/`) and the
Admins list (`GET admin/admins/`) on `team_roster` (was + `mentoring.view`), the Mentors list and a mentor's page
(`GET admin/mentors/`, `/<id>/`) on `mentors_read` (was `mentoring.view`, B2). So each answers exactly as the
Reviewers list beside them (`GET admin/reviewers/`, `team_read`, Team View since round 1; its holders did not
move: every shape holding `team.view` holds `invitations.view`). The probe's mentor has no login (T3): a reader
meets 404 on the mentor's page, the organisation fence too. Nobody gains a write.
"""

B2_SAME_AS = 'GET api/v1/admin/reviewers/'
B2_LISTS = ('GET api/v1/admin/admins/', 'GET api/v1/admin/staff/', 'GET api/v1/admin/mentors/')
B2_MENTOR_PAGE = 'GET api/v1/admin/mentors/<int:pk>/'


def b2_moved_cells(row):
    """The Team page's lists read as its Reviewers list does; a mentor's page is 404 for a reader (no login)."""
    if B2_SAME_AS not in row:
        return {}
    read = row[B2_SAME_AS]
    cells = {p: read for p in B2_LISTS if p in row}
    if B2_MENTOR_PAGE in row:
        cells[B2_MENTOR_PAGE] = 404 if read == 200 else read
    return cells
