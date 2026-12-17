"""The people of a parent-IC question (TD-1104): one question per case, its people kept on the row.

The database keeps one system question per case per code (``uniq_system_resolution_per_code``), so
``earner_ic_missing`` and ``earner_ic_unreadable`` stay one row each and carry their people in ``params``:
``members`` (whom it asks about now) and ``asked_members`` (everyone it has ever named; an older row without it
has asked its ``members``). ``resolution.sync_resolution_items`` calls ``follow_ic_people`` for each that exists:

- an OPEN question names whoever the income check flags now, plus anyone it named whose IC read we still owe
  (``ic_busy_questions.busy_ic``). It adds a person only when the case may be asked and the check's line is not
  card-only (``CARD_ONLY``); adding one tells the student again. When nobody is left, it closes.
- a question the system or the student CLOSED opens again for a person it never named, on the same two terms.
  Never one she declined ("I don't have this"), one an officer waived, or one an officer closed by hand.

An upload, or a late read, closes the question or replaces her decline only when the file is the IC on file for
every person it names (``another_card_named``), so one parent's good card never answers for the other.
A question that names nobody (none is raised so) is left as it was.
"""
from django.utils import timezone

#: The system questions about a parent's IC that name their people.
IC_PEOPLE_CODES = ('earner_ic_missing', 'earner_ic_unreadable')
#: ``params`` key: everyone the question has ever named.
ASKED_MEMBERS = 'asked_members'


def _ic_people(value):
    return [m for m in value if isinstance(m, str) and m] if isinstance(value, (list, tuple)) else []


def _named_now(item):
    return _ic_people((item.params or {}).get('members'))


def _asked_ever(item):
    return _ic_people((item.params or {}).get(ASKED_MEMBERS)) or _named_now(item)


def another_card_named(application, item, doc) -> bool:
    """The question names a person whose IC on file is not this file (an untagged card is the STR earner's own)."""
    from .income_engine.identity_checks import _member_ic_doc
    cards = [_member_ic_doc(application, m) for m in (item.params or {}).get('members') or ()]
    return any(card is None or card.pk != doc.pk for card in cards)


def _set_people(item, people):
    asked = _asked_ever(item)
    item.params = {**(item.params or {}), 'members': people,
                   ASKED_MEMBERS: asked + [m for m in people if m not in asked]}


def _follow_open(application, item, flagged, may_add) -> bool:
    """Name the open question's people again; True when it now asks about someone it never named."""
    from .ic_busy_questions import busy_ic
    named = _named_now(item)
    if not named:
        return False
    people = [m for m in named if m in flagged or busy_ic(application, m)]
    if may_add:
        people += [m for m in flagged if m not in named]
    if people == named:
        return False
    if not people:
        item.status, item.resolved_by, item.resolved_at = 'resolved', 'system', timezone.now()
        item.save(update_fields=['status', 'resolved_by', 'resolved_at'])
        return False
    new = [m for m in people if m not in _asked_ever(item)]
    _set_people(item, people)
    item.save(update_fields=['params'])
    return bool(new)


def _reopen(item, flagged) -> bool:
    """Open a closed question again for a person it never named; True when it did."""
    from .optional_asks import is_declined
    if item.status != 'resolved' or item.resolved_by not in ('system', 'student') or is_declined(item):
        return False
    asked = _asked_ever(item)
    if not asked or all(m in asked for m in flagged):
        return False
    _set_people(item, list(flagged))
    item.status, item.resolved_by, item.resolved_at, item.resolution_doc = 'open', '', None, None
    item.save(update_fields=['status', 'resolved_by', 'resolved_at', 'resolution_doc', 'params'])
    return True


def follow_ic_people(application, existing, wanted, may_ask) -> set:
    """Bring each parent-IC question's people up to date (see the module note). ``existing`` = {code: the system
    item}, ``wanted`` = the sync's tickets (busy people already left out). Returns the codes that now ask about
    someone new, for the caller to announce."""
    from .income_open_reason import CARD_ONLY
    raised = set()
    for code in IC_PEOPLE_CODES:
        item = existing.get(code)
        if item is None:
            continue
        info = wanted.get(code) or {}
        flagged = _ic_people((info.get('params') or {}).get('members'))
        may_add = may_ask and code in wanted and not info.get(CARD_ONLY)
        if item.status == 'open':
            asks_new = _follow_open(application, item, flagged, may_add)
        else:
            asks_new = may_add and _reopen(item, flagged)
        if asks_new:
            raised.add(code)
    return raised
