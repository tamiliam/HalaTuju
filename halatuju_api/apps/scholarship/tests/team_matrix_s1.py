"""Sprint S1 (owner 2026-11-09): the access-matrix cells the Scholars key moves, for `test_team_tables_matrix.py`.

Kept here so the matrix file (near its 600-line mark) does not grow. Brief
`docs/plans/2026-11-09-s1-scholars-access.md`; decisions.md "S1".

S1-c: the Scholars door is its own key, `scholars`. `review`, `qc` and `see_all` alone no longer open it, so
every shape that read the list by one of those (the qc and reviewer presets, a finance row holding `review`,
a reviewer holding `payments_check`, a reviewer who also mentors) is now refused at the door: 403 on the
list, the file, every tab and every write. The one exception is the mentoring ACTION route: the probe's
action is `x`, which the view answers 404 before it asks who is knocking, exactly as before.

S1-g: the saved rows holding `see_all` gain `scholars` in the data migration, so the matrix's shapes that
hold `see_all` are written in their post-migration state (`SHAPES`) and none of their cells moves. The
admin preset (S1-a) holds it, so the `admin` label's shapes move nowhere either.

S1b (S1-h): a MENTOR reads Scholars — their CURRENT students only, read-only. The matrix's mentor shapes
(a mentor login; a reviewer who mentors, without `scholars`) have no student, so the list answers 200 (empty)
and every per-scholar read 404, the one answer for "not your student". The reviewer who mentors passes
`get_admin` on every method, so their writes are 404 too (`_file_for` asks "your student?" first); a mentor
login's writes stay 403 (`get_admin`, `mentor_methods = ('get',)`). A mentor who holds `scholars` (the
org admin and admin who mentor) reads the whole organisation and moves nowhere.

S1 review should-fix 1 ADDS one route, the Growth tab's task-file door
(`scholars/<pk>/development/<mid>/file/`). It is the Growth tab's own fence and readers, so its cell is the
Growth tab's (after S1), except where the tab answers 200: the probe names no module, so the door says 404.

The web menu half (`MenuAndEndpointAgree`) hides the Scholars row from exactly the same shapes and offers
it to the mentors (`teamTablesMatrix.test.ts`, `s1Moves.ts`).

S5 (owner 3 Dec, Q1 = B): a mentor login's activity POST is opted in (a plain note on a CURRENT student), so
the probe, no student of theirs, answers 404 like the reads. Every other write of theirs stays 403.

S6e review 1 (owner): a mentor login's meeting POST from Scholars is opted in the same way (their CURRENT
scholar only), so that probe answers 404 too.
"""

SCHOLARS_PREFIX = 'api/v1/admin/scholarship/scholars/'
#: The action route answers an unknown action (the probe's `x`) 404 before its door.
S1_ACTION_ROUTE = 'POST api/v1/admin/scholarship/scholars/<int:pk>/mentoring/<str:action>/'
#: The shapes the Scholars door now refuses (S1-c).
S1_SHUT = ('qc', 'reviewer', 'finance_custom', 'reviewer_payments_check')
#: The shapes that read Scholars as a mentor (S1-h): (shape, whether their writes reach `_file_for`).
S1B_MENTORS = {'mentor': False, 'reviewer_mentor': True}
S1_LIST = 'GET api/v1/admin/scholarship/scholars/'
S1_WEB_PAGE = '/admin/scholars'
S1_GROWTH = 'GET api/v1/admin/scholarship/scholars/<int:pk>/development/'
S1_GROWTH_FILE = 'GET api/v1/admin/scholarship/scholars/<int:pk>/development/<int:mid>/file/'
#: S5: the one write a mentor login's call reaches (`mentor_methods = ('get', 'post')`).
S5_NOTE = 'POST api/v1/admin/scholarship/scholars/<int:pk>/activity/'
#: S6e review 1: the meeting log a mentor login's call reaches (`mentor_methods = ('post',)`).
S6E_MEETING = 'POST api/v1/admin/scholarship/scholars/<int:pk>/mentoring/sessions/'


def _s1b_mentor_cells(shape, before):
    out = {}
    for p in before:
        method, path = p.split(' ', 1)
        if not path.startswith(SCHOLARS_PREFIX):
            continue
        if p == S1_LIST:
            out[p] = 200
        elif method == 'GET' or S1B_MENTORS[shape] or p in (S5_NOTE, S6E_MEETING):
            out[p] = 404
    return out


def _s1_moved(shape, before):
    if shape in S1B_MENTORS:
        return _s1b_mentor_cells(shape, before)
    if shape not in S1_SHUT:
        return {}
    return {p: (404 if p == S1_ACTION_ROUTE else 403)
            for p in before if p.split(' ', 1)[1].startswith(SCHOLARS_PREFIX)}


def s1_moved_cells(shape, before):
    """`{probe: status}` S1 moves (and adds) for `shape`, from its BEFORE row (`before`)."""
    moved = _s1_moved(shape, before)
    growth = moved.get(S1_GROWTH, before[S1_GROWTH])
    return {**moved, S1_GROWTH_FILE: 404 if growth == 200 else growth}


def s1_web_shown(shape, href, shown):
    """Whether the console offers `href` to `shape` after S1 (the Scholars row is shut exactly where the
    endpoint is, and offered to the mentors, S1b)."""
    if href != S1_WEB_PAGE:
        return shown
    return False if shape in S1_SHUT else (True if shape in S1B_MENTORS else shown)
