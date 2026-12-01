"""Check 2 - the two one-tap STUDENT confirms that mirror a state Check 2 does not compute itself:
the pathway queries (mirrored from the live verdict) and the household-size confirm.

Moved verbatim out of ``check2_queries.py`` (H3b, 2026-11-16, moves only) to keep that module under
the 600-line standard. ``check2_queries`` re-exports every name here, so each import and patch on
the old path still works, and ``sync_check2_queries`` still calls them by their old names.
"""
from django.db import IntegrityError

from .models import ResolutionItem


# The pathway STUDENT queries mirrored from the verdict — all student-visible (source='check2', NOT
# in resolution.RESOLUTION_SPECS, so they never become a hidden 'system' item): 'pathway_confirm'
# (one-tap "is this where you're going?") + 'pathway_undeclared' (an ambiguous offer we can't pin —
# the student picks their exact course on the profile page) + 'pathway_type_switch' (TD-161: the
# offer is a different pathway TYPE than declared — confirm the switch; Yes → confirm_pathway adopts
# the type). code → kind. Owner 2026-07-15 / 2026-07-18.
_PATHWAY_QUERY_KINDS = {'pathway_confirm': 'confirm', 'pathway_undeclared': 'explanation',
                        'pathway_type_switch': 'confirm'}


#: The one-tap confirms (``ActionCard`` ONE_TAP_CONFIRM) and the params their card is built from.
#: An open ask's params follow the live values (``_follow_live``), so a page loaded earlier may show
#: other details than the ask now holds: the resolve view refuses a confirm whose ``shown`` details
#: differ (409 ``params_changed``). ``pathway_undeclared`` is not here: it is answered on the profile.
_PISMP_SHOWN = ('bidang', 'course_id', 'course_name', 'aliran')
ONE_TAP_SHOWN = {
    'household_size_confirm': ('described', 'size'),
    'pathway_confirm': ('programme', 'institution', 'declared_programme',
                        'declared_institution') + _PISMP_SHOWN,
    'pathway_type_switch': ('programme', 'institution', 'declared_pathway',
                            'offer_pathway') + _PISMP_SHOWN,
}


def _shown_value(value):
    """One value as both sides compare it: absent/None is '', text is stripped, and a whole number
    reads the same as a number or as text (5, 5.0 and '5' are all '5')."""
    if value is None:
        return ''
    text = str(value).strip()
    if isinstance(value, bool):
        return text
    try:
        number = float(text)
    except ValueError:
        return text
    return str(int(number)) if number.is_integer() else text


def shown_params_changed(item, shown):
    """True when the details a one-tap confirm page SHOWED (``shown``) are not the ask's current
    params, for the keys that ask's card is built from. Another code never counts as changed."""
    keys = ONE_TAP_SHOWN.get(item.code)
    if not keys:
        return False
    params = item.params if isinstance(item.params, dict) else {}
    shown = shown if isinstance(shown, dict) else {}
    return any(_shown_value(shown.get(k)) != _shown_value(params.get(k)) for k in keys)


#: The pathway one-tap confirms: a Yes runs ``confirm_pathway``, which writes the LIVE offer letter.
PATHWAY_CONFIRM_CODES = ('pathway_confirm', 'pathway_type_switch')


def offer_moved_from_ask(item):
    """True when the offer ``confirm_pathway`` would write for a pathway one-tap confirm names
    another programme or institution than the ask (``item.params``): a new offer the sync has not
    yet mirrored, so a Yes would store an offer the student never saw. No offer (or a confirmation
    of studies, which it never writes) is not a move: nothing would be written."""
    if item.code not in PATHWAY_CONFIRM_CODES:
        return False
    from .pathway_engine import is_confirmation_letter, student_offer_check
    from .services.confirmation import confirmable_offer
    offer = confirmable_offer(item.application)
    if offer is None or is_confirmation_letter(offer):
        return False
    chk = student_offer_check(offer)
    params = item.params if isinstance(item.params, dict) else {}
    return any(_shown_value(chk.get(k)) != _shown_value(params.get(k))
               for k in ('programme', 'institution'))


def _machine_may_ask(application, may_ask):
    """``may_ask`` as the caller passed it, else worked out here (``auto_queries_allowed``): the
    machine raises or re-opens a Check 2 confirm only at the Completed stage."""
    if may_ask is None:
        from .services import auto_queries_allowed
        may_ask = auto_queries_allowed(application)
    return may_ask


def _follow_live(item, live, *, whole=False):
    """An OPEN ask keeps what its card prints true to the live values (request #913): a quiet update,
    never a re-notify, no write when they already match. Not stage-gated: it changes no ask, only
    its wording. ``whole``: ``live`` is ALL the item's params (the pathway asks mirror the verdict),
    so a key the verdict dropped goes too; otherwise the item's other keys are kept.

    The sync read ``item`` earlier, so the write holds only while the ROW is still open: a student
    may have confirmed it on another request since (the params she confirmed must stay as she saw
    them). Returns False when the row was no longer open (nothing written, ``item`` left as it was),
    else True."""
    params = item.params if isinstance(item.params, dict) else {}
    new = dict(live) if whole else {**params, **live}
    if new == params:
        return True
    if not ResolutionItem.objects.filter(pk=item.pk, status='open').update(params=new):
        return False
    item.params = new
    return True


def _close_if_still_open(item, now):
    """The machine closes an ask it no longer raises ('system'), only while the ROW is still open:
    the sync read ``item`` earlier, and a student or officer answer since must keep its stamp.
    ``item`` follows only when the row changed."""
    if ResolutionItem.objects.filter(pk=item.pk, status='open').update(
            status='resolved', resolved_by='system', resolved_at=now):
        item.status, item.resolved_by, item.resolved_at = 'resolved', 'system', now


def _sync_pathway_confirm(application, existing, now, *, may_ask=None):
    """Reconcile the Check-2 pathway student queries (``pathway_confirm`` + ``pathway_undeclared``)
    from the live verdict. Routed through Check 2 (``source='check2'``) so the flag governs
    visibility + the email; the student answers in place (Yes → ``confirm_pathway`` writes their final
    pathway for the confirm; picking a course on the profile page clears the undeclared one). The
    verdict engine detects the state; here we only mirror it into the student queue + auto-resolve
    each once the verdict no longer raises it. The verdict raises AT MOST ONE of the two at a time.

    A NEW query is raised only while the machine may ask (``may_ask``, the Completed stage); an
    OPEN one follows the live verdict's params at every stage (``_follow_live``), and one already
    open when the case moves on stays open and answerable (owner, 2026-07-13)."""
    from .models import ApplicantDocument
    raised = False
    # Both queries require an offer letter — skip the verdict compute (and its cost) otherwise; a
    # lingering item after the offer is gone is closed below.
    verdict_params = {code: None for code in _PATHWAY_QUERY_KINDS}
    if ApplicantDocument.objects.filter(
            application=application, doc_type='offer_letter', superseded_at__isnull=True).exists():
        from .verdict_engine import build_verdict
        for fact in build_verdict(application):
            if fact['fact'] != 'pathway':
                continue
            for it in fact['unresolved']:
                if it['code'] in verdict_params:
                    verdict_params[it['code']] = it.get('params', {})
    for code, kind in _PATHWAY_QUERY_KINDS.items():
        params, item = verdict_params[code], existing.get(code)
        if params is not None and item is not None and item.status == 'open':
            _follow_live(item, params, whole=True)
        elif params is not None and item is None:
            may_ask = _machine_may_ask(application, may_ask)
            if not may_ask:
                continue    # past the Completed stage the machine asks nothing new
            try:
                ResolutionItem.objects.create(
                    application=application, source='check2', code=code,
                    fact='pathway', kind=kind, params=params)
                raised = True   # a new student-visible query appeared → caller re-notifies
            except IntegrityError:
                pass  # created concurrently — fine
        elif params is None and item is not None and item.status == 'open':
            # No longer raised (confirmed / course picked / offer replaced) → close the question.
            _close_if_still_open(item, now)
    return raised


_UNSET = object()


def _confirmed_numbers(item):
    """The ``(described, size)`` the student saw on the card when they tapped Yes (the item's
    ``params``), as integers; None when either is missing or not a whole number (a legacy or broken
    item — the safe side: nothing counts as confirmed)."""
    params = getattr(item, 'params', None)
    if not isinstance(params, dict):
        return None
    try:
        return int(params['described']), int(params['size'])
    except (KeyError, TypeError, ValueError):
        return None


def household_size_confirmed_now(application, *, item=_UNSET, shortfall=_UNSET):
    """Is the household size confirmed NOW? (Request #913, A3.) True only when the
    ``household_size_confirm`` ask was accepted (resolved by the student, or resolved by an officer:
    ``resolved_by`` is neither '' nor 'system'; a waive is not an accept), an over-count exists
    today, AND today's ``(described, size)`` equal the numbers on the ask (the item's ``params``).
    Accepted numbers that are not today's, or no over-count left, count for nothing: the cockpit
    then falls back to its normal ``accounted`` / over-count display. Known limit: the sync never
    re-opens an officer-closed ask, so a later change of numbers drops the tick with no new ask.

    ``item`` / ``shortfall`` may be passed when the caller already holds them (``item=None`` means
    "no item"); otherwise they are read here. Display and sync only — never a need/eligibility rule."""
    if item is _UNSET:
        item = application.resolution_items.filter(
            code='household_size_confirm', source='check2').first()
    if item is None or item.status != 'resolved' or item.resolved_by in ('', 'system'):
        return False
    if shortfall is _UNSET:
        from .income_engine import household_size_shortfall
        shortfall = household_size_shortfall(application)
    confirmed = _confirmed_numbers(item)
    if not shortfall or confirmed is None:
        return False
    return confirmed == (int(shortfall['described']), int(shortfall['size']))


def _sync_household_size_confirm(application, existing, now, *, may_ask=None):
    """Reconcile the ``household_size_confirm`` STUDENT query (a one-tap 'confirm', like
    ``pathway_confirm``). Raised when the itemised roster OUTNUMBERS the stated household size
    (``household_size_shortfall`` — the per-capita denominator may be too small, so income looks
    overstated): we ask the student "you listed N people but entered a size of M — is N right?".

    Non-mutating: a student 'Yes' resolves the query (``resolved_by='student'``); we NEVER rewrite
    the stated size. The student confirmed the NUMBERS on the card (the item's ``params``), so the
    confirmation holds only while the live numbers are the same (``household_size_confirmed_now``,
    which also drives the cockpit tick). Because confirming does not change the size, the over-count
    persists — with the same numbers the matter is settled and we do NOT re-ask. If the over-count
    later disappears (the student edited their size/roster), an unanswered query auto-closes; a
    student-confirmed one is left as it is.

    Request #913: the student page prints N and M from ``params``, so an OPEN query follows the live
    numbers (a quiet update, no new notice). A query the SYSTEM closed re-opens if the over-count
    comes back, and (A3) a query the STUDENT confirmed re-opens when the over-count is still there
    but with DIFFERENT numbers — the earlier answer is kept in ``params`` as ``last_confirmed_*``.
    Both re-opens, and a NEW query, are gated like every other machine ask (``may_ask``; when the
    caller does not pass it we work it out, so a case past the Completed stage is never asked or
    re-asked) and return True so the caller re-notifies. A query already open when the case moves on
    stays open and keeps following the numbers. An officer or waived closure stays closed."""
    from .income_engine import household_size_shortfall
    hs = household_size_shortfall(application)
    item = existing.get('household_size_confirm')
    live = {'described': hs['described'], 'size': hs['size']} if hs else None
    by_student = item is not None and item.status == 'resolved' and item.resolved_by == 'student'
    # Confirmed and the numbers are the same (the over-count persists by design), or no over-count
    # is left → settled; the student's answer stays as it is.
    if by_student and (not hs or household_size_confirmed_now(application, item=item, shortfall=hs)):
        return False
    if hs and item is not None and item.status == 'open':
        # Still asking → keep the printed numbers true to the live roster and size (the student
        # was already told about this query, so never a re-notify).
        if _follow_live(item, live):
            return False
        # The row closed after ``existing`` was read (a student confirm on another request): judge
        # the row as it is now, exactly as a sync that started after the confirm would.
        fresh = ResolutionItem.objects.filter(pk=item.pk).first()
        return _sync_household_size_confirm(
            application, {**existing, 'household_size_confirm': fresh}, now, may_ask=may_ask)
    if hs and item is not None and (by_student or (item.status == 'resolved'
                                                   and item.resolved_by == 'system')):
        if not _machine_may_ask(application, may_ask):
            # Past the Completed stage the machine asks nothing new. A student-confirmed item stays
            # as it is; its cockpit tick still goes off (household_size_confirmed_now).
            return False
        # The over-count came back after it had cleared, or the roster/size changed since the
        # student said Yes → ask again with today's numbers. For a student answer keep a trace of
        # what they confirmed before (flat keys: the card reads only {described} and {size}).
        trace = {}
        if by_student:
            old = _confirmed_numbers(item)
            trace = {'last_confirmed_described': old[0] if old else None,
                     'last_confirmed_size': old[1] if old else None,
                     'last_confirmed_at': item.resolved_at.isoformat() if item.resolved_at else None}
        params = item.params if isinstance(item.params, dict) else {}
        item.status, item.resolved_by, item.resolved_at = 'open', '', None
        # A re-opened ask starts clean, like the doc-kind re-open: the old one-tap 'confirmed' must
        # not read as an answer to the new numbers (what was confirmed stays in the trace above).
        item.resolution_text, item.resolution_doc = '', None
        item.params = {**params, **live, **trace}
        item.save(update_fields=['status', 'resolved_by', 'resolved_at', 'resolution_text',
                                 'resolution_doc', 'params'])
        return True    # the caller re-notifies, like the doc-kind and STPM re-opens
    if hs and item is None:
        if not _machine_may_ask(application, may_ask):
            return False    # past the Completed stage the machine asks nothing new
        try:
            ResolutionItem.objects.create(
                application=application, source='check2', code='household_size_confirm',
                fact='income', kind='confirm',
                params={'described': hs['described'], 'size': hs['size']})
            return True
        except IntegrityError:
            pass  # created concurrently — fine
    elif not hs and item is not None and item.status == 'open':
        _close_if_still_open(item, now)
    return False
