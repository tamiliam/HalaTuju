"""Request #90 P2e: the officer Documents panel's rows (``required_doc_rows``): every required document,
listed under its card as uploaded, missing, waiting or checking. Moved out of ``detail_blocks`` unchanged
(#90 Sprint 1+2 integration, the 600-line limit); ``ServesTheDetailBlocks.get_required_doc_rows`` serves it."""
import logging

logger = logging.getLogger('apps.scholarship.services')


# Request #90 P2e: the card each REQUIRED document code is listed under (key document v1.2, "The
# Documents panel"). A required code outside this map is not listed: the income-fact documents (an
# earner's IC, STR, payslip, EPF, bills) follow the income route, which the drawer draws itself.
_REQUIRED_DOC_CARD = {
    'ic': 'identity', 'results_slip': 'academic', 'higher_results': 'academic',
    'semester_result': 'academic', 'offer_letter': 'pathway',
    'school_leaving_cert': 'additional', 'statement_of_intent': 'additional', 'photo': 'additional',
    'bank_statement': 'other', 'reference_letter': 'other', 'other': 'other',
    # An org admin can set a utility bill to required (the gate then blocks on it): listed under income.
    'water_bill': 'income', 'electricity_bill': 'income',
}


#: The income papers that show an earner's income: one panel row per earner, whichever is on file.
_EVIDENCE_TYPES = ('salary_slip', 'epf', 'income_support_doc')
#: Why the card refuses a document (``docsDrawer.refused.<reason>``), by the chip that is red. A chip not
#: listed here gives the generic 'refused'. A copy that cannot be read is always 'unreadable'.
_REFUSED_REASON = {
    ('str', 'type'): 'str_wrong', ('str', 'status'): 'not_approved', ('str', 'current'): 'stale',
    ('parent_ic', 'name'): 'wrong_person', ('parent_ic', 'ic_no'): 'wrong_person',
    ('name_link', 'relationship'): 'link', ('relationship', 'relationship'): 'link',
}
#: Two documents of the card can fill one row (an earner's IC is read twice: as a card and for his name link):
#: the worst state is the row's.
_WORST = ('uploaded', 'checking', 'missing')


def _income_row(doc_type, state, member='', reason=''):
    row = {'card': 'income', 'doc_type': doc_type, 'state': state}
    if member and doc_type not in ('str', 'birth_certificate', 'guardianship_letter'):
        row['member'] = member
    return dict(row, reason=reason) if reason else row


def _refused_reason(items) -> str:
    """The short reason of the chip that costs the document most."""
    from ..card_notes import UNREADABLE_REASONS
    item = max(items, key=lambda i: i['points'])
    if item['reason'] in UNREADABLE_REASONS:
        return 'unreadable'
    if item['track'] == 'str' and item['reason'] == 'future':
        return 'not_this_year'
    if item['reason'] == 'unapproved':
        return 'unapproved'
    return _REFUSED_REASON.get((item['track'], item['chip']), 'refused')


def _faults(items, read_paper):
    """The chips the panel may hold against a document. A paper that was read and shows no amount, or is a
    declaration, is there (``income_paper_words.read_but_no_payslip``): only a red chip other than Date (no
    stamp, signature or header, the wrong type) still refuses it."""
    return [i for i in items if i['state'] == 'red' and i['chip'] != 'date'] if read_paper else items


def _entry_state(entry, items, red):
    """``(state, reason)`` of one document the card scored. Missing when it is not on file or cannot be read at
    all; 'checking' while a read is not finished; Missing with a reason when the card is red and one of the
    document's chips is red (a red chip alone does not block, so on a card that is not red it is accepted)."""
    from ..card_points_income import entry_waiting
    if entry.get('missing'):
        return 'missing', 'unreadable' if entry.get('unreadable') else ''
    refused = [i for i in items if i['state'] == 'red'] if red else []
    if refused:
        return 'missing', _refused_reason(refused)
    return ('checking' if entry_waiting(entry) else 'uploaded'), ''


def _income_rows(application, tapped):
    """The Income rows, from the card itself (``income_gate.scored_card``, the answer the sign step uses): one
    row per document of the route the card scored, so the panel and the card cannot disagree.

    Before the question is answered, with no income paper on file: 'income_proof' waiting (no route tapped) or
    'income_incomplete' missing (a route, no earner). An STR answer with no STR on file owes the STR while the
    card is red. On a card that is red on amber chips alone every document that costs points is refused, so
    "x of y uploaded" does not read N of N while a document that should be replaced holds the gate. Over the
    income limit no document is at fault: the rows stay as they are.

    An income paper that was read and shows no amount, or is a declaration, is never Missing for that or for its
    date: the paper is there and the card note says what it lacks. The panel may then read N of N uploaded
    beside a red card (accepted, 2026-12-14). It is still Missing when it was not read, or when its stamp,
    signature or header is missing."""
    from .. import card_points_income
    from ..card_blocks import INCOME_UNVERIFIABLE, income_card_block
    from ..card_notes import entry_found
    from ..document_snapshot import latest_doc
    from ..income_engine import _member_ic_doc
    from ..income_paper_words import read_but_no_payslip
    from ..services.income_gate import answered, scored_card
    _routes, score, route = scored_card(application)
    if not (score or {}).get('has_proof') and not answered(application):
        return [_income_row('income_incomplete', 'missing') if tapped else _income_row('income_proof', 'waiting')]
    block = INCOME_UNVERIFIABLE if score is None else income_card_block(score, submitted=False)
    rows, costly, spared = {}, {}, False      # ``spared``: a read paper is why the card is red, not a document

    def put(doc_type, member, state, reason=''):
        row, key = _income_row(doc_type, state, member, reason), (doc_type, member)
        if key not in rows or _WORST.index(state) > _WORST.index(rows[key]['state']):
            rows[key] = row

    earner = (getattr(application, 'income_earner', '') or '').strip()
    if block and tapped == 'str' and earner and latest_doc(application, 'str') is None:
        put('str', '', 'missing')
        if route is None:
            put('parent_ic', earner, 'uploaded' if _member_ic_doc(application, earner) else 'missing')
    for entry in (route or {}).get('entries') or ():
        member = entry.get('member') or ''
        if entry['track'] == 'within_limit':
            for u in entry.get('unread') or ():      # the sum needs an amount nobody could read
                if rows.get(('income_evidence', u['member']), {}).get('state') != 'uploaded':
                    continue
                if read_but_no_payslip(application, u['member'], u['doc']):
                    spared = True
                else:
                    put('income_evidence', u['member'], 'missing', 'unreadable')
            continue
        doc = entry['doc']
        key = ('income_evidence', member) if doc in _EVIDENCE_TYPES else (doc, member if doc == 'parent_ic' else '')
        found = entry_found(entry, card_points_income)
        items = _faults(found, bool(block and found) and read_but_no_payslip(application, member, doc))
        spared = spared or any(i['state'] == 'red' for i in found if i not in items)
        put(*key, *_entry_state(entry, items, red=bool(block)))
        if items:
            costly.setdefault(key, []).extend(items)
    if block == INCOME_UNVERIFIABLE and not spared and all(r['state'] == 'uploaded' for r in rows.values()):
        for key, items in costly.items():
            put(*key, 'missing', _refused_reason(items))
    return list(rows.values())


def _income_rows_or_checking(application, tapped):
    """A fault of ours in the card is a neutral 'checking' row, logged: never a lost panel, never a red one."""
    from ..services.consent_blockers import FAIL_SOFT_ERRORS
    try:
        return _income_rows(application, tapped)
    except FAIL_SOFT_ERRORS:
        logger.exception('documents panel: income card failed for application %s', application.pk)
        return [_income_row('income_checking', 'checking')]


def _card_held_rows(application, codes, required, live, rows):
    """Review round 4 (S4): a red Identity / Academic / Pathway card holds the empty slot of every document
    the card reads (``card_block_doc_types``, the gate's own list), which can be one the programme does not
    list as required (a post-SPM-only gift's higher results). Each such empty slot without a row gets a
    Missing row in its card, so the panel names every slot the gate holds."""
    from ..services.consent_blockers import _CARD_BLOCK_DOC_TYPES, card_block_doc_types
    named = {r['doc_type'] for r in rows}
    for code in sorted(set(codes).intersection(_CARD_BLOCK_DOC_TYPES)):
        card = code.partition('_')[0]           # identity / academic / pathway
        for t in card_block_doc_types(application, code, required):
            if t not in live and t not in named:
                named.add(t)
                rows.append({'card': card, 'doc_type': t, 'state': 'missing'})


def _own_ic_checking(application, codes, live):
    """Review round 4 (S2): our own IC read service has not finished the student's IC (``ic_service_down``
    from the identity read): a neutral checking row, counted but never as uploaded."""
    if 'ic' not in live or 'ic_service_down' not in codes:
        return False
    from ..services.blockers import ic_identity_blockers
    return 'ic_service_down' in ic_identity_blockers(application)


def _checks_unavailable_row(codes, rows):
    """#90 integration (P2e review should-fix S2): our card check raised, so the gate holds consent on the
    system block ``checks_unavailable`` (consent_blockers) and cannot say which card is red. That hold gets a
    neutral 'checking' row (ours to finish: counted, never 'uploaded', never a red Missing), under the
    Identity section, the first of the three cards it covers; so "x of y uploaded" never reads N of N while
    the gate holds, and nothing tells the officer the student owes a document."""
    from ..services.consent_blockers import CHECKS_UNAVAILABLE
    if CHECKS_UNAVAILABLE in codes:
        rows.append({'card': 'identity', 'doc_type': CHECKS_UNAVAILABLE, 'state': 'checking'})


def required_doc_rows(application, codes=None):
    """Request #90 P2e: one row per REQUIRED document, uploaded or not, as
    ``{'card', 'doc_type', 'state', 'member'?, 'reason'?}`` with state 'uploaded' | 'missing' | 'waiting' |
    'checking'.

    The codes come from ``requirements.required_documents`` (the programme's own set, frozen after
    submit), so a document the programme does not ask for never shows as Missing. The income rows are the
    Income card's own documents (``_income_rows``), one 'waiting' row until the question is answered. Each code is judged on its
    own, as the gate does (``required_types.issubset(present)``): a higher-results upload does not
    stand in for a required results slip, nor the other way round. The programme's results route
    decides which of the two is required (``results_route.map_documents``).

    Review round 4: ``codes`` is the consent gate's answer (``consent_blockers``; the serializer passes the
    one it already built, else it is worked out here). The student's IC is 'checking' while our IC read is
    down (S2); every empty slot a red card holds has a row (S4); every income copy a red card refuses is
    Missing with a reason (B2)."""
    from .. import requirements
    from ..document_snapshot import present_doc_types, snapshot_unless_open
    with snapshot_unless_open(application):
        if codes is None:
            from ..services.consent_blockers import consent_blockers
            codes = consent_blockers(application)
        codes = set(codes)
        live = present_doc_types(application)
        required = requirements.required_documents(application)
        rows = []
        for code in sorted(required, key=lambda c: (list(_REQUIRED_DOC_CARD).index(c) if c in _REQUIRED_DOC_CARD else 99, c)):
            card = _REQUIRED_DOC_CARD.get(code)
            if card is None:
                continue
            if code not in live:
                state = 'missing'
            elif code == 'ic' and _own_ic_checking(application, codes, live):
                state = 'checking'
            else:
                state = 'uploaded'
            rows.append({'card': card, 'doc_type': code, 'state': state})
        if 'ic' not in required and _own_ic_checking(application, codes, live):
            rows.append({'card': 'identity', 'doc_type': 'ic', 'state': 'checking'})   # the gate waits on it anyway
        _card_held_rows(application, codes, required, live, rows)
        _checks_unavailable_row(codes, rows)
        route = (getattr(application, 'income_route', '') or '').strip()
        if requirements.asks_for(application, 'document', 'income_proof'):
            rows.extend(_income_rows_or_checking(application, route))
    return rows
