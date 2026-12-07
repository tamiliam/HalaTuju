"""TD-754 (2026-12-06): THE ONE WRITER and THE ONE READER of a student's "yes, they work".

Request #84 asks the student before a "working" tick the family details disagree with is saved
(`family.earner_tick_conflicts`, the one rule). The "yes" is stored here, in
`models.EarnerTickConfirmation`, with the disagreement the student was shown (``kind`` and
``occupations``), and the officer's warning (`family.earner_tick_warnings`) gains ``confirmed``.

WHAT THE STUDENT SAW (review round 1). The client sends, with each "yes", the ``kind`` and the
``occupations`` it displayed. The server stores that "yes" only when they equal the disagreement
the family details give NOW; otherwise (the details changed under the student's open page) the
"yes" is ignored, without an error, and the officer reads it as unconfirmed.

THE STALE RULE. A confirmation counts only while the family details still give the SAME
disagreement for that member (same ``kind``, same ``occupations`` in the same order). After the
family details change (the mother becomes "homemaker", or the guardian is now listed), the stored
"yes" no longer matches and the warning reads unconfirmed. The stored entry is NOT deleted by a
details change (only an untick, a switch to STR or a fresh "yes" rewrite it), so if the details
later return to exactly the disagreement the student confirmed, that old "yes" counts again: it
was a "yes" to that very disagreement. An untick drops the member's confirmation at once;
switching to the STR route drops them all, on every path (`services.assignment.switch_income_route`
calls the writer, so the silent switch at consent, `reconcile_income_route`, does too).

RACE-SAFE (review round 1). The writer runs in a transaction under the application row's lock and
re-reads the saved ticks, the family details and the stored row from the database (never the
caller's cached instance), so two saves at once merge their answers and never collide on the
row's unique key.

A WARNING's wording only: nothing that decides what is owed (the blockers, the verdict, the
income engine) reads this module or the model. Written only from the student's own two income
doors (`views/applications.py`: the details PATCH and the income-route switch), each of which has
already fenced the application to the signed-in student, and from the route switch they share.
"""
from django.db import transaction
from django.utils import timezone

from .family import WORKING_MEMBER_ROLES, earner_tick_conflicts
from .models import EarnerTickConfirmation, ScholarshipApplication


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
    ticked on the salary route, drop the rest, and record a fresh "yes" for each entry of
    *confirmed* (``[{'member', 'kind', 'occupations'}]``, what the student was SHOWN) whose member
    is ticked AND whose ``kind`` + ``occupations`` equal the disagreement the family details give
    now. Anything else in *confirmed* is ignored, without an error. Returns the stored ``members``.

    Under the application row's lock it reads everything afresh from the database, so a second
    save racing this one waits, then merges its own answers into what this one stored."""
    with transaction.atomic():
        fresh = ScholarshipApplication.objects.select_for_update().get(pk=application.pk)
        ticked = fresh.income_working_members if fresh.income_route == 'salary' else []
        ticked = [m for m in (ticked if isinstance(ticked, list) else []) if m in WORKING_MEMBER_ROLES]
        row = EarnerTickConfirmation.objects.filter(application_id=application.pk).first()
        members = {m: v for m, v in ((row.members if row else None) or {}).items() if m in ticked}
        conflicts = earner_tick_conflicts(fresh) if confirmed else {}
        now = timezone.now().isoformat()
        for c in confirmed:
            m = c.get('member') if isinstance(c, dict) else None
            if m in ticked and m in conflicts and _signature(c) == _signature(conflicts[m]):
                members[m] = {**_signature(conflicts[m]), 'confirmed_at': now}
        if row is None and not members:
            return {}
        if row is None:
            row = EarnerTickConfirmation(application_id=application.pk)
        if row.pk is None or row.members != members:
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
