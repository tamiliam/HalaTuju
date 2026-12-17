"""The people of a parent-IC question (TD-1104): one question per case, its people kept on the row.

The database keeps one system question per case per code (``uniq_system_resolution_per_code``), so
``earner_ic_missing`` and ``earner_ic_unreadable`` stay one row each and carry their people in ``params``:
``members`` (whom it asks about now) and ``asked_members`` (everyone it has ever named; an older row without it
has asked its ``members``). ``resolution.sync_resolution_items`` calls ``follow_ic_people`` for each that exists:

- an OPEN question names whoever the income check flags now, plus anyone it named whose IC read we still owe
  (``ic_busy_questions.busy_ic``). It adds a person only when the case may be asked and the check's line is not
  card-only (``CARD_ONLY``), and only a person it never named whose card is not ours to read (a read we owe, or
  one our read service failed on: not hers to send again). When nobody is left, it closes.
- a question the system or the student CLOSED opens again, on the same terms, for those new people only: never
  again for one who already answered. Never one she declined ("I don't have this"), one an officer waived, or
  one an officer closed by hand.

Adding a person asks her for real: the question drops the tries and the "our team is checking" hold the people
before her earned (``_fresh_params``), and the student is told again. Every write holds only while the row is as
the sync read it (open, or closed by the system or the student and not declined), so an answer on another request
in between is never overwritten.

An upload, or a late read, closes the question or replaces her decline only when the file is the IC on file for
every person it names (``another_card_named``), so one parent's good card never answers for the other. A file that
the upload matcher accepts for some of them only lets those people go (``answers_everyone``): a Google failure on
the father's card leaves only the mother asked. A person a Google failure lets go (from the upload matcher, or
from the sync when the check no longer flags her) also leaves ``asked_members``: she is not counted as answered,
so once a later read finds her card bad an open question adds her, or a closed one opens again for her. A deletion
(``forget_answers``) is her own act on the card, so the open question may ask again anyone the check flags. A
question that names nobody (none is raised so) is left as it was.
"""
from django.utils import timezone

from .models import ResolutionItem

#: The system questions about a parent's IC that name their people.
IC_PEOPLE_CODES = ('earner_ic_missing', 'earner_ic_unreadable')
#: ``params`` key: everyone the question has ever named.
ASKED_MEMBERS = 'asked_members'
#: The try marks of a document ask (``views/document_attempts._note_unresolved_attempts``). A new person starts at
#: none; the hold keys go with ``offer_issuers.released_from_officer``.
_TRY_MARKS = ('attempts', 'attempt_same_file', 'attempt_rejected')
#: Who may have closed a question that opens again for a new person (never an officer's hand).
_REOPENED_FROM = ('system', 'student')


def _ic_people(value):
    return [m for m in value if isinstance(m, str) and m] if isinstance(value, (list, tuple)) else []


def _named_now(item):
    return _ic_people((item.params or {}).get('members'))


def _asked_ever(item):
    params = item.params or {}
    if ASKED_MEMBERS in params:          # may be empty: a Google failure took her out (``_fresh_params``)
        return _ic_people(params[ASKED_MEMBERS])
    return _named_now(item)


def _card_on_file(application, member):
    from .income_engine.identity_checks import _member_ic_doc
    return _member_ic_doc(application, member)


def another_card_named(application, item, doc) -> bool:
    """The question names a person whose IC on file is not this file (an untagged card is the STR earner's own)."""
    cards = [_card_on_file(application, m) for m in (item.params or {}).get('members') or ()]
    return any(card is None or card.pk != doc.pk for card in cards)


def _service_failed(application, member) -> bool:
    """Our read service failed on this person's IC on file (a Google failure): she has not answered."""
    from .card_chips import ic_service_down
    card = _card_on_file(application, member)
    return card is not None and ic_service_down(card)


def _ours_to_read(application, member) -> bool:
    """This person's IC on file is a read we still owe, or one our read service failed on: not hers to send again."""
    from .card_chips import ic_service_down
    from .read_errors import ic_busy_read_owed
    card = _card_on_file(application, member)
    return card is not None and (ic_busy_read_owed(card) or ic_service_down(card))


def _new_people(application, item, flagged):
    """The flagged people the question may now ask for the first time."""
    asked = _asked_ever(item)
    return [m for m in flagged if m not in asked and not _ours_to_read(application, m)]


def _fresh_params(item, people, new, unanswered=()):
    """``params`` naming ``people``. With a person never named before (``new``) she is asked for real: the tries and
    the hold of the people before her are dropped (lead ruling, 17 Dec 2026). The ``unanswered`` (people whose card
    our read service failed on) leave ``asked_members`` too: they are not counted as answered, so a later read that
    finds the card bad asks them again (round 3 M1)."""
    from .genuineness.offer_issuers import released_from_officer
    asked = _asked_ever(item)
    asked = [m for m in asked + [m for m in people if m not in asked] if m not in unanswered]
    params = {**(item.params or {}), 'members': people, ASKED_MEMBERS: asked}
    if new:
        params = {k: v for k, v in released_from_officer(params).items() if k not in _TRY_MARKS}
    return params


def _write_if_open(item, **fields) -> bool:
    """Write ``fields`` only while the row is still open: the sync read ``item`` earlier, and an answer since (a
    decline, an upload, an officer) must keep what it wrote. ``item`` follows only when the row changed."""
    if not ResolutionItem.objects.filter(pk=item.pk, status='open').update(**fields):
        return False
    for name, value in fields.items():
        setattr(item, name, value)
    return True


def _follow_open(application, item, flagged, may_add) -> bool:
    """Name the open question's people again; True when it now asks about someone it never named."""
    from .ic_busy_questions import busy_ic
    named = _named_now(item)
    if not named:
        return False
    people = [m for m in named if m in flagged or busy_ic(application, m)]
    new = [m for m in _new_people(application, item, flagged) if m not in people] if may_add else []
    people += new
    if people == named:
        return False
    gone = [m for m in named if m not in people and _service_failed(application, m)]
    if not people:
        fields = {'params': _fresh_params(item, named, [], gone)} if gone else {}
        _write_if_open(item, status='resolved', resolved_by='system', resolved_at=timezone.now(), **fields)
        return False
    return _write_if_open(item, params=_fresh_params(item, people, new, gone)) and bool(new)


def _reopen(application, item, flagged) -> bool:
    """Open a closed question again for the people it never named, and only them; True when it did."""
    from .optional_asks import declined_q, is_declined
    if item.status != 'resolved' or item.resolved_by not in _REOPENED_FROM or is_declined(item):
        return False
    if not (_asked_ever(item) or _named_now(item)):
        return False
    new = _new_people(application, item, flagged)
    if not new:
        return False
    fields = {'status': 'open', 'resolved_by': '', 'resolved_at': None, 'resolution_doc': None,
              'params': _fresh_params(item, new, new)}
    still_closed = ResolutionItem.objects.filter(pk=item.pk, status='resolved', resolved_by__in=_REOPENED_FROM)
    if not still_closed.exclude(declined_q()).update(**fields):
        return False
    for name, value in fields.items():
        setattr(item, name, value)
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
            asks_new = may_add and _reopen(application, item, flagged)
        if asks_new:
            raised.add(code)
    return raised


def answers_everyone(application, item, doc) -> bool:
    """The upload matcher accepted ``doc`` for an open parent-IC question: the people whose IC on file it is leave
    the question. True when that is everyone it names (or it names nobody), so the caller closes it as before;
    otherwise False, and the others are still asked. They have answered their part, unless ``doc`` is a card our
    read service failed on (a Google failure): then they leave ``asked_members`` too, not counted as answered, and a
    later read that finds the card bad asks them again (round 3 M1)."""
    from .card_chips import ic_service_down
    named = _named_now(item)
    left = [m for m in named if (getattr(_card_on_file(application, m), 'pk', None)) != doc.pk]
    if named and len(left) == len(named):
        return False                                      # the card of none of them
    gone = [m for m in named if m not in left] if ic_service_down(doc) else []
    if left or gone:
        _write_if_open(item, params=_fresh_params(item, left or named, [], gone))
    return not left


def forget_answers(application, doc_type) -> None:
    """She removed a card (``resolution.after_document_deleted``, TD-079): the open parent-IC questions of that type
    forget who answered, so the sync may ask again anyone the check flags (as a new person). Only while open."""
    for item in application.resolution_items.filter(source='system', status='open', code__in=IC_PEOPLE_CODES,
                                                    doc_type=doc_type):
        params = item.params or {}
        if ASKED_MEMBERS in params:
            _write_if_open(item, params={k: v for k, v in params.items() if k != ASKED_MEMBERS})
