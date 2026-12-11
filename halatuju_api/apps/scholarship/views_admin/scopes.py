"""The admin READ scopes: who reads the Applications list (`b40_scope`) and the Scholars page
(`scholars_scope`, `holds_scholars_key`). Moved verbatim from `views_admin/base.py` (TD-921 P0,
moves only); `base.py` imports them back, so `views_admin.base.b40_scope` etc. still resolve.
A leaf: imports nothing from this package at module level.
"""


def b40_scope(admin):
    """B40 Applications access by PERMISSION (request #39 Sprint 3; the presets give exactly
    what the roles gave before — `apps/courses/tests/test_permission_presets.py`):
      'all'      — `see_all` (super, admin, qc, org_admin): every application in scope, read
      'assigned' — `review` without `see_all` (reviewer): only the applicants assigned to them
      'none'     — neither (partner, finance): B40 is not their page
    'all' is org-fenced downstream by _org_scoped/_org_allows (super global; the rest
    see only their own org). WHILE A CASE IS OPEN `qc` holders are org-wide WRITERS via
    `may_write_case` (review-all within their org); a plain `see_all` stays assigned-only for
    writes. After the award neither `qc` nor the assignment writes (POST-AWARD-CUT, 2026-11-17).

    The `finance` PRESET is 'none' BY DECISION (role matrix 2026-07-23): it never sees an
    applicant file, document, income figure or verdict; its only student data is the
    Payments funding-summary allowlist, which does not read this scope. ⚠ A Finance person
    GIVEN `review` reads the files of the students ASSIGNED to them, and nothing else (owner,
    2026-10-19, open question 1 — reachable only once a permission set is saved).
    """
    if admin is None:
        return 'none'
    # Team tables T5b: `qc` is self-sufficient — it reads ALL (`qc` brings `see_all` in `resolve`,
    # `staff_permissions.IMPLIES`; named here too so this door never hangs on that one line).
    if admin.has_perm('see_all') or admin.has_perm('qc'):
        return 'all'
    if admin.has_perm('review'):
        return 'assigned'
    return 'none'


def scholars_scope(admin):
    """Who reads the SCHOLARS page and a scholar's file (sprint S1, owner 2026-11-09). Its own key,
    no longer the Applications rule (`b40_scope`, which is unchanged):
      'all'    — a super, or the `scholars` key (the admin preset, the lead tier, or a saved set
                 naming it): every scholar in their own organisation (a super: every organisation).
                 It WINS over 'mentor': a holder who also mentors reads the whole organisation;
      'mentor' — a mentor login, or a staff member mentoring now (`mentor_desk.mentor_of`, S1-h):
                 ONLY their CURRENT students (`mentor_desk.current_assignments`), read-only;
      'none'   — everyone else: `review`, `qc` and `see_all` alone open nothing here (403).
    Across organisations the answer is 404, downstream (`_org_allows`). ⚠ NO ROLE LABEL IS READ
    (`test_role_is_display_only.py`): the key, then the mentor record."""
    if holds_scholars_key(admin):
        return 'all'
    if admin is None:
        return 'none'
    from ..mentor_desk import mentor_of      # in the function: mentor_desk imports the scholar rules
    if mentor_of(admin) is not None:
        return 'mentor'
    return 'none'


def holds_scholars_key(admin):
    """`scholars_scope(admin) == 'all'` without the mentor lookup (a mentor is never 'all'), so a
    write test asked on every case detail costs no query. S4: "View scholars", read as the v2
    `scholars.view` (`staff_tables.opens`), so "Manage scholar files" (which implies it) always reads too."""
    from .. import surface_gates
    return admin is not None and surface_gates.may_view_scholars(admin)
