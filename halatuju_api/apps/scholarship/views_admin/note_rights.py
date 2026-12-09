"""The scholar-file activity-note rule (S5), moved out of `base.py` (file size limit) with no change.

`base.note_rights` still works: `base` re-exports it. The two base helpers it asks are imported inside
the function, since `base` imports this module.
"""
from collections import namedtuple


#: `note_rights`' default: look the caller's mentoring up. `_ScholarsBase._file_for` passes the row it found.
LOOK_UP = object()
#: `note_rights`' answer; `assignment` is set only when the right comes from the mentoring.
NoteRights = namedtuple('NoteRights', 'kinds may_mark_staff_only assignment', defaults=(None,))


def note_rights(admin, app, *, assignment=LOOK_UP):
    """May this caller add to this scholar's activity log, and of what shape? THE ONE RULE (S5, owner
    3 Dec: Q1 = B, Q2, Q3, Q5); the activity POST asks it and the file serves it. "Manage scholar files"
    (`may_write_file`, asked first: no mentor query): every manual kind and "Staff only". Else the
    MENTOR OF THIS SCHOLAR NOW (`mentor_desk.assignment_for`; any login, a View scholars holder too, Q5),
    own organisation: a plain `note`, never "Staff only"; it stops when the mentoring ends. Else nothing.
    No role label is read here directly; the mentor test reuses `mentors_now`, which still reads the legacy
    label (the existing KIND read, retired at S6/S6b)."""
    from ..models.activity import MANUAL_KINDS
    from .base import may_write_file, org_allows
    if may_write_file(admin, app):
        return NoteRights(MANUAL_KINDS, True)
    if admin is None or app is None or not org_allows(admin, app):
        return NoteRights((), False)
    if assignment is LOOK_UP:
        from ..mentor_desk import assignment_for   # in the function: mentor_desk imports the scholar rules
        assignment = assignment_for(admin, app.pk)
    if assignment is not None and assignment.application_id == app.pk:
        # S6d (owner Q6, TD-919): "Add activity notes" acts ON TOP OF the assignment; reading stays the role's.
        # Read before any row lock: a note racing a switch-off may be saved once more (accepted, review 2).
        from apps.courses.public import staff_permissions as sp
        if not sp.mentor_may(admin, sp.MENTOR_NOTES):
            return NoteRights((), False)
        return NoteRights(('note',), False, assignment)
    return NoteRights((), False)
