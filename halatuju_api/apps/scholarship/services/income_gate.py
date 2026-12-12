"""The Income half of the submit gate (request #90 P2f2d1a), read by BOTH gates: ``consent_blockers`` (may she
consent?) and ``application_completeness`` (``documents_done``: may she submit?). One function, one answer, so
a student who could consent is never refused at submit over her income.

Key document (halatuju_api/docs/card-points-system.html, "What blocks consent"): a red Income card (Can't
verify or Rule not met) blocks; a red chip alone does not; a document still being read never does; nothing new
blocks after submit; our own IC check service being down blocks as ``ic_service_down``, our fault.

The papers decide the route (owner), so the gate scores the same routes as the card
(``card_chips_income.income_card_input``), never the tapped one.
"""
import logging

from .. import requirements
from ..card_blocks import INCOME_RULE_NOT_MET, INCOME_UNVERIFIABLE, income_card_block
from ..document_snapshot import latest_doc, snapshot_unless_open

logger = logging.getLogger('apps.scholarship.services')

#: The income question is not answered and no income paper says whose income it is: the card is red, and the
#: next step is the Household income step, not an upload. The gate's existing code, its words already point there.
INCOME_INCOMPLETE = 'income_incomplete'
#: The reasons served to the student beside the code (``reasons``): codes and the earner only, never points.
AMOUNT_UNREADABLE = 'income_amount_unreadable'
OVER_LIMIT = 'income_over_limit'
#: Any one of these shows an earner's income, so an earner with none on file has all three slots open.
_EVIDENCE_TYPES = ('salary_slip', 'epf', 'income_support_doc')

_NO_BLOCK = {'codes': [], 'reasons': [], 'route': None}


def _our_read_unfinished(ic) -> bool:
    """OUR read of this family IC never ran, failed on our side, or waits for its second opinion (the same
    three cases as the student's own IC, ``ic_identity_blockers``). A bad file is hers to send again."""
    from ..read_errors import ic_second_opinion_deferred, is_ic_decode_error
    error = getattr(ic, 'vision_error', '') or ''
    if error:
        return not is_ic_decode_error(error)
    return not ic.vision_run_at or ic_second_opinion_deferred(ic)


def _earner_cards(application, routes) -> dict:
    """``{member: IC on file or None}`` for every earner a route names."""
    from ..income_engine import _member_ic_doc
    from ..card_points_income import choice_entries
    members = {e.get('member') for r in routes for entry in r['entries']
               for c in (entry.get('any_of') or (entry,)) for e in choice_entries(c)} - {None, ''}
    return {m: _member_ic_doc(application, m) for m in members}


def _uncompared(entries, read) -> list:
    """The entries with no card marked down against a proof still being read. The adapter writes a read IC
    red (``unreadable``) when the paper beside it has no name or number yet; principle 10: a document still
    being read gives no colour and never blocks. Only a card we read in full (``read``) is spared."""
    from ..card_points_income import INCOME_PAPERS, WAITING, choice_entries
    proofs = [e for e in entries if e.get('track') in INCOME_PAPERS]
    open_for = {e.get('member') for e in proofs if any(row[2:3] == (WAITING,) for row in e['rows'])} & read
    out = []
    for e in entries:
        if e.get('any_of'):
            choices = [_uncompared(choice_entries(c), read) for c in e['any_of']]
            e = dict(e, any_of=[dict(c, **{'with': rest}) for c, *rest in choices])
        elif e.get('doc') == 'parent_ic' and e.get('member') in open_for:
            e = dict(e, rows=[(row[0], 'unknown', WAITING, *row[3:]) if row[2:3] == ('unreadable',) else row
                              for row in e['rows']])
        out.append(e)
    return out


def _set_aside(entry, members):
    """The entry with nothing counted off a card we have not read: our outage is never her points. Covers the
    card and the name link it carries, also inside ``any_of`` / ``with``."""
    if entry.get('doc') == 'parent_ic' and entry.get('member') in members:
        return dict(entry, rows=(), missing=False, our_read=True)
    out = dict(entry)
    for key in ('any_of', 'with'):
        if entry.get(key):
            out[key] = [_set_aside(e, members) for e in entry[key]]
    return out


def _waits_on_us(route) -> bool:
    return any(e.get('our_read') for e in route['entries'])


def _answered(application) -> bool:
    """Has the student answered the income question (STR or salary, and whose income)?"""
    route = (getattr(application, 'income_route', '') or '').strip()
    if route == 'str':
        return bool((getattr(application, 'income_earner', '') or '').strip())
    from ..income_engine import working_members
    return bool(route) and bool(working_members(application))


def _reasons(code, route) -> list:
    """What the student's words need beside the code: the amount that cannot be read, with its earner; the
    limit. A missing paper, or one still being read, is not an unreadable amount."""
    from ..card_points_income import INCOME_PAPERS, entry_points, entry_waiting
    if code == INCOME_RULE_NOT_MET:
        return [{'code': OVER_LIMIT}]
    entries = (route or {}).get('entries') or ()
    read = {e.get('member') for e in entries
            if e['track'] in INCOME_PAPERS and not e.get('missing') and not entry_waiting(e)}
    return [{'code': AMOUNT_UNREADABLE, 'member': u['member'], 'doc_type': u['doc']}
            for e in entries if e['track'] == 'within_limit' and entry_points(e)
            for u in e.get('unread') or () if u['member'] in read]


def income_gate(application) -> dict:
    """``{'codes', 'reasons', 'route'}``: the income codes that hold the gate, the student-safe reasons, and
    the route the card scored (its entries name the documents the codes hold). Empty when the student has
    submitted or the programme does not ask for the income proof."""
    submitted = getattr(application, 'profile_completed_at', None) is not None
    if submitted or not requirements.asks_for(application, 'document', 'income_proof'):
        return dict(_NO_BLOCK)
    # Lazy: the adapter loads the chip modules (tests/test_doc_chips_import_fence.py).
    from ..card_chips_income import income_card_input
    from ..card_points_income import income_card_score, income_route
    from .consent_blockers import IC_SERVICE_DOWN
    with snapshot_unless_open(application):
        routes = income_card_input(application)
        cards = {m: ic for m, ic in _earner_cards(application, routes).items() if ic is not None}
        waiting = {m for m, ic in cards.items() if _our_read_unfinished(ic)}
        read = {m for m, ic in cards.items() if m not in waiting and ic.vision_name and ic.vision_nric}
        routes = [dict(r, entries=[_set_aside(e, waiting) for e in _uncompared(r['entries'], read)])
                  for r in routes]
        score, route = income_card_score(routes), income_route(routes)
        # No route at all (nothing declared, no paper) is a red card too (``verdict_income_salary``).
        code = INCOME_UNVERIFIABLE if score is None else income_card_block(score, submitted=submitted)
        if code == INCOME_UNVERIFIABLE and not (score or {}).get('has_proof') and not _answered(application):
            code = INCOME_INCOMPLETE
        codes = [code] if code else []
        if route is not None and _waits_on_us(route) and (code or not _another_route_stands(routes)):
            codes.append(IC_SERVICE_DOWN)
    return {'codes': codes, 'reasons': _reasons(code, route) if code else [], 'route': route}


def _another_route_stands(routes) -> bool:
    """Extra proof can only help: a route that is not red and needs no card of ours clears the hold."""
    from ..card_points_income import income_card_score, income_route
    return any(income_card_block(score, submitted=False) is None and not _waits_on_us(income_route([r]))
               for r, score in ((r, income_card_score([r])) for r in routes) if score)


def income_card_blockers(application) -> list:
    """The income codes of the submit gate, for both gates. A fault of ours is ``checks_unavailable``, logged:
    both gates stay shut together and no page 500s."""
    from .consent_blockers import CHECKS_UNAVAILABLE, FAIL_SOFT_ERRORS
    try:
        return income_gate(application)['codes']
    except FAIL_SOFT_ERRORS:
        logger.exception('income gate failed for application %s', application.pk)
        return [CHECKS_UNAVAILABLE]


def income_slots(application):
    """``(docs, keys, absent)`` for ``consent_blocking_slots``: the documents of the route the card scored, the
    live copy of each, or its empty slot. A father's broken name link also opens the birth certificate, which
    can prove the link instead (request #78)."""
    from ..income_engine import _cluster_docs, _member_ic_doc
    route = income_gate(application)['route']
    docs, keys, absent = [], [], []
    earner = (getattr(application, 'income_earner', '') or '').strip()
    if (getattr(application, 'income_route', '') or '').strip() == 'str' and earner \
            and latest_doc(application, 'str') is None:
        # A missing STR is never a scored route, but her STR answer makes it the paper she owes.
        absent += [('str', None)] + ([('parent_ic', earner)] if route is None else [])

    def hold(doc, doc_type, member):
        if doc is None:
            absent.append((doc_type, member or None))
        else:
            docs.append(doc)
        keys.append((doc_type, member, ''))

    for entry in (route or {}).get('entries') or ():
        member, doc_type = entry.get('member') or '', entry.get('doc')
        if doc_type == 'parent_ic':
            hold(_member_ic_doc(application, member) if member else None, doc_type, member)
            if entry['track'] == 'name_link':
                hold(latest_doc(application, 'birth_certificate'), 'birth_certificate', '')
        elif doc_type in _EVIDENCE_TYPES:
            for t in _EVIDENCE_TYPES if entry.get('missing') else (doc_type,):
                hold(_cluster_docs(application, member, t).first(), t, member)
        elif doc_type in ('str', 'birth_certificate', 'guardianship_letter'):
            hold(latest_doc(application, doc_type), doc_type, '')
    return docs, keys, absent
