"""TD-754 (2026-12-06): THE ONE WRITER and THE ONE READER of a student's "yes, they work".

Request #84 asks the student before a "working" tick the family details disagree with is saved
(`family.earner_tick_conflicts`, the one rule). The "yes" is stored here, in
`models.EarnerTickConfirmation`, with the disagreement the student was shown (``kind`` and
``occupations``), and the officer's warning (`family.earner_tick_warnings`) gains ``confirmed``.

THE STALE RULE. A confirmation counts only while the family details still give the SAME
disagreement for that member (same ``kind``, same ``occupations`` in the same order). After the
family details change (the mother becomes "homemaker", or the guardian is now listed), the stored
"yes" no longer matches and the warning reads unconfirmed until the student is asked again. An
untick drops the member's confirmation at once; switching to the STR route drops them all.

A WARNING's wording only: nothing that decides what is owed (the blockers, the verdict, the
income engine) reads this module or the model. Written only from the student's own two income
doors (`views/applications.py`: the details PATCH and the income-route switch), each of which has
already fenced the application to the signed-in student.
"""
from django.utils import timezone

from .family import WORKING_MEMBER_ROLES, earner_tick_conflicts
from .models import EarnerTickConfirmation


def _confirmation_row(application):
    """The application's confirmation row, or None. Reads the ``select_related`` cache when the
    caller joined it (the officer detail does), so it costs no query there."""
    try:
        return application.earner_tick_confirmation
    except EarnerTickConfirmation.DoesNotExist:
        return None


def _signature(conflict):
    """What a confirmation is a confirmation OF: the kind and the occupations, in listing order."""
    return {'kind': conflict.get('kind', ''), 'occupations': list(conflict.get('occupations') or [])}


def sync_confirmations(application, confirmed=()):
    """After the student's ticks (or route) were saved: keep the stored "yes" for members still
    ticked on the salary route, drop the rest, and record a fresh "yes" for each member in
    *confirmed* that is ticked AND the family details disagree with now (anything else in
    *confirmed* is ignored: there is nothing to confirm). Returns the stored ``members`` dict."""
    ticked = application.income_working_members if application.income_route == 'salary' else []
    ticked = [m for m in (ticked if isinstance(ticked, list) else []) if m in WORKING_MEMBER_ROLES]
    row = _confirmation_row(application)
    members = {m: v for m, v in ((row.members if row else None) or {}).items() if m in ticked}
    conflicts = earner_tick_conflicts(application) if confirmed else {}
    now = timezone.now().isoformat()
    for m in dict.fromkeys(confirmed):
        if m in ticked and m in conflicts:
            members[m] = {**_signature(conflicts[m]), 'confirmed_at': now}
    if row is None and not members:
        return {}
    if row is None:
        row = EarnerTickConfirmation(application=application)
    elif row.members == members:
        return members
    row.members = members
    row.save()
    application.earner_tick_confirmation = row
    return members


def mark_confirmed(warnings, application):
    """The officer's warnings, each with ``confirmed``: True only when the student said "yes" to
    THIS member against the SAME disagreement the family details give now (the stale rule)."""
    row = _confirmation_row(application)
    stored = (row.members if row else None) or {}
    out = []
    for w in warnings:
        saw = stored.get(w['member'])
        same = isinstance(saw, dict) and _signature(saw) == _signature(w)
        out.append({**w, 'confirmed': same})
    return out
