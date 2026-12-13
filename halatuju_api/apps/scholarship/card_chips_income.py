"""The Income half of the ONE chip adapter (``card_chips``, ruling Q7), moved out of it whole (request #90
Sprint 3, the 600-line limit): the key document v1.2 income chips of one document (``served_income_chips``,
officer payload only), the Income card's routes (``income_card_input``: the Income band and its note), and
the band-shift report's income rows (``income_chip_rows``).
Key document: halatuju_api/docs/card-points-system.html, "Income".

The same limits as ``card_chips``: stored reads and the serializer's read words only, no storage, no network.
"""
from __future__ import annotations

from .card_chips import _entry, _missing, doc_payload
from .card_points_income import SIBLINGS
from .document_snapshot import latest_doc, snapshot_unless_open

# ── request #90 P2f1: the income chips, a pass-through for the band-shift report (SHADOW) ───────────────
#: The income documents the band-shift report's income-chip section compares (key document v1.2).
INCOME_DOC_TYPES = ('str', 'salary_slip', 'epf', 'income_support_doc', 'parent_ic', 'birth_certificate',
                    'guardianship_letter')


def _officer_serializer():
    """The OFFICER's document serializer (review r1 S4): the report's old column is what the officer sees
    today (``chip_audience = 'officer'``: no student softening of the income-proof words)."""
    from .sgd_conversion import AdminApplicantDocumentSerializer
    return AdminApplicantDocumentSerializer()


def income_doc_payload(doc, serializer=None) -> dict:
    """``doc_payload`` plus the income serializer words the income chip rules read (no download URL).
    Defaults to the OFFICER serializer. Also carries the served read stamps (``vision_run_at`` /
    ``vision_error``) the v1.2 rules use to tell a document still being read from one that failed, and
    ``figure_refused`` when the serializer serves it."""
    s = serializer or _officer_serializer()
    p = doc_payload(doc, s)
    p.update({'uploaded_at': getattr(doc, 'uploaded_at', None),
              'vision_run_at': getattr(doc, 'vision_run_at', None),
              'vision_error': getattr(doc, 'vision_error', None),
              'income_proof_check': s.get_income_proof_check(doc), 'str_check': s.get_str_check(doc),
              'support_doc_check': s.get_support_doc_check(doc), 'income_ic_check': s.get_income_ic_check(doc),
              'bc_check': s.get_bc_check(doc), 'guardianship_check': s.get_guardianship_check(doc)})
    refused = getattr(s, 'get_figure_refused', None)
    if callable(refused):
        p['figure_refused'] = refused(doc)
    return p


def income_chip_rows(payload) -> dict:
    """SHADOW, report only (request #90 P2f1): ONE income document's chips today and under key document v1.2,
    as ``{'old': [(key, colour)], 'new': [(key, colour)]}`` (colour green / amber / red / grey). Old = the
    live OFFICER fact chips (plain values left out), read off the officer payload ``income_doc_payload``
    builds by default. New = the v1.2 rows; a birth certificate adds one
    Relationship row per earner (``relationship_mother`` / ``relationship_father``). Review r2 S-B: the
    payload serves no declared earner (no ``income_earner`` / household member on it), so BOTH rows are
    kept and each reads "if this parent is the earner": only the declared earner's row would count on the
    card (needs a served field, P2f2). No score, no band."""
    from . import doc_chips, doc_chips_identity, doc_chips_income, doc_chips_relationship
    old = [(c['key'], c['state']) for c in doc_chips.fact_chips(payload) if c.get('kind') == 'fact']
    dt = payload.get('doc_type')
    if dt in ('salary_slip', 'epf'):
        rows = doc_chips_income.v11_income_proof_rows(payload)
    elif dt == 'str':
        rows = doc_chips_income.v11_str_rows(payload)
    elif dt == 'income_support_doc':
        rows = doc_chips_income.v11_support_doc_rows(payload)
    elif dt == 'parent_ic':
        c = payload.get('income_ic_check')
        rows = doc_chips_identity.v11_parent_ic_rows(payload, c, officer=True) if isinstance(c, dict) else []
    elif dt == 'birth_certificate':
        c = payload.get('bc_check')
        rows = []
        if isinstance(c, dict):
            rows = doc_chips_relationship.v11_bc_rows(payload, c)
            for earner in ('mother', 'father'):      # the last row is that earner's Relationship (cap kept)
                rel = doc_chips_relationship.v11_bc_rows(payload, c, earner)[-1]
                rows.append(('relationship_' + earner,) + tuple(rel[1:]))
    elif dt == 'guardianship_letter':
        c = payload.get('guardianship_check')
        rows = doc_chips_relationship.v11_guardianship_rows(payload, c) if isinstance(c, dict) else []
    else:
        rows = []
    return {'old': old, 'new': [(r[0], doc_chips.STATES[r[1]]) for r in rows]}


def _proof_still_reading(doc, c, s, proof=None) -> bool:
    """True when the income document this card is compared with (``proof``, else the one the served check
    names in ``proof_kind``) is still being read, or our read service failed on it (the income document's
    own Waiting rule). Principle 10: it then gives the IC no colour."""
    from .doc_chips_income import _v12_waiting
    from .income_engine import _cluster_docs
    kind = c.get('proof_kind')
    if proof is None and kind:
        proof = (latest_doc(doc.application, 'str') if kind == 'str'
                 else _cluster_docs(doc.application, c.get('member') or '', kind).first())
    return proof is not None and _v12_waiting(_income_payload(proof, s))


def _earner_ic_rows(doc, p, c, informal, s=None, proof=None):
    """The earner's IC rows. Route 3 (``informal``): the served check with the support letter's ``proof_*``
    words laid over it (``support_letter_proof``) when there is one to compare. Else the income document's
    own Waiting state goes with the check (``_proof_still_reading``)."""
    from . import doc_chips_identity
    if informal:
        from .income_engine.identity_checks import support_letter_proof
        proof = support_letter_proof(doc, c)
        c = c if proof is None else dict(c, **proof)
    elif _proof_still_reading(doc, c, s, proof):
        c = dict(c, proof_waiting=True)
    return doc_chips_identity.v11_parent_ic_rows(p, c, informal=informal)


def _relationship_earners(application) -> list:
    """The earners whose Relationship the card can ask for: the STR holder (``_str_holder``) and every
    working member, each once."""
    from .income_engine import effective_working_members
    str_doc = latest_doc(application, 'str')
    out = [_str_holder(application, str_doc)] if str_doc is not None else []
    out += list(effective_working_members(application, any_route=True))
    return [m for m in dict.fromkeys(out or [(getattr(application, 'income_earner', '') or '').strip()]) if m]


def _with_marker_place(application, member, ic_payload):
    """The IC payload with what the served ``name_status`` cannot say laid on its check (a copy; never served).
    ``marker_out_of_place``: the served word is only 'pending', the same as a card not read yet, and the two must
    not look alike (a finding, "please check"; or Waiting: ``doc_chips_identity._v12_link_row``).
    ``link_unjudged``, before submit only: the student's name carries no father's name, so nobody can judge the
    father's link. The served word can be the birth certificate's answer instead."""
    from .income_engine import father_relationship, marker_out_of_place, student_name_for_link
    c = (ic_payload or {}).get('income_ic_check')
    if not isinstance(c, dict):
        return ic_payload
    student, name = student_name_for_link(application), (c.get('name') or '').strip()
    if marker_out_of_place(member, student, name):
        return dict(ic_payload, income_ic_check=dict(c, marker_out_of_place=True))
    if member == 'father' and before_submit(application) and father_relationship(student, name) == 'unknown':
        return dict(ic_payload, income_ic_check=dict(c, link_unjudged=True))
    return ic_payload


def _name_link_rows(application, member, ic_payload, serializer) -> list:
    """The Relationship row an earner's own IC shows: only when the card scores that earner's Relationship on
    the name link (a father linked by name only, a brother or sister; key document, "Relationship: one derived
    chip per earner"). With a better birth certificate the chip sits there, not here. Display only: the card
    scores the link once, on its own entry (``_tagged_relationship``), never on the ``parent_ic`` entry."""
    if member not in ('father', 'brother', 'sister') or member not in _relationship_earners(application):
        return []
    bc, proof = None, None
    if member == 'father':
        bc_doc = latest_doc(application, 'birth_certificate')
        bc = _income_payload(bc_doc, serializer)
        proof = _scored_paper(bc_doc, member, serializer) if bc_doc is not None else None
    entry = _relationship_entry(member, _with_marker_place(application, member, ic_payload),
                                _with_parent_side(application, bc, member, proof), None)
    if entry['missing'] or entry['track'] not in ('name_link', 'sibling_link'):
        return []
    return [r for r in entry['rows'] if r[0] == 'relationship']


def _scored_ic_rows(doc, serializer):
    """The rows of an earner's IC as the Income card SCORED them (request #90 P2f2c, gap 2): the IC against the
    paper of the chosen route, which may be a route nobody tapped, plus the Relationship when the score reads
    it off this card. Before submit the card follows one earner; another earner's IC keeps the rows of that
    earner's own route. None when no such route scores this IC: the served check stands then. The entries are
    worked out once per response (kept on the serializer, which lives for one)."""
    from .income_engine import _member_ic_doc
    app = doc.application
    entries = [e for e in _shown_income_entries(app, serializer) if e.get('doc') == 'parent_ic' and not e['missing']]
    with snapshot_unless_open(app):
        mine = {m for m in {e['member'] for e in entries}
                if getattr(_member_ic_doc(app, m), 'pk', None) == doc.pk}
    card = next((e for e in entries if e['member'] in mine and e['track'] == 'parent_ic'), None)
    if card is None:
        return None
    link = [r for e in entries if e['member'] == card['member'] and e['track'] in ('name_link', 'sibling_link')
            for r in e['rows'] if r[0] == 'relationship']
    return list(card['rows']) + link


def _shown_income_entries(app, serializer) -> list:
    """``_shown_entries`` of the application, once per serializer."""
    kept = getattr(serializer, '_scored_income_route', None)
    if kept is None or kept[0] is not app:
        kept = serializer._scored_income_route = (app, _shown_entries(income_card_input(app)))
    return kept[1]


def _shown_entries(routes) -> list:
    """The entries of the chosen route, then (before submit, when it is one earner's own) the other earners'."""
    from .card_points_income import income_route, scored_entries
    chosen = income_route(routes) or {'entries': []}
    others = [r for r in routes if r.get('earner') and r['earner'] != chosen['earner']] if chosen.get('earner') else []
    return list(chosen['entries']) + [e for r in others for e in scored_entries(r)]


def _genuine_type_rows(payload, rows) -> list:
    """The green Type chip (key document: Type is considered and shown on every income document). The row
    functions leave it out when the document is genuine, because it costs 0. Added only when the served
    genuineness verdict says so; no verdict at all adds nothing."""
    from .genuineness.bands import stored_status
    status = stored_status(payload)
    if status not in ('genuine', 'likely_genuine') or any(r[0] == 'type' for r in rows):
        return []
    return [('type', 'verified', status, False)]


def served_income_chips(doc, serializer) -> dict | None:
    """The v1.2 chips (key document, "Income") of ONE income document, in ``served_card_chips``'s shape, from
    the same row functions ``income_card_input`` reads (request #90 P2f2e). A birth certificate carries one
    Relationship row per earner it can prove (``earner``: 'mother' / 'father'). ``note`` is True on a green
    chip that is not a clean match (Probable shows green with a note, owner 9 Dec)."""
    from . import doc_chips_income, doc_chips_relationship
    from .income_engine import member_is_informal
    p, dt, app = income_doc_payload(doc, serializer), doc.doc_type, doc.application
    earners = ['']
    if dt == 'str':
        track, rows = 'str', doc_chips_income.v11_str_rows(p)
        if _str_holder(app, doc) in SIBLINGS:       # the card's own red chip: a sibling's STR proves nothing
            rows = [*rows, SIBLING_STR_ROW]
    elif dt in ('salary_slip', 'epf'):
        track, rows = 'income_proof', doc_chips_income.v11_income_proof_rows(p)
    elif dt == 'income_support_doc':
        track, rows = 'support_doc', doc_chips_income.v11_support_doc_rows(p)
    elif dt == 'parent_ic':
        track, c = 'parent_ic', p.get('income_ic_check')
        if not isinstance(c, dict):
            return None
        member = (getattr(doc, 'household_member', '') or '').strip()
        informal = bool(member) and not c.get('proof_kind') and member_is_informal(app, member)
        rows = _scored_ic_rows(doc, serializer)
        if rows is None:
            rows = _earner_ic_rows(doc, p, c, informal, serializer) + _name_link_rows(app, member, p, serializer)
    elif dt == 'birth_certificate':
        track, c = 'relationship', p.get('bc_check')
        if not isinstance(c, dict):
            return None
        earners = [m for m in _relationship_earners(app) if m in ('mother', 'father')]
        for m in ('mother', 'father'):
            p = _with_parent_side(app, p, m, _scored_paper(doc, m, serializer))
        c = p['bc_check']
        rows = [r for r in doc_chips_relationship.v11_bc_rows(p, c) if r[0] != 'relationship']
        rows += [(r[0], r[1], r[2], m) for m in earners
                 for r in doc_chips_relationship.v11_bc_rows(p, c, m) if r[0] == 'relationship']
    else:
        track, c = 'relationship', p.get('guardianship_check')
        if not isinstance(c, dict):
            return None
        rows = doc_chips_relationship.v11_guardianship_rows(p, c)
    if not (track == 'income_proof' and any(r[0] == 'type' for r in _income_proof_rows(doc, p))):
        rows = list(rows) + _genuine_type_rows(p, rows)     # never a green Type the score counts against it
    out = []
    for r in rows:
        reason = r[2] if len(r) > 2 and isinstance(r[2], str) else ''
        row = {'key': r[0], 'status': r[1], 'reason': reason,
               'note': r[1] == 'verified' and reason in ('close', 'likely_genuine')}
        if len(r) > 3 and isinstance(r[3], str) and r[3]:
            row['earner'] = r[3]
        out.append(row)
    return {'track': track, 'rows': out, 'missing': False,
            'waiting': any(r['status'] == 'unknown' and r['reason'] == 'pending' for r in out)}


# ── request #90 P2f2b: the Income card's routes, LIVE since P2f2c ───────────────────────────────────
#: The paper(s) that can prove each earner's Relationship (key document v1.2, "Relationship: one derived
#: chip per earner"), as (source, track): 'bc' = the birth certificate, 'gl' = the guardianship letter,
#: 'link' = the name link on the earner's own IC.
_RELATIONSHIP_PAPERS = {'mother': (('bc', 'relationship'),),
                        'father': (('bc', 'relationship'), ('link', 'name_link')),
                        'guardian': (('gl', 'relationship'),),
                        'brother': (('link', 'sibling_link'),), 'sister': (('link', 'sibling_link'),)}


def _income_payload(doc, s):
    return None if doc is None else income_doc_payload(doc, s)


def _with_parent_side(application, bc, member, proof):
    """The birth certificate's payload with ONE parent's side read against that parent's IC, name and IC No (key
    document, Relationship table: "Mother name and IC No vs the mother's IC", "Father name and IC No vs the
    father's IC"). A copy, never served; for any other earner the payload as it is. The mother's word replaces
    ``display_mother_status``; the father's is ``father_ic_status`` (the served ``father_status`` only knows the
    father's name inside the student's name).

    ``proof``: the income document this earner is SCORED on (None: none on file). The IC-number chain
    (``chain_verified_earner``) is asked about it, never about the tapped route's document: the documents decide
    the route, a tap never does (owner). A mother's support letter names nobody the chain can use, as before."""
    c = (bc or {}).get('bc_check')
    if member not in ('mother', 'father') or not isinstance(c, dict):
        return bc
    from .income_engine import _doc_fields
    from .income_engine.identity_checks import proof_identity
    from .link_display import bc_parent_word
    chains = proof is not None and (member == 'father' or proof.doc_type != 'income_support_doc')
    anchor = proof_identity(proof) if chains else ('', '', '')
    if member == 'mother':
        word = bc_parent_word(application, member, c.get('mother_name'), c.get('mother_nric'), proof=anchor)
        return dict(bc, bc_check=dict(c, display_mother_status=word))
    if not (c.get('father_name') or '').strip():
        return bc
    nric = (_doc_fields(latest_doc(application, 'birth_certificate')).get('bc_father_nric') or '').strip()
    word = bc_parent_word(application, member, c['father_name'], nric, proof=anchor)
    return dict(bc, bc_check=dict(c, father_ic_status=word, father_nric=nric))


def _scored_paper(doc, member, serializer):
    """The income document the card scores ``member`` on, for a chip that shows his or her side of the birth
    certificate; when the chosen route does not score this earner, the one it would be: the STR of its holder,
    else the payslip, the EPF statement, the support letter."""
    from .card_points_income import INCOME_PAPERS
    from .income_engine import _cluster_docs
    app = doc.application
    str_doc = latest_doc(app, 'str')
    kind = next((e['doc'] for e in _shown_income_entries(app, serializer)
                 if e['track'] in INCOME_PAPERS and e.get('member') == member and not e['missing']), None)
    if kind == 'str' or (kind is None and str_doc is not None and _str_holder(app, str_doc) == member):
        return str_doc
    kinds = (kind,) if kind else ('salary_slip', 'epf', 'income_support_doc')
    return next((d for d in (_cluster_docs(app, member, k).first() for k in kinds) if d is not None), None)


def _relationship_entry(member, ic_payload, bc, gl):
    """The earner's ONE Relationship entry: the better paper (``v11_best_relationship``), on the track of
    the paper it came from. No paper with a Relationship row: a missing document (every chip red); a
    brother's or sister's link scores 0 even then. Before submit a father's link nobody can judge costs nothing
    (``doc_chips_identity.father_link_rows``), and only a good birth certificate goes before it: an extra
    document never penalises the student (owner, 2026-12-13)."""
    from . import doc_chips_identity, doc_chips_relationship
    lists = []
    for source, track in _RELATIONSHIP_PAPERS.get(member, ()):
        if source == 'bc' and bc is not None and isinstance(bc.get('bc_check'), dict):
            lists.append((track, doc_chips_relationship.v11_bc_rows(bc, bc['bc_check'], member)))
        elif source == 'gl' and gl is not None and isinstance(gl.get('guardianship_check'), dict):
            lists.append((track, doc_chips_relationship.v11_guardianship_rows(gl, gl['guardianship_check'])))
        elif source == 'link' and ic_payload is not None and isinstance(ic_payload.get('income_ic_check'), dict):
            c = ic_payload['income_ic_check']
            rows = doc_chips_identity.v11_parent_ic_rows(ic_payload, c, officer=True)
            if member == 'father':
                rows = doc_chips_identity.father_link_rows(ic_payload, c, rows, bc)
                if c.get('link_unjudged') and any(r[0] == 'relationship' for r in rows):
                    lists = [(t, rs) for t, rs in lists if ('relationship', 'verified') in [r[:2] for r in rs]]
            lists.append((track, rows))
    best = doc_chips_relationship.v11_best_relationship([rows for _t, rows in lists])
    for track, rows in lists:
        if any(r is best for r in rows):
            return _entry(track, rows)
    return _missing('sibling_link' if member in ('brother', 'sister') else 'relationship')


def _ic_check_against(doc, c, proof):
    """The earner's IC check against ONE income document (key document v1.2: the STR on route 1, the
    payslip or EPF on route 2). The served check ``c`` compares the card with the TAPPED route's document,
    so it stands only when that is this document's kind (then it is this document: both take the latest).
    Else the same engine check, asked about ``proof``. A card the served check calls a wrong card stays one."""
    if proof is None or c.get('proof_kind') == proof.doc_type:
        return c
    from .income_engine.identity_checks import proof_identity, student_income_ic_check
    from .link_display import income_ic_display
    identity = proof_identity(proof)
    out = dict(c, **student_income_ic_check(doc, proof=identity))
    out.update(income_ic_display(doc, out, proof=identity))
    out['display_wrong_card'] = bool(out['display_wrong_card'] or c.get('display_wrong_card'))
    return out


def _parent_ic_entry(application, member, s, informal=False, proof=None):
    """``(entry, payload)`` of the earner's IC, read against ``proof`` (``_ic_check_against``). Route 3
    (``informal``): the served check with the support letter's ``proof_*`` words laid over it
    (``support_letter_proof``) when there is one to compare."""
    from .income_engine import _member_ic_doc
    doc = _member_ic_doc(application, member)
    p = _income_payload(doc, s)
    c = p.get('income_ic_check') if p is not None else None
    if not isinstance(c, dict):
        return _missing('parent_ic'), None
    if not informal:
        c = _ic_check_against(doc, c, proof)
        p = dict(p, income_ic_check=c)
    return (_entry('parent_ic', _earner_ic_rows(doc, p, c, informal, s, proof)),
            _with_marker_place(application, member, p))


#: Who can hold the family's STR (owner ruling 2026-09-19: "only the family's own STR count"; its recipient is a
#: parent or the guardian). A brother's or sister's STR proves nothing here, whoever's IC is in that slot.
_STR_HOLDERS = ('father', 'mother', 'guardian')
#: The red chip of a brother's or sister's STR, on the card and in the drawer alike.
SIBLING_STR_ROW = ('relationship', 'not', 'mismatch', False)


def _str_holder(application, str_doc) -> str:
    """Whose STR it is. The STR PAGE decides, never the tapped route's payslip (review round 1, M1): the person
    named by the tag, else the declared earner, when that parent's own card (or the birth certificate's number
    for them) matches the recipient printed on the STR; else the parent or guardian it does match; else the
    person named. A parent whose card matches on BOTH the name and the number goes before any other match: a card
    that shows one short name also "matches" the page that prints that name as somebody's father (review round 2).
    A card in a brother's or sister's slot never takes the STR over (H1)."""
    from .income_engine import _member_ic_doc, _name_bucket, _nric_bucket
    from .income_engine.identity_checks import chain_verified_earner, proof_identity
    named = ((getattr(str_doc, 'household_member', '') or '').strip()
             or (getattr(application, 'income_earner', '') or '').strip())
    page = _kind, name, nric = proof_identity(str_doc)
    cards = {m: card for m in _STR_HOLDERS if (card := _member_ic_doc(application, m)) is not None}
    by_name = [m for m, card in cards.items() if _name_bucket(name, card.vision_name) == 'match']
    by_number = [m for m, card in cards.items() if _nric_bucket(nric, card.vision_nric) == 'match']
    by_chain = [m for m in _STR_HOLDERS if chain_verified_earner(application, m, proof=page)]
    matched = [m for m in by_name if m in by_number] or by_name + by_number + by_chain
    return named if not matched or named in matched else matched[0]


def _str_year(str_doc) -> dict:
    """``{'year': '2025'}`` when a four-digit year was read off the STR page, else ``{}`` (the note names the
    year of an out-of-date STR; never a guessed one). Request #90 P2f2e follow-up."""
    from .income_engine import _STR_YEAR_RE, student_str_check
    m = _STR_YEAR_RE.search(str((student_str_check(str_doc) or {}).get('year') or ''))
    return {'year': m.group(1)} if m else {}


def _str_route(application, str_doc, s, bc, gl):
    """The STR, its holder's IC against it, and the holder's Relationship (the holder: ``_str_holder``)."""
    from . import doc_chips_income
    member = _str_holder(application, str_doc)
    ic, ic_p = (_parent_ic_entry(application, member, s, proof=str_doc) if member
                else (_missing('parent_ic'), None))
    if member in ('brother', 'sister'):
        # Not a parent, not the guardian: the Relationship is red whatever papers are there.
        link = dict(_entry('relationship', [SIBLING_STR_ROW]), doc='str', member=member)
    else:
        link = _tagged_relationship(member, ic_p, _with_parent_side(application, bc, member, str_doc), gl)
    return {'kind': 'str', 'entries': [
        dict(_entry('str', doc_chips_income.v11_str_rows(_income_payload(str_doc, s))), doc='str', member=member,
             **_str_year(str_doc)),
        dict(ic, doc='parent_ic', member=member), link]}


def _tagged_relationship(member, ic_payload, bc, gl):
    """``_relationship_entry`` with the paper the note names: the father's / a sibling's name link is on the
    earner's own IC, a guardian's is the letter, else the birth certificate."""
    entry = _relationship_entry(member, ic_payload, bc, gl)
    link = entry['track'] in ('name_link', 'sibling_link')
    paper = 'parent_ic' if link else 'guardianship_letter' if member == 'guardian' else 'birth_certificate'
    return dict(entry, doc=paper, member=member)


def _proof_waiting(entry) -> bool:
    """True when the earner's income proof is on file and still being read (a 'pending' row)."""
    return any(r[2] == 'pending' for e in (entry.get('any_of') or (entry,)) for r in e['rows'] if len(r) > 2)


def _income_proof_rows(doc, p):
    """The payslip's or EPF's rows, with the Type row the serializer keeps back (a suspect slip is not shown
    as a chip). Same facts as the live rules: an informal slip with no stamp, signature or issuing body is
    red like a support letter (key document, Route 3 Type; ruling 2A), one not checked for them yet is grey
    like a letter's (also when our own approval read gave up after its retry window, ``approval_expired``: our
    fault is never a red, and the card does not change because a clock ran out), and a slip flagged as
    possibly fake (``proof_flagged``, TD-410) is amber. An approved informal slip keeps counting, with no Type
    row."""
    from .doc_chips_income import _V12_NOT_SERVED, _V12_UNAPPROVED, v11_income_proof_rows
    from .income_declaration import approval_expired, approval_missing, approval_unchecked
    from .income_shown import proof_flagged
    rows = v11_income_proof_rows(p)
    if any(r[0] == 'type' for r in rows):
        return rows
    if approval_unchecked(doc) or approval_expired(doc):
        return [('type', 'unknown', _V12_NOT_SERVED, False), *rows]
    if approval_missing(doc):
        return [('type', 'not', _V12_UNAPPROVED, False), *rows]
    return [('type', 'partial', 'suspect', False), *rows] if proof_flagged(doc, doc.doc_type) else rows


def _earner_entries(application, member, s, bc, gl):
    """One earner's entries: the income document, their IC against it, their Relationship. The DOCUMENTS on
    file decide formal or informal (principle 7: with proof for two routes, the one with fewer points): the
    payslip, the EPF statement and the support letter are each a choice, each with its own IC comparison
    (``with``), and the card points take the cheapest (``any_of``). Nothing on file: the missing paper is
    the one the occupation asks for."""
    from . import doc_chips_income, income_informal_cap
    from .income_declaration import is_informal
    from .income_engine import _cluster_docs, member_is_informal

    def entries(informal, proof_entry, doc=None):
        ic, ic_p = _parent_ic_entry(application, member, s, informal=informal, proof=doc)
        paper = _with_parent_side(application, bc, member, doc)
        return [dict(proof_entry, member=member), dict(ic, doc='parent_ic', member=member),
                _tagged_relationship(member, ic_p, paper, gl)]

    choices = []
    for doc_type in ('salary_slip', 'epf', 'income_support_doc'):
        doc = _cluster_docs(application, member, doc_type).first()
        if doc is None:
            continue
        informal, p = doc_type == 'income_support_doc', _income_payload(doc, s)
        proof = (_entry('support_doc', doc_chips_income.v11_support_doc_rows(p)) if informal else
                 _entry('income_proof', _income_proof_rows(doc, p)))
        proof = income_informal_cap.flag(dict(proof, doc=doc_type), [member] if is_informal(doc) else [])
        choices.append(entries(informal, proof, doc))
    if not choices:
        informal = member_is_informal(application, member)
        track, doc_type = ('support_doc', 'income_support_doc') if informal else ('income_proof', 'salary_slip')
        return entries(informal, dict(_missing(track), doc=doc_type))
    if len(choices) == 1:
        return choices[0]
    return [{'any_of': [dict(proof, **{'with': rest}) for proof, *rest in choices]}]


def _typed_beside_a_paper_being_read(application, member, proof, amount) -> bool:
    """Principle 10: while the earner's payslip is still being read, a typed amount that counts only because an
    STR is on file gives no colour. The payslip will say the amount."""
    from .income_engine import earner_monthly_income, has_income_support_doc
    return (amount is not None and _proof_waiting(proof)
            and earner_monthly_income(application, member)[1] == 'declared_str'
            and not has_income_support_doc(application, member))


def _salary_route(application, members, s, bc, gl, household=None):
    """One salary route of ``members``: their entries, then ONE Within limit entry on their amounts added up.
    After submit ``members`` is every working member; before submit it is one earner. ``household`` = every
    working member, for whose paper an untagged letter is."""
    from . import doc_chips_income, income_informal_cap
    from .income_engine import declared_amount
    from .income_engine.amounts import household_income_line
    entries, items, unread, still_reading, informal = [], [], [], [], []
    claimed = []        # the items again, an unproven typed amount counted: for the rule only, never for the proof
    for member in members:
        earner = _earner_entries(application, member, s, bc, gl)
        proof = earner[0]
        entries += earner
        amount, rests_on_informal = income_informal_cap.card_income(application, member, household or members)
        if _typed_beside_a_paper_being_read(application, member, proof, amount):
            amount, rests_on_informal = None, False
        if rests_on_informal:
            informal.append(member)
        if amount is None:
            first = (proof.get('any_of') or (proof,))[0]
            unread.append({'doc': first['doc'], 'member': member})
            still_reading.append(_proof_waiting(proof))
        items.append({'amount': amount, 'state': 'unreadable' if amount is None else 'read'})
        typed = declared_amount(application, member) if amount is None and not _proof_waiting(proof) else None
        claimed.append(items[-1] if typed is None else {'amount': float(typed), 'state': 'read'})
    line = household_income_line(application)
    limit = doc_chips_income.v11_within_limit(items, line)
    if not limit['over_limit']:
        # The rule is checked on the papers, and not only there (key document, principle 8): a typed amount with
        # no paper never helps (it stays unread), but one that is over the line by itself is over the line.
        typed_limit = doc_chips_income.v11_within_limit(claimed, line)
        limit, items = (typed_limit, claimed) if typed_limit['over_limit'] else (limit, items)
    row = limit['row']
    if unread and all(still_reading) and not limit['over_limit']:
        # Principle 10: a document still being read gives no colour, so the sum waits too (never red).
        row = (row[0], 'unknown', 'pending', False)
    entries.append(income_informal_cap.flag(
        dict(_entry('within_limit', [row]), doc='within_limit', unread=unread,
             counted=[i['amount'] for i in items if i['amount'] is not None]), informal))
    return {'kind': 'salary', 'entries': entries, 'over_limit': limit['over_limit']}


def before_submit(application) -> bool:
    """The Income card's role (owner ruling 2026-12-12): before submit it is the Check 1 card, after submit the
    Check 2 card. The same test as the block and the note (``card_notes``, ``services/income_gate``)."""
    return getattr(application, 'profile_completed_at', None) is None


def _earner_routes(application, members, s, bc, gl) -> list:
    """Before submit: one salary route per earner, on that earner's own papers and own amount, marked
    ``earner``. The earner the student named comes first (it settles a tie only)."""
    named = (getattr(application, 'income_earner', '') or '').strip()
    return [dict(_salary_route(application, [m], s, bc, gl, household=members), earner=m)
            for m in sorted(members, key=lambda m: m != named)]


def income_card_input(application) -> list:
    """The Income card's routes (request #90 P2f2b; key document v1.2, "Income") for
    ``card_points_income.income_card_score`` (live through ``verdict_income_salary.income_points_score``)
    and for the Income card note (``card_notes``).

    - STR route, only when an STR document is there: the STR, the STR holder's IC (``_str_holder``: the parent
      or guardian the page names) and that earner's Relationship.
    - Salary route, when the household has working members (``effective_working_members``, ``any_route``:
      extra proof can only help, principle 7): per earner the payslip, EPF or support letter on file
      (``_earner_entries``), the earner's IC against it, the Relationship. Then ONE
      household Within limit entry (``v11_within_limit`` on ``income_informal_cap.card_income``: the earner's
      monthly income, or the amount on his approved letter; against the live line ``household_income_line``);
      its ``over_limit`` makes the route Rule not met.
    - The card has two roles (owner ruling 2026-12-12). The household route above is the Check 2 card, after
      submit: a forecast on all the evidence. Before submit (``before_submit``) the card is a gate on the minimum
      papers: one salary route per earner, never added up (``_earner_routes``); the card points take one.
    Missing documents are ``_missing``; Waiting is carried by the rows ('pending'), display only."""
    from .income_engine import effective_working_members
    s = _officer_serializer()
    routes = []
    with snapshot_unless_open(application):
        bc = _income_payload(latest_doc(application, 'birth_certificate'), s)
        gl = _income_payload(latest_doc(application, 'guardianship_letter'), s)
        str_doc = latest_doc(application, 'str')
        if str_doc is not None:
            routes.append(_str_route(application, str_doc, s, bc, gl))
        members = effective_working_members(application, any_route=True)
        if members and before_submit(application):
            routes += _earner_routes(application, members, s, bc, gl)
        elif members:
            routes.append(_salary_route(application, members, s, bc, gl))
    return routes
