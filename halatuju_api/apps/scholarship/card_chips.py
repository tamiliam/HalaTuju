"""The ONE chip adapter of the card points (ruling Q7, one source of truth): it builds the key document v1.1
(request #90) chips of the Identity, Academic and Pathway cards from the documents' STORED reads, through
the same serializer words and chip modules the screens use, and hands them to ``card_points``.
Key document: halatuju_api/docs/card-points-system.html. SHADOW in P2a: only the band-shift report calls it.

No storage, no URL, no network: it never calls the serializer's ``get_download_url`` (a signed storage URL)
and never re-reads a document, so the offline replay (netguard) can run it. It calls only the serializer's
read-word methods (``get_vision_*_verdict``, ``get_authenticity``, ``get_academic_check``,
``get_higher_check``, ``get_pathway_check``), which read the stored ``vision_fields`` and the profile.

A document still being read gives no colour (no rows, no points) and sets the card's ``waiting`` flag, a
display word only (ruling Q4): never stored, never a band. A required document that is not there counts as
every chip red (``missing``).
"""
from __future__ import annotations

from . import academic_document_rule, card_points, requirements
from .card_blocks import CARDS
from .doc_chips_academic import SLIP_IC_NOT_CAPTURED, read_check, v11_higher_rows, v11_slip_rows
from .doc_chips_identity import v11_ic_rows
from .doc_chips_offer import is_empty, is_unread, v11_offer_rows, v11_wholly_unreadable
from .document_snapshot import latest_doc, snapshot_unless_open

#: The live verdict's disqualifier codes that are a Pathway rule failing (key document: a funded or
#: overseas place, a private institution, a start year outside the intake). ``offer_not_official`` is
#: NOT one: under v1.1 a not-official offer is a red Type, so Can't verify.
PATHWAY_RULE_CODES = frozenset({'pathway_funded_or_abroad', 'pathway_offer_private',
                                'pathway_start_year_outside'})
#: Of those, the ones that mean the letter's COURSE breaks a rule (Course red).
COURSE_RULE_CODES = frozenset({'pathway_funded_or_abroad', 'pathway_offer_private'})


def _serializer():
    from .serializers.documents import ApplicantDocumentSerializer
    return ApplicantDocumentSerializer()


def doc_payload(doc, serializer=None) -> dict:
    """The serializer words the chip modules read, for ONE stored document (no download URL)."""
    s = serializer or _serializer()
    return {
        'doc_type': doc.doc_type,
        'vision_fields': doc.vision_fields if isinstance(doc.vision_fields, dict) else {},
        'authenticity': s.get_authenticity(doc),
        'vision_name_verdict': s.get_vision_name_verdict(doc),
        'vision_nric_verdict': s.get_vision_nric_verdict(doc),
        'academic_check': s.get_academic_check(doc),
        'higher_check': s.get_higher_check(doc),
        'pathway_check': s.get_pathway_check(doc),
    }


def _missing(track):
    return {'track': track, 'rows': [], 'missing': True, 'waiting': False}


def _entry(track, rows, waiting=False):
    return {'track': track, 'rows': [] if waiting else list(rows), 'missing': False, 'waiting': waiting}


def ic_entry(doc, s):
    """The student's IC. Waiting: not read yet, or our outage left the read half-done (both words '')."""
    if doc is None:
        return _missing('ic')
    p = doc_payload(doc, s)
    waiting = doc.vision_run_at is None or (not p['vision_name_verdict'] and not p['vision_nric_verdict'])
    return _entry('ic', [] if waiting else v11_ic_rows(p), waiting)


def higher_track(doc) -> str:
    """STPM has its own weights; Matric, Asasi and Diploma share one."""
    return 'stpm' if getattr(doc, 'results_kind', '') == 'stpm' else 'higher'


def slip_entry(doc, s, rule_broken=False):
    if doc is None:
        return _missing('spm_slip')
    p = doc_payload(doc, s)
    c = read_check(p)
    return _entry('spm_slip', [] if c is None else v11_slip_rows(p, c, rule_broken=rule_broken), c is None)


def higher_entry(doc, s, rule_broken=False):
    if doc is None:
        return _missing('higher')
    track = higher_track(doc)
    p = doc_payload(doc, s)
    c = read_check(p)
    rows = [] if c is None else v11_higher_rows(p, c, rule_broken=rule_broken, stpm=track == 'stpm')
    return _entry(track, rows, c is None)


def _academic_entries(required, s, slip_doc, higher_doc, rule_broken):
    acad = []
    if 'results_slip' in required:
        acad.append(slip_entry(slip_doc, s, rule_broken))
    if 'higher_results' in required:
        acad.append(higher_entry(higher_doc, s, rule_broken))
    return acad


def academic_card_input(application, required, s) -> dict | None:
    """The Academic card's input, or None when no results document is asked for. P2b1: Rule not met only
    when what the DOCUMENT SHOWS fails the gift's own rule (``academic_document_rule``, True); the chips are
    then rebuilt with ``rule_broken`` so the results row is red (key document v1.1, request #90)."""
    slip_doc = latest_doc(application, 'results_slip') if 'results_slip' in required else None
    higher_doc = latest_doc(application, 'higher_results') if 'higher_results' in required else None
    acad = _academic_entries(required, s, slip_doc, higher_doc, False)
    if not acad:
        return None
    rows = [r for e in acad for r in e['rows']]
    waiting = any(e['waiting'] for e in acad)
    broken = academic_document_rule.document_rule_answer(application, slip_doc, higher_doc, rows,
                                                         waiting=waiting) is True
    if broken:
        acad = _academic_entries(required, s, slip_doc, higher_doc, True)
    return {'routes': [acad], 'waiting': waiting, 'rule_not_met': broken,
            'type_red': False}


def offer_entry(doc, s, course_breaks_rule=False):
    """The offer letter, and whether its Type chip is red (not an official offer). A letter that cannot be
    read at all (``v11_wholly_unreadable``, key document line 90) counts as missing: every chip red, Can't
    verify, and no Type is judged on it (a letter we cannot read is not called not-official)."""
    if doc is None:
        return _missing('offer'), False
    p = doc_payload(doc, s)
    c = p['pathway_check'] if isinstance(p['pathway_check'], dict) else {}
    if v11_wholly_unreadable(p, c):
        return _missing('offer'), False
    waiting = is_empty(c) or is_unread(c)
    rows = [] if waiting else v11_offer_rows(p, c, course_breaks_rule=course_breaks_rule)
    type_red = any(r[0] == 'type' and r[1] == 'not' for r in v11_offer_rows(p, c))
    return _entry('offer', rows, waiting), type_red


def offer_letter_wholly_unreadable(doc, check) -> bool:
    """``v11_wholly_unreadable`` on one stored offer letter and its ``pathway_check`` words, for the
    band-shift report: the report reads the chip rule through this adapter and never imports a chip module
    itself (ruling Q7, the import fence). Same answer as ``offer_entry`` uses."""
    vf = doc.vision_fields if isinstance(doc.vision_fields, dict) else {}
    return v11_wholly_unreadable({'vision_fields': vf}, check)


def card_inputs(application, rule_codes=frozenset()) -> dict:
    """``{card: {'routes', 'waiting', 'rule_not_met', 'type_red'}}`` for the cards this application is
    asked for (a card with no required document is left out). ``rule_codes`` are the live verdict's
    disqualifier codes (Pathway Rule not met still comes from the live engine; Academic Rule not met
    reads the documents since P2b1, ``academic_card_input``)."""
    s = _serializer()
    out = {}
    with snapshot_unless_open(application):
        required = requirements.required_documents(application)
        if 'ic' in required:
            e = ic_entry(latest_doc(application, 'ic'), s)
            out['identity'] = {'routes': [[e]], 'waiting': e['waiting'], 'rule_not_met': False,
                               'type_red': False}
        acad = academic_card_input(application, required, s)
        if acad is not None:
            out['academic'] = acad
        if 'offer_letter' in required:
            rules = set(rule_codes) & PATHWAY_RULE_CODES
            e, type_red = offer_entry(latest_doc(application, 'offer_letter'), s,
                                      course_breaks_rule=bool(rules & COURSE_RULE_CODES))
            out['pathway'] = {'routes': [[e]], 'waiting': e['waiting'], 'rule_not_met': bool(rules),
                              'type_red': type_red}
    return out


def verdict_rule_codes(verdict) -> set:
    """Every unresolved code of the live verdict (``build_verdict``), for ``card_inputs``."""
    return {it.get('code') for f in (verdict or []) if isinstance(f, dict)
            for it in (f.get('unresolved') or []) if isinstance(it, dict)}


def _name_weight_one_points(entry) -> int:
    """An entry's points as if Name kept weight 1 where the IC No chip is grey ONLY because our slip read
    does not keep the printed IC (``slip_ic_not_captured``). Report arithmetic, never a band."""
    rows = entry.get('rows') or ()
    if entry.get('missing') or not any(r[0] == 'ic' and r[2] == SLIP_IC_NOT_CAPTURED for r in rows):
        return card_points.entry_points(entry)
    weights = card_points.WEIGHTS[entry['track']]
    return sum(card_points.chip_cost(r[1], weights.get(r[0], 0)) for r in rows)


def slip_ic_name_shift(routes, score) -> bool:
    """True when the card is Probable but would be Certain if Name kept weight 1 on the slips whose IC we
    do not capture (lead, 9 Dec: the band_shift_report count line). Counts only; changes no band."""
    if not score or score.get('band') != card_points.PROBABLE:
        return False
    routes = [r for r in (routes or ()) if r]
    alt = min(sum(_name_weight_one_points(e) for e in r) for r in routes)
    return card_points.points_band(alt) == card_points.CERTAIN


def shadow_scores(application, verdict) -> dict:
    """``{card: card_points.card_score + 'type_red'}`` for Identity, Academic and Pathway; the Academic
    card also carries ``slip_ic_name_shift`` (report only)."""
    out = {}
    for card, inp in card_inputs(application, verdict_rule_codes(verdict)).items():
        score = card_points.card_score(inp['routes'], rule_not_met=inp['rule_not_met'], waiting=inp['waiting'])
        if score is not None and card in CARDS:
            out[card] = dict(score, type_red=inp['type_red'])
            if card == 'academic':
                out[card]['slip_ic_name_shift'] = slip_ic_name_shift(inp['routes'], score)
    return out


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
