"""Request #90 P2e: the officer Documents panel's rows (``required_doc_rows``): every required document,
listed under its card as uploaded, missing, waiting or checking. Moved out of ``detail_blocks`` unchanged
(#90 Sprint 1+2 integration, the 600-line limit); ``ServesTheDetailBlocks.get_required_doc_rows`` serves it."""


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


def _income_slot_rows(application, route):
    """The CHOSEN income route's slots, from the gate's own answer (``income_doc_blockers``), so the
    drawer's "x of y uploaded" can never differ from what blocks consent.

    Rows are ``{'card': 'income', 'doc_type', 'state', 'member'?, 'reason'?}`` with state
    'uploaded' | 'missing' | 'checking'. The route's expected slots (STR, earner IC, evidence,
    relationship document) are 'missing' when the gate names them, 'uploaded' when their document is
    on file and the gate does not refuse it, and left out when income is settled another way. Then,
    structurally, EVERY gate code no slot used becomes a row of its own (another member's IC asked by
    an unmatched STR, the STR recipient's IC number page, an unreadable income document, ...), so a
    code can never block consent without a row. A code that is OUR side's to finish (still checking)
    is a neutral 'checking' row, never red and never counted as uploaded. Supporting documents the
    gate does not require never appear."""
    from ..income_engine import (working_members, relationship_doc_for, _member_ic_doc,
                                 member_income_evidenced)
    from ..services.blockers import income_doc_blockers
    from ..document_snapshot import present_doc_types
    from ..income_declaration import UNAPPROVED
    from ..income_str_ownership import STR_NOT_HOUSEHOLD, STR_PENDING_OUR_READ
    codes = list(income_doc_blockers(application))
    present = present_doc_types(application)
    rows, seen_rel, used = [], set(), set()

    def row(doc_type, state, member='', reason=''):
        r = {'card': 'income', 'doc_type': doc_type, 'state': state}
        if member:
            r['member'] = member
        if reason:
            r['reason'] = reason
        rows.append(r)

    def slot(doc_type, member, match, have, reason=''):
        hit = [c for c in codes if match(c)]
        used.update(hit)
        if hit:
            row(doc_type, 'missing', member, reason if any(c.startswith(UNAPPROVED) for c in hit) else '')
        elif have:
            row(doc_type, 'uploaded', member)

    def exact(code):
        return lambda c: c == code

    def relationship(earner):
        rel = relationship_doc_for(earner)
        if rel and rel not in seen_rel:
            seen_rel.add(rel)
            slot(rel, '', exact(f'{rel}_missing'), rel in present)

    def no_slots_code():
        if 'income_incomplete' in codes:
            used.add('income_incomplete')
            row('income_incomplete', 'missing')

    if route == 'str':
        earner = (getattr(application, 'income_earner', '') or '').strip()
        if not earner:
            no_slots_code()
        else:
            # The STR on file is not 'uploaded' while the gate refuses it: somebody else's -> Missing;
            # still being checked (ours to finish) -> neutral checking.
            hit = [c for c in codes if c in ('str_missing', STR_NOT_HOUSEHOLD, STR_PENDING_OUR_READ)]
            used.update(hit)
            if 'str_missing' in hit:
                row('str', 'missing')
            elif STR_NOT_HOUSEHOLD in hit:
                row('str', 'missing', reason='not_household')   # S1 (round 4): its own copy sits below
            elif STR_PENDING_OUR_READ in hit:
                row('str', 'checking')
            elif 'str' in present:
                row('str', 'uploaded')
            slot('parent_ic', earner, exact(f'parent_ic_missing:{earner}'), _member_ic_doc(application, earner) is not None)
            relationship(earner)
    else:
        members = working_members(application)
        if not members:
            no_slots_code()
        for m in members:
            slot('parent_ic', m, exact(f'parent_ic_missing:{m}'), _member_ic_doc(application, m) is not None)
            slot('income_evidence', m, lambda c, m=m: c.endswith(':' + m) and c.split(':', 1)[0] in ('income_evidence_missing', UNAPPROVED),
                 member_income_evidenced(application, m), reason='unapproved')
            relationship(m)
    # Every other code the gate names becomes a row of its own.
    for c in codes:
        if c in used:
            continue
        used.add(c)
        if c == STR_PENDING_OUR_READ:
            row('income_checking', 'checking')
        elif c == STR_NOT_HOUSEHOLD:
            row('str', 'missing', reason='not_household')
        else:
            base, _, member = c.partition(':')
            if base.endswith('_missing') and base != 'income_evidence_missing':
                base = base[:-len('_missing')]
            elif base == 'income_evidence_missing':
                base = 'income_evidence'
            if any(r['doc_type'] == base and r.get('member', '') == member for r in rows):
                continue
            row(base, 'missing', member)
    return rows


#: Review round 4 (B2): the short reason a REFUSED copy is Missing (``docsDrawer.refused.<reason>``), by the
#: base of the code ``document_red_blockers`` / ``document_unreadable_blockers`` gave it. A code not listed
#: here still makes its slot Missing, with the generic reason 'refused'.
_REFUSED_REASON = {
    'income_document_unreadable': 'unreadable',
    'str_person_mismatch': 'str_wrong',
    'str_not_approved': 'not_approved',
    'str_stale': 'stale',
    'str_not_this_year': 'not_this_year',
    'parent_ic_person_mismatch': 'wrong_person',
    'salary_slip_person_mismatch': 'wrong_person',
    'birth_cert_person_mismatch': 'wrong_person',
    'guardianship_person_mismatch': 'wrong_person',
    'parent_link_mismatch': 'link',
    'parent_name_link_mismatch': 'link',
}


#: The member-tagged income documents: a legacy copy with a blank tag belongs to the STR route's earner.
_MEMBER_TAGGED_TYPES = ('parent_ic', 'salary_slip', 'epf')


def _refused_slot(application, doc):
    """The income slot a refused copy fills: ``(doc_type, member)``. A payslip is that member's income
    evidence; the STR is the household's; a relationship document is un-suffixed, as its slot is.
    A blank-tagged (legacy) parent IC, payslip or EPF is keyed by the member it can only belong to
    (``implied_single_member``: the STR route's earner, the readers' and the upload guard's own rule), so
    it marks that member's slot, not a stray '' row (#90 integration, P2e review should-fix S1)."""
    dt, member = doc.doc_type, (doc.household_member or '').strip()
    if not member and dt in _MEMBER_TAGGED_TYPES:
        from ..income_engine.identity_checks import implied_single_member
        member = implied_single_member(application)
    if dt == 'salary_slip':
        return 'income_evidence', member
    if dt in ('str', 'birth_certificate', 'guardianship_letter'):
        return dt, ''
    return dt, member


def _mark_refused(rows, doc_type, member, reason):
    """The slot's row turns Missing with ``reason`` (its first reason is kept); no row yet = a new one."""
    for r in rows:
        if r['card'] == 'income' and r['doc_type'] == doc_type and r.get('member', '') == member:
            r['state'] = 'missing'
            r.setdefault('reason', reason)
            return
    r = {'card': 'income', 'doc_type': doc_type, 'state': 'missing', 'reason': reason}
    if member:
        r['member'] = member
    rows.append(r)


def _fold_refused_copies(application, codes, rows):
    """Review round 4 (B2): the gate ALSO blocks on a refused copy through ``document_red_blockers`` and
    ``document_unreadable_blockers`` (an unreadable earner IC, a stale / unapproved / mismatched STR, a
    wrong person's IC, payslip, birth certificate or guardianship letter, a broken parent link). Each such
    copy's slot is Missing with a short reason, never 'uploaded', so "x of y uploaded" can never read N of N
    while the gate holds a copy. Only codes the gate gives right now count (as ``_blocking_slots`` does);
    both readers answer from the same snapshot."""
    from ..income_engine import relationship_doc_for
    from ..services.blockers import document_red_blockers, document_unreadable_blockers
    refused = (document_red_blockers(application, per_doc=True)
               + document_unreadable_blockers(application, per_doc=True))
    for doc, code in refused:
        if code not in codes:
            continue
        reason = _REFUSED_REASON.get(code.partition(':')[0], 'refused')
        if doc is None:
            _mark_refused(rows, 'income_document_unreadable', '', reason)
            continue
        doc_type, member = _refused_slot(application, doc)
        _mark_refused(rows, doc_type, member, reason)
        if reason == 'link':
            # Request #78: a broken link may be the certificate's or the letter's fault, not the card's.
            rel = relationship_doc_for(member)
            if rel and any(r['doc_type'] == rel for r in rows if r['card'] == 'income'):
                _mark_refused(rows, rel, '', reason)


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
    submit), so a document the programme does not ask for never shows as Missing. The income proof
    is one aggregate row, 'waiting' while the income route is not chosen; once it is chosen the
    route's compulsory slots are served instead (``_income_slot_rows``). Each code is judged on its
    own, as the gate does (``required_types.issubset(present)``): a higher-results upload does not
    stand in for a required results slip, nor the other way round. The programme's results route
    decides which of the two is required (``results_route.map_documents``).

    Review round 4: ``codes`` is the consent gate's answer (``consent_blockers``; the serializer passes the
    one it already built, else it is worked out here). The student's IC is 'checking' while our IC read is
    down (S2); every empty slot a red card holds has a row (S4); every copy the gate refuses is Missing with
    a reason (B2)."""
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
            if not route:
                rows.append({'card': 'income', 'doc_type': 'income_proof', 'state': 'waiting'})
            else:
                rows.extend(_income_slot_rows(application, route))
        _fold_refused_copies(application, codes, rows)
    return rows
