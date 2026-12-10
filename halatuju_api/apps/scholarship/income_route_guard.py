"""Request #88 Part 1 (fix 3, owner-approved): the income route may BECOME 'str' only while an STR
document is on file.

The student's "Do you have an STR document?" Yes used to set ``income_route='str'`` by itself, so a
family with no STR at all was put on a route whose one document they did not have. Yes now only opens
the STR upload; the route is saved once an STR is on file. This guard is the server half: the details
PATCH and (before consent) the Action Centre route switch refuse a CHANGE to 'str' with no live STR document.

What "on file" means (``document_snapshot.has_live_doc``): a LIVE STR document. A first STR upload
is created STAGED (``slot_writes.create_in_slot``, ``staged=True``) and goes live only when
``upload_read.judge`` promotes it after its read; a copy the read confirms as mismatched or
unreadable stays staged. So ``has_live_doc('str')`` is False while the read runs and for the whole
of a model outage: the guard refuses 'str' then and the route waits. The student's documents list
(live copies only) does not show the STR either, so the wizard does not try to save it before
then. Staged copies are NOT counted, on purpose.

Why not "``has_valid_str`` accepts it": whether a live STR is good enough (whose it is, which year,
Lulus or not) is already judged where it counts: the submission gate (``services/blockers.py``),
the verdict's STR precedence and the consent-time reconcile (``assignment.reconcile_income_route``)
all fall through to the salary evidence when the STR fails. This guard only asks the one question
the old Yes skipped: is there an STR at all.

After consent the guard does not apply to the Action Centre switch (``refuses_str_switch``): the
wizard is locked then, and the only STR upload doors (the ``income_proof_missing`` and
``str_not_current`` tasks) appear only once the route IS 'str', so refusing the switch would leave
a family with an STR no way to upload it. Part 2, Rule 3 (``income_route_follow``) keeps this guard
as it is: each income read or Remove now moves the route to what the documents show, so a tapped
'str' with no valid STR goes back to salary once salary papers are complete; refusing the tap after
consent would still close the only STR upload door.

It never touches an application already on 'str' (a PATCH that repeats 'str' is allowed), never moves
a route, and changes no stored data. Display and eligibility rules are unchanged.
"""
from .document_snapshot import has_live_doc

STR_NOT_ON_FILE = 'str_not_on_file'


def refuses_str_route(application, route) -> bool:
    """True when *route* would newly set 'str' and no live STR document is on file."""
    if route != 'str' or (getattr(application, 'income_route', '') or '') == 'str':
        return False
    return not has_live_doc(application, 'str')


def refuses_str_switch(application, route) -> bool:
    """The Action Centre switch: the same rule, but only before consent (status 'shortlisted').
    After consent, switching to 'str' behaves as before and opens the STR upload task."""
    if (getattr(application, 'status', '') or '') != 'shortlisted':
        return False
    return refuses_str_route(application, route)


def str_route_refusal() -> dict:
    """The 400 body. The web shows its own words for the code; the error text is for API readers."""
    return {'error': 'Upload an STR document before choosing the STR route.', 'code': STR_NOT_ON_FILE}
