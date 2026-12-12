"""TD-921 (owner "921 ok", 6 Dec 2026): the per-case rules of "Manage applications" (`students.manage`), each
in ONE home, read by its door AND by the flag the case detail serves (`base.served_write_flags`), so the
cockpit never derives one.

The key itself is organisation-blind (`surface_gates.may_manage_applications`); each rule here adds the case's
fences, reusing the existing helpers (`base.org_allows`, `base.reads_application`). No referral field is
ever read.

IMPORT DIRECTION: this module imports `base` at load time; `base.served_write_flags` imports this one inside
the function. So `base` stays the leaf of the package and there is no cycle at import time.

The [H] extra-upload grant (TD-921 P3, `may_grant_uploads`) starts from the rule of `may_reopen`; since
TD-NEW-grant-button-closed-case (owner freeze exception, 12 Dec 2026) the assigned reviewer of an open case
holds it too ("Add reviewer, park it under the permission"), and a closed case serves it to nobody.
"""
from .. import surface_gates
from ..services import review_writes_closed
from ..staff_lifecycle import OPEN, case_stage
from .base import org_allows, reads_application


def may_reopen(admin, app):
    """Reopen a recorded decision, and cancel that reopen (`AdminReopenDecisionView`, `AdminCancelReopenView`;
    served as `can_reopen_decision`). Was super only; TD-921 widens it to the key's holders (owner "921 ok"):
    a super, or "Manage applications" in the case's own organisation by a caller who READS the case through
    the Applications page (`reads_application`). Review round 1 (L1): exactly what the doors admit, since
    every door first asks `_scoped_application` (403 with no B40 scope); the scholar-file read alone
    (`reads_case`) passes no door, so it serves no flag either. The QC send-back reopen is a different door,
    untouched."""
    if admin is None or app is None:
        return False
    if admin.is_super:
        return True
    return bool(surface_gates.may_manage_applications(admin) and org_allows(admin, app)
                and reads_application(admin, app))


def may_call_grant_uploads(admin, app):
    """WHO may use the allow-more-uploads door (`AdminAllowMoreUploadsView`: its 403). The rule of `may_reopen`
    (a super, or "Manage applications" in the case's own organisation by a caller who READS the case on the
    Applications page), OR, since TD-NEW-grant-button-closed-case (owner, 12 Dec 2026: "Add reviewer, park it
    under the permission"), a holder of "Review assigned students" (`review`) on a case ASSIGNED to them, in
    their own organisation, while the case is OPEN (`staff_lifecycle.case_stage`, the notion `may_write_case`
    reads; the reviewer's link is severed at the award). A reassigned case drops the old reviewer at once. QC
    (`qc`) alone grants nothing; a mentor gets nothing; no referral field is read; no new switch.
    Cheap checks first: no query is spent unless the caller is the assignee holding `review`."""
    if may_reopen(admin, app):
        return True
    return bool(admin is not None and app is not None and app.assigned_to_id == admin.id
                and admin.has_perm('review') and org_allows(admin, app) and case_stage(app) == OPEN)


def may_grant_uploads(admin, app):
    """May this admin allow a slot more uploads on this case NOW? Served as `can_grant_uploads` (TD-921 [H],
    closes TD-780): the door's caller rule (`may_call_grant_uploads`) and a case not closed
    (`services.review_writes_closed`, the door's 409 `case_closed`), so the cockpit draws nothing on a
    rejected or ended case, for a super too ("no use showing them only to deny later"). The per-slot answer
    (documents locked, cap used) is served by the door's GET (`slot_overview`, `can_grant`)."""
    return may_call_grant_uploads(admin, app) and not review_writes_closed(app)
