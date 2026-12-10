"""TD-921 (owner "921 ok", 6 Dec 2026): the per-case rules of "Manage applications" (`students.manage`), each
in ONE home, read by its door AND by the flag the case detail serves (`base.served_write_flags`), so the
cockpit never derives one.

The key itself is organisation-blind (`surface_gates.may_manage_applications`); each rule here adds the case's
fences, reusing the existing helpers (`base.org_allows`, `base.reads_application`). No referral field is
ever read.

IMPORT DIRECTION: this module imports `base` at load time; `base.served_write_flags` imports this one inside
the function. So `base` stays the leaf of the package and there is no cycle at import time.

The [H] extra-upload grant (TD-921 P3, `may_grant_uploads`) shares the rule of `may_reopen`.
"""
from .. import surface_gates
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


def may_grant_uploads(admin, app):
    """Allow a document slot more uploads (`AdminAllowMoreUploadsView`; served as `can_grant_uploads`; TD-921
    [H], closes TD-780). The same rule as `may_reopen`: a super, or "Manage applications" in the case's own
    organisation by a caller who READS the case on the Applications page. QC and an assigned reviewer
    without the key are refused."""
    return may_reopen(admin, app)
