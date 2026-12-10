"""Request #88 Part 2, Rule 3 (owner, 2026-12-07): the income route follows the documents.

The route (STR or salary) is an internal arrangement; consent plays no part in it. The same check
runs at consent (``services.reconcile_income_route``, which calls ``align_route_to_documents``) and
each time an income document finishes reading or is removed (``follow_documents``), at EVERY stage:
before and after consent, with a reviewer, reopened.

THE RULE (``align_route_to_documents``), one home:
  - a valid household STR on file (``household_str_status``) -> STR (both hold: STR, the stronger
    case wins, STR preferred);
  - else complete salary documents -> salary;
  - neither -> no change (an empty route stays empty).
"Complete salary documents" is the submission gate's own reading (one complete, matched cluster,
``member_cluster_complete`` + ``cluster_income_matched``) over the earners the salary route would
read: the earners named in the student's story on a case that works its list out
(``family_earners.derives`` for the salary route), the FROZEN list on a stamped row whatever the
current route (``family_earners.frozen_earners_as_if_salary``: on a stamped STR row the engine
reads nobody, so without it such a row could never come back to salary), else
``effective_working_members(any_route=True)`` as at consent before this rule.

A switch goes through ``services.switch_income_route``: the same ``income_route_switch`` log line as
consent's switch, the asks re-synced (each actionable ask emails as usual, owner 3c, 2026-12-09),
no email about the switch itself, never a status change and never an un-submit.

``follow_documents`` adds the safety around it: only for the income documents below; a no-op on a
finished case (closed, rejected, withdrawn, expired), at or past award, and on a decided case not
reopened (``recommended``; ``interviewed`` with no open reopen); the application row is
locked (``select_for_update``) and read fresh; not re-entrant (a switch that re-syncs asks never
runs the check again); and it never raises into a document read or a Remove (logged, then carry on).
"""
import logging
from contextvars import ContextVar

logger = logging.getLogger(__name__)

#: The documents whose read or removal can move the route: the STR, the earner's card and income
#: papers, and the papers that link an earner to the student.
ROUTE_FOLLOW_DOC_TYPES = frozenset({
    'str', 'parent_ic', 'salary_slip', 'epf', 'income_support_doc', 'birth_certificate',
    'guardianship_letter',
})

_FOLLOWING = ContextVar('income_route_following', default=False)


def _earners_if_salary(application):
    """The earners the salary route would read on this row (see the module note)."""
    from .family_earners import derives, earners_frozen, evidence_roles, frozen_earners_as_if_salary
    from .income_engine import effective_working_members
    if earners_frozen(application):
        return frozen_earners_as_if_salary(application)
    if derives(application, route='salary'):
        return evidence_roles(application)
    return effective_working_members(application, any_route=True)


def align_route_to_documents(application, *, by='auto'):
    """Move ``income_route`` to what the documents show (the rule in the module note). Returns the
    resulting route. Idempotent; writes only through ``switch_income_route``."""
    from .income_engine import cluster_income_matched, household_str_status, member_cluster_complete
    from .services import assignment
    route = (getattr(application, 'income_route', '') or '').strip()
    str_grade, str_member = household_str_status(application)
    if str_grade is not None:
        if route != 'str':
            assignment.switch_income_route(application, route='str', earner=str_member or '', by=by)
        return 'str'
    earners = _earners_if_salary(application)
    complete = [m for m in earners
                if member_cluster_complete(application, m) and cluster_income_matched(application, m)]
    if complete and route != 'salary':
        # Every earner goes with the switch, not only the complete ones (review R3 round 1, S1): an
        # earner whose papers are still missing stays in the household and keeps the ask for them.
        assignment.switch_income_route(application, route='salary', members=earners, by=by)
        return 'salary'
    return route


def _skips(row):
    """Finished, at or past award, or DECIDED and not reopened (review R3 round 1, B1). Decided =
    ``recommended`` (QC accepted) or ``interviewed`` (the verdict is in, awaiting QC). A reopen moves
    ``recommended`` back to ``interviewed`` and ``interviewed`` to ``interviewing`` with an OPEN reopen
    row, so a reopened case is still followed (3b) and a decided one keeps the route it was decided on
    (the cases ``reextract_documents`` and the rejudge leave alone)."""
    from .closure import POST_AWARD_STATUSES
    from .family import DECIDED_STATUSES
    from .reopen import open_reopen
    from .services.apply_gate import FINISHED_STATUSES
    status = row.status or ''
    if status in FINISHED_STATUSES or status in POST_AWARD_STATUSES or status in DECIDED_STATUSES:
        return True
    return status == 'interviewed' and open_reopen(row) is None


def follow_documents(application, doc_type, *, by='auto_documents'):
    """The hook: an income document of ``doc_type`` finished reading or was removed. Runs the rule
    on the locked, fresh row and copies a moved route back onto ``application``. Never raises."""
    if doc_type not in ROUTE_FOLLOW_DOC_TYPES or _FOLLOWING.get() or application is None:
        return
    from django.db import transaction
    from .models import ScholarshipApplication
    token = _FOLLOWING.set(True)
    try:
        with transaction.atomic():
            row = ScholarshipApplication.objects.select_for_update().filter(pk=application.pk).first()
            if row is None or _skips(row):
                return
            before = row.income_route
            align_route_to_documents(row, by=by)
        if row.income_route != before:
            for field in ('income_route', 'income_earner', 'income_working_members'):
                setattr(application, field, getattr(row, field))
    except Exception:
        logger.exception('income_route_follow failed app=%s doc_type=%s', application.pk, doc_type)
    finally:
        _FOLLOWING.reset(token)
