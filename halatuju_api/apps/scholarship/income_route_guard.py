"""Request #88 Part 1 (fix 3, owner-approved): the income route may BECOME 'str' only while an STR
document is on file.

The student's "Do you have an STR document?" Yes used to set ``income_route='str'`` by itself, so a
family with no STR at all was put on a route whose one document they did not have. Yes now only opens
the STR upload; the route is saved once an STR is on file. This guard is the server half: the details
PATCH and the Action Centre route switch refuse a CHANGE to 'str' with no live STR document.

Why "on file" (``document_snapshot.has_live_doc``) and not "``has_valid_str`` accepts it":
- An STR is read after upload, so an "accepted" test would refuse the route in the seconds (or, in a
  model outage, the hours) between the upload and the read, and the family would be stuck on a route
  they did not choose.
- Whether an STR is good enough is already judged where it counts: the submission gate
  (``services/blockers.py``), the verdict's STR precedence and the consent-time reconcile
  (``assignment.reconcile_income_route``) all fall through to the salary evidence when the STR fails.
  This guard only asks the one question the old Yes skipped: is there an STR at all.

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


def str_route_refusal() -> dict:
    """The 400 body. The web shows its own words for the code; the error text is for API readers."""
    return {'error': 'Upload an STR document before choosing the STR route.', 'code': STR_NOT_ON_FILE}
