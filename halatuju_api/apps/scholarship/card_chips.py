"""The ONE chip adapter of the card points (ruling Q7, one source of truth): it builds the key document v1.1
(request #90) chips of the Identity, Academic and Pathway cards from the documents' STORED reads, through
the same serializer words and chip modules the screens use, and hands them to ``card_points``.
Key document: halatuju_api/docs/card-points-system.html. LIVE since P2b2: ``verdict_ladder`` reads the
Identity, Academic and Pathway bands through ``card_scores`` (a lazy import, so importing an engine never
loads a chip module), and the document serializer serves the same chips (``served_card_chips``, officer
payload only). The band-shift report still calls ``shadow_scores``.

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
from .card_points import CARDS        # not card_blocks: that is the consent gate's (live since P2c)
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
#: The live verdict's asks that mean the student must still confirm the course on her profile (lead
#: rulings 2 and 3, #90 P2b2): a grey Course turns AMBER (key document Pathway table, Course row).
COURSE_CONFIRM_CODES = frozenset({'pathway_confirm', 'pathway_undeclared'})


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


def ic_service_down(doc) -> bool:
    """True when OUR read service failed on this IC (a service error, not a file the student must send
    again): the same decode-vs-service split the gate's ``ic_service_down`` uses (TD-080). Key document
    "A document still being read gives no colour" and "What blocks consent" (our own IC check service being
    down is a system block, no card shows it): the card waits, never a red chip (lead ruling 1, 10 Dec)."""
    from .read_errors import is_ic_decode_error
    err = getattr(doc, 'vision_error', '') or ''
    return bool(err) and not is_ic_decode_error(err)


def ic_entry(doc, s):
    """The student's IC. Waiting: not read yet, our outage left the read half-done (both words ''), or our
    read service failed on it (``ic_service_down``): no colour, no points."""
    if doc is None:
        return _missing('ic')
    p = doc_payload(doc, s)
    waiting = (doc.vision_run_at is None or ic_service_down(doc)
               or (not p['vision_name_verdict'] and not p['vision_nric_verdict']))
    # TD-390: a deferred IC No is a tie we cannot check (card_points); the payload's '' word IS the one check.
    deferred = not waiting and not p['vision_nric_verdict']
    return dict(_entry('ic', [] if waiting else v11_ic_rows(p), waiting), ic_no_deferred=deferred)


def higher_track(doc, check=None) -> str:
    """STPM has its own weights; Matric, Asasi and Diploma share one. The kind is the upload's
    ``results_kind``; a legacy row with none falls back to the kind the read check holds (``kind_held``,
    the student's results held: the same source ``results_kind`` is written from, S3a)."""
    kind = getattr(doc, 'results_kind', '') or ''
    if not kind and isinstance(check, dict):
        kind = check.get('kind_held') or ''
    return 'stpm' if kind == 'stpm' else 'higher'


def slip_entry(doc, s, rule_broken=False):
    if doc is None:
        return _missing('spm_slip')
    p = doc_payload(doc, s)
    c = read_check(p)
    return _entry('spm_slip', [] if c is None else v11_slip_rows(p, c, rule_broken=rule_broken), c is None)


def higher_entry(doc, s, rule_broken=False):
    if doc is None:
        return _missing('higher')
    p = doc_payload(doc, s)
    c = read_check(p)
    track = higher_track(doc, p['higher_check'])
    rows = [] if c is None else v11_higher_rows(p, c, rule_broken=rule_broken, stpm=track == 'stpm')
    return _entry(track, rows, c is None)


def _academic_entries(required, s, slip_doc, higher_doc, rule_broken):
    """``(slip entry or None, higher entry or None)``: one entry per results document asked for."""
    slip = slip_entry(slip_doc, s, rule_broken) if 'results_slip' in required else None
    higher = higher_entry(higher_doc, s, rule_broken) if 'higher_results' in required else None
    return slip, higher


def results_shape(application):
    """``(mode, routes)`` of the gift's results rule: the mode ('own' / 'any' / 'all', or None when there is
    no results rule or no readable rule) and the set of groups it names ('spm', 'post_spm'). Reads the same
    ``criteria.tree_of`` the gate reads; a refused tree or no intake reads as no rule."""
    from . import criteria
    cohort = getattr(application, 'cohort', None)
    if cohort is None:
        return None, frozenset()
    try:
        tree = criteria.tree_of(cohort)
    except criteria.StoredTreeRefused:
        return None, frozenset()
    sec = criteria.section(tree, 'results')
    if not sec:
        return None, frozenset()
    mode, groups = criteria._mode(sec)
    return mode, frozenset(g.get('route') for g in (groups or ()) if isinstance(g, dict))


def _holds_tertiary(application) -> bool:
    from apps.courses import public as courses_public
    return courses_public.is_tertiary(academic_document_rule._held_of(application))


def academic_routes(application, slip, higher) -> list:
    """Ruling Q3 (lead, 10 Dec; key document "Which results document counts"): the Academic card checks the
    ONE document the results decision rests on, never a sum of an either-or pair.

    - Both ('all' naming both groups): both documents, their points add up (one route of two).
    - Either ('any' naming both groups): two routes, one document each; the card takes the fewer points.
    - A rule naming one group only: that group's document.
    - Each on their own result ('own') or no results rule: the student's highest result (the higher
      results for a tertiary holder, else the SPM slip).
    Only the documents asked for are ever in a route; with one asked for, that one is the route."""
    present = [e for e in (slip, higher) if e is not None]
    if len(present) < 2:
        return [present] if present else []
    mode, groups = results_shape(application)
    both = {'spm', 'post_spm'} <= groups
    if mode == 'all' and both:
        return [[slip, higher]]
    if mode == 'any' and both:
        return [[slip], [higher]]
    if groups == {'spm'}:
        return [[slip]]
    if groups == {'post_spm'}:
        return [[higher]]
    return [[higher]] if _holds_tertiary(application) else [[slip]]


def post_spm_only(application) -> bool:
    """True when the gift's results rule asks for a post-SPM result ONLY: its one group is 'post_spm',
    under any mode. With one group the mode does not change the answer: 'own' with no 'spm' group judges
    every student on the post-SPM group (``criteria.results_ok``), and that is how a stored PNGK-only
    intake reads (``criteria.from_legacy``: a PNGK floor with no SPM bar has no SPM group). An 'own'
    rule that names both groups is each student on their own result: not post-SPM only."""
    mode, groups = results_shape(application)
    return mode is not None and groups == {'post_spm'}


def results_documents_read(application, required) -> frozenset:
    """The results documents the Academic card reads: those asked for, plus the higher results whenever
    the gift's rule asks for a post-SPM result only (owner ruling 5, 10 Dec; key document, Academic: "A
    post-SPM result only: the higher results only, the SPM slip costs 0", and "Higher results needed but
    missing: 6 or more, Can't verify"). Owed or not: a missing higher result is never Certain on the SPM
    slip. No results document asked for: none read."""
    asked = {d for d in ('results_slip', 'higher_results') if d in required}
    if asked and post_spm_only(application):
        asked.add('higher_results')
    return frozenset(asked)


def _either_routes(application, slip, higher) -> bool:
    """True when the gift takes EITHER result ('any' naming both groups) and both documents are asked for:
    the case ``academic_routes`` splits into two routes of one document each."""
    if slip is None or higher is None:
        return False
    mode, groups = results_shape(application)
    return mode == 'any' and {'spm', 'post_spm'} <= groups


def either_routes_meeting_their_group(application, slip, higher, slip_doc, higher_doc) -> list:
    """P2b2 review r1 finding 3 (key document, Academic, "Either": if only the other result meets the rule,
    that document counts instead). Of the two either-or routes, the ones whose OWN document's printed values
    do not fail that route's own group (``document_rule_answer(group=...)`` is not True). A clean SPM slip
    that fails the SPM group can no longer stand in for the post-SPM result that is her only passing way.
    An empty list means every document fails its own group: the card is Rule not met."""
    kept = []
    for group, entry, docs in (('spm', slip, {'slip_doc': slip_doc}),
                               ('post_spm', higher, {'higher_doc': higher_doc})):
        fails = academic_document_rule.document_rule_answer(
            application, rows=entry['rows'], waiting=entry['waiting'], group=group, **docs) is True
        if not fails:
            kept.append([entry])
    return kept


#: The live verdict's code for a NEEDED higher result with none on file (``higher_results.verdict_academic``).
#: Only this code: the owed codes (``higher_results_not_on_file`` / ``higher_results_not_declared``) never
#: cost the card (decisions.md, 2026-12-10, lead rulings 6-9).
HIGHER_RESULTS_MISSING = 'higher_results_missing'


def needed_higher_in_every_route(routes, higher) -> list:
    """Key document v1.2 row 357 ("Higher results needed but missing: 6 or more, Can't verify"): the missing
    higher result is scored THROUGH THE POINTS (key document line 661: the points replace every special
    cap), as a missing must-have document (every chip red) added to each route that lacks it. A route that
    already holds it is left as it is; with no route, it is the only one."""
    need = higher if higher is not None and higher.get('missing') else _missing('higher')
    routes = [r for r in (routes or ()) if r]
    if not routes:
        return [[need]]
    return [r if any(e.get('missing') and e['track'] in ('higher', 'stpm') for e in r) else r + [need]
            for r in routes]


def academic_card_input(application, required, s, rule_codes=frozenset()) -> dict | None:
    """The Academic card's input, or None when no results document is asked for. P2b1: Rule not met only
    when what the DOCUMENT SHOWS fails the gift's own rule (``academic_document_rule``, True); the chips are
    then rebuilt with ``rule_broken`` so the results row is red (key document v1.1, request #90). P2b2: the
    routes follow ruling Q3 (``academic_routes``); a post-SPM-only rule always reads the higher results
    (``results_documents_read``, owner ruling 5). ``rule_codes``: the live verdict's codes; with
    ``higher_results_missing`` the missing higher result costs every route (key document v1.2 row 357,
    ``needed_higher_in_every_route``)."""
    required = results_documents_read(application, required)
    slip_doc = latest_doc(application, 'results_slip') if 'results_slip' in required else None
    higher_doc = latest_doc(application, 'higher_results') if 'higher_results' in required else None
    slip, higher = _academic_entries(required, s, slip_doc, higher_doc, False)
    routes = academic_routes(application, slip, higher)
    if not routes:
        return None
    entries = [e for e in (slip, higher) if e is not None]
    rows = [r for e in entries for r in e['rows']]
    waiting = any(e['waiting'] for route in routes for e in route)     # the card's display flag
    # The rule is judged only once EVERY results document asked for is read (review r1 nit 3, P2b1).
    broken = academic_document_rule.document_rule_answer(
        application, slip_doc, higher_doc, rows, waiting=any(e['waiting'] for e in entries)) is True
    if not broken and _either_routes(application, slip, higher):
        routes = either_routes_meeting_their_group(application, slip, higher, slip_doc, higher_doc)
        broken = not routes                     # no route left: every document fails its own group
    if broken:
        slip, higher = _academic_entries(required, s, slip_doc, higher_doc, True)
        routes = academic_routes(application, slip, higher)
    if HIGHER_RESULTS_MISSING in set(rule_codes or ()):
        routes = needed_higher_in_every_route(routes, higher)
    return {'routes': routes, 'waiting': waiting, 'rule_not_met': broken,
            'type_red': False}


def offer_entry(doc, s, course_breaks_rule=False, course_to_confirm=False):
    """The offer letter, and whether its Type chip is red (not an official offer). A letter that cannot be
    read at all (``v11_wholly_unreadable``, key document line 90) counts as missing: every chip red, Can't
    verify, and no Type is judged on it (a letter we cannot read is not called not-official). It is marked
    ``unreadable`` (P2c review r1 finding 3) so the note asks for a clearer copy, not an upload: the letter
    IS on file. ``course_to_confirm``: the verdict still asks her to confirm the course (rulings 2 and 3)."""
    if doc is None:
        return _missing('offer'), False
    p = doc_payload(doc, s)
    c = p['pathway_check'] if isinstance(p['pathway_check'], dict) else {}
    if v11_wholly_unreadable(p, c):
        return dict(_missing('offer'), unreadable=True), False
    waiting = is_empty(c) or is_unread(c)
    # Built ONCE (review r1 finding 4): the course flags change only the Course row, never the Type row.
    rows = v11_offer_rows(p, c, course_breaks_rule=course_breaks_rule, course_to_confirm=course_to_confirm)
    type_red = any(r[0] == 'type' and r[1] == 'not' for r in rows)
    # idA: 'not_printed' is said only for an ISSUER_PRINTS_NO_IC issuer (OCR-13); its row shows no reason.
    entry = dict(_entry('offer', [] if waiting else rows, waiting), issuer_prints_no_ic=c.get('ic') == 'not_printed')
    return entry, type_red


def offer_flags(rule_codes) -> dict:
    """The live verdict's rule flags for the offer letter's chips, ONE home (``card_inputs`` and
    ``served_card_chips`` both read it, so the served chips and the verdict agree, review r1 finding 4)."""
    codes = set(rule_codes or ())
    return {'course_breaks_rule': bool(codes & PATHWAY_RULE_CODES & COURSE_RULE_CODES),
            'course_to_confirm': bool(codes & COURSE_CONFIRM_CODES)}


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
        acad = academic_card_input(application, required, s, rule_codes)
        if acad is not None:
            out['academic'] = acad
        if 'offer_letter' in required:
            rules = set(rule_codes) & PATHWAY_RULE_CODES
            e, type_red = offer_entry(latest_doc(application, 'offer_letter'), s, **offer_flags(rule_codes))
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


def card_scores(application, rule_codes=frozenset(), *, with_report=False) -> dict:
    """``{card: card_points.card_score + 'type_red'}`` for Identity, Academic and Pathway: the bands the
    live verdict reads since P2b2 (``verdict_ladder``). ``with_report`` adds the Academic card's
    ``slip_ic_name_shift`` (the band-shift report's count line, never a band)."""
    out = {}
    for card, inp in card_inputs(application, rule_codes).items():
        score = card_points.card_score(inp['routes'], rule_not_met=inp['rule_not_met'], waiting=inp['waiting'])
        if score is not None and card in CARDS:
            out[card] = dict(score, type_red=inp['type_red'])
            if with_report and card == 'academic':
                out[card]['slip_ic_name_shift'] = slip_ic_name_shift(inp['routes'], score)
    return out


def shadow_scores(application, verdict) -> dict:
    """``card_scores`` from a built verdict's rule codes, with the report's count line (band-shift report)."""
    return card_scores(application, verdict_rule_codes(verdict), with_report=True)


def application_rule_codes(application) -> set:
    """``verdict_rule_codes`` of the application's live verdict, built ONCE per serialised application: it
    reuses (and leaves) the ``_cached_verdict`` the officer detail serializer shares between its fields
    (``serializers_admin.detail_blocks._verdict``), so serving the chips adds no second engine run."""
    verdict = getattr(application, '_cached_verdict', None)
    if verdict is None:
        from .verdict_engine import build_verdict      # lazy: the engine is never loaded by importing this
        verdict = build_verdict(application)
        application._cached_verdict = verdict
    return verdict_rule_codes(verdict)


#: The document types the card points read, and the entry builder of each (the serializer's v1.1 chips).
_SERVED_ENTRY = {'ic': ic_entry, 'results_slip': slip_entry, 'higher_results': higher_entry}


def served_card_chips(doc, serializer) -> dict | None:
    """The v1.1 chips (key document) of ONE stored document, as the document serializer serves them
    (request #90 P2b2, ruling Q7 a: the same adapter the verdict reads, so the screen and the band never
    disagree on a colour). ``{'track', 'rows': [{'key', 'status', 'reason'}], 'missing', 'waiting'}``, or
    None for a document type the card points do not read. Per document: a results rule the slip fails is
    the verdict's, not shown here. The offer letter takes the SAME rule flags ``card_inputs`` passes (review
    r1 finding 4: a course to confirm is amber, a course that breaks a rule red), read off the application's
    verdict. No storage URL is built."""
    if doc.doc_type == 'offer_letter':
        entry, _type_red = offer_entry(doc, serializer, **offer_flags(application_rule_codes(doc.application)))
    elif doc.doc_type in _SERVED_ENTRY:
        entry = _SERVED_ENTRY[doc.doc_type](doc, serializer)
    elif doc.doc_type in INCOME_DOC_TYPES:
        return _served_income_chips(doc, serializer)
    else:
        return None
    rows = [{'key': r[0], 'status': r[1], 'reason': r[2] if len(r) > 2 else ''} for r in entry['rows']]
    return {'track': entry['track'], 'rows': rows, 'missing': entry['missing'], 'waiting': entry['waiting']}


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


def _earner_ic_rows(doc, p, c, informal):
    """The earner's IC rows. Route 3 (``informal``): the served check with the support letter's ``proof_*``
    words laid over it (``support_letter_proof``) when there is one to compare."""
    from . import doc_chips_identity
    if informal:
        from .income_engine.identity_checks import support_letter_proof
        proof = support_letter_proof(doc, c)
        c = c if proof is None else dict(c, **proof)
    return doc_chips_identity.v11_parent_ic_rows(p, c, informal=informal)


def _relationship_earners(application) -> list:
    """The earners whose Relationship the card can ask for: the STR holder (its member tag, else the
    declared earner) and every working member, each once."""
    from .income_engine import effective_working_members
    str_doc = latest_doc(application, 'str')
    out = [_str_holder(application, str_doc)] if str_doc is not None else []
    out += list(effective_working_members(application, any_route=True))
    return [m for m in dict.fromkeys(out or [(getattr(application, 'income_earner', '') or '').strip()]) if m]


def _name_link_rows(application, member, ic_payload, serializer) -> list:
    """The Relationship row an earner's own IC shows: only when the card scores that earner's Relationship on
    the name link (a father linked by name only, a brother or sister; key document, "Relationship: one derived
    chip per earner"). With a better birth certificate the chip sits there, not here. Display only: the card
    scores the link once, on its own entry (``_tagged_relationship``), never on the ``parent_ic`` entry."""
    if member not in ('father', 'brother', 'sister') or member not in _relationship_earners(application):
        return []
    bc = _income_payload(latest_doc(application, 'birth_certificate'), serializer) if member == 'father' else None
    entry = _relationship_entry(member, ic_payload, bc, None)
    if entry['missing'] or entry['track'] not in ('name_link', 'sibling_link'):
        return []
    return [r for r in entry['rows'] if r[0] == 'relationship']


def _genuine_type_rows(payload, rows) -> list:
    """The green Type chip (key document: Type is considered and shown on every income document). The row
    functions leave it out when the document is genuine, because it costs 0. Added only when the served
    genuineness verdict says so; no verdict at all adds nothing."""
    status = (payload.get('authenticity') or {}).get('status')
    if status not in ('genuine', 'likely_genuine') or any(r[0] == 'type' for r in rows):
        return []
    return [('type', 'verified', status, False)]


def _served_income_chips(doc, serializer) -> dict | None:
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
        rows = _earner_ic_rows(doc, p, c, informal) + _name_link_rows(app, member, p, serializer)
    elif dt == 'birth_certificate':
        track, c = 'relationship', p.get('bc_check')
        if not isinstance(c, dict):
            return None
        earners = [m for m in _relationship_earners(app) if m in ('mother', 'father')]
        rows = [r for r in doc_chips_relationship.v11_bc_rows(p, c) if r[0] != 'relationship']
        rows += [(r[0], r[1], r[2], m) for m in earners
                 for r in doc_chips_relationship.v11_bc_rows(p, c, m) if r[0] == 'relationship']
    else:
        track, c = 'relationship', p.get('guardianship_check')
        if not isinstance(c, dict):
            return None
        rows = doc_chips_relationship.v11_guardianship_rows(p, c)
    rows = list(rows) + _genuine_type_rows(p, rows)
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


def _relationship_entry(member, ic_payload, bc, gl):
    """The earner's ONE Relationship entry: the better paper (``v11_best_relationship``), on the track of
    the paper it came from. No paper with a Relationship row: a missing document (every chip red); a
    brother's or sister's link scores 0 even then."""
    from . import doc_chips_identity, doc_chips_relationship
    lists = []
    for source, track in _RELATIONSHIP_PAPERS.get(member, ()):
        if source == 'bc' and bc is not None and isinstance(bc.get('bc_check'), dict):
            lists.append((track, doc_chips_relationship.v11_bc_rows(bc, bc['bc_check'], member)))
        elif source == 'gl' and gl is not None and isinstance(gl.get('guardianship_check'), dict):
            lists.append((track, doc_chips_relationship.v11_guardianship_rows(gl, gl['guardianship_check'])))
        elif source == 'link' and ic_payload is not None and isinstance(ic_payload.get('income_ic_check'), dict):
            rows = doc_chips_identity.v11_parent_ic_rows(ic_payload, ic_payload['income_ic_check'], officer=True)
            if member == 'father':
                # His name link is his proof, so a link nobody can judge is no link (red, the same 6 points),
                # never a free grey. A card still being read keeps its Waiting row.
                rows = [('relationship', 'not', doc_chips_identity._V12_NO_NAME_LINK, False)
                        if r == ('relationship', 'unknown', 'unknown', False) else r for r in rows]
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
    return _entry('parent_ic', _earner_ic_rows(doc, p, c, informal)), p


def _str_holder(application, str_doc) -> str:
    """The STR's member tag, else the declared earner, else the person on file whose card the STR names."""
    from .income_engine import student_str_check
    return ((getattr(str_doc, 'household_member', '') or '').strip()
            or (getattr(application, 'income_earner', '') or '').strip()
            or ((student_str_check(str_doc) or {}).get('member') or ''))


def _str_route(application, str_doc, s, bc, gl):
    """The STR, its holder's IC against it, and the holder's Relationship. The holder: the STR's member tag,
    else the declared earner, else the person on file whose card the STR names (``str_check``)."""
    from . import doc_chips_income
    member = _str_holder(application, str_doc)
    ic, ic_p = (_parent_ic_entry(application, member, s, proof=str_doc) if member
                else (_missing('parent_ic'), None))
    return {'kind': 'str', 'entries': [
        dict(_entry('str', doc_chips_income.v11_str_rows(_income_payload(str_doc, s))), doc='str', member=member),
        dict(ic, doc='parent_ic', member=member), _tagged_relationship(member, ic_p, bc, gl)]}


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
    like a letter's, and a slip flagged as possibly fake (``proof_flagged``, TD-410) is amber. An approved
    informal slip keeps counting, with no Type row."""
    from .doc_chips_income import _V12_NOT_SERVED, _V12_UNAPPROVED, v11_income_proof_rows
    from .income_declaration import approval_missing, approval_unchecked
    from .income_shown import proof_flagged
    rows = v11_income_proof_rows(p)
    if any(r[0] == 'type' for r in rows):
        return rows
    if approval_unchecked(doc):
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
    from . import doc_chips_income
    from .income_engine import _cluster_docs, member_is_informal

    def entries(informal, proof_entry, doc=None):
        ic, ic_p = _parent_ic_entry(application, member, s, informal=informal, proof=doc)
        return [dict(proof_entry, member=member), dict(ic, doc='parent_ic', member=member),
                _tagged_relationship(member, ic_p, bc, gl)]

    choices = []
    for doc_type in ('salary_slip', 'epf', 'income_support_doc'):
        doc = _cluster_docs(application, member, doc_type).first()
        if doc is None:
            continue
        informal, p = doc_type == 'income_support_doc', _income_payload(doc, s)
        proof = (_entry('support_doc', doc_chips_income.v11_support_doc_rows(p)) if informal else
                 _entry('income_proof', _income_proof_rows(doc, p)))
        choices.append(entries(informal, dict(proof, doc=doc_type), doc))
    if not choices:
        informal = member_is_informal(application, member)
        track, doc_type = ('support_doc', 'income_support_doc') if informal else ('income_proof', 'salary_slip')
        return entries(informal, dict(_missing(track), doc=doc_type))
    if len(choices) == 1:
        return choices[0]
    return [{'any_of': [dict(proof, **{'with': rest}) for proof, *rest in choices]}]


def _salary_route(application, members, s, bc, gl):
    from . import doc_chips_income
    from .income_engine import earner_monthly_income
    from .income_engine.amounts import household_income_line
    entries, items, unread, still_reading = [], [], [], []
    for member in members:
        earner = _earner_entries(application, member, s, bc, gl)
        proof = earner[0]
        entries += earner
        amount, _source = earner_monthly_income(application, member)
        if amount is None:
            first = (proof.get('any_of') or (proof,))[0]
            unread.append({'doc': first['doc'], 'member': member})
            still_reading.append(_proof_waiting(proof))
        items.append({'amount': amount, 'state': 'unreadable' if amount is None else 'read'})
    limit = doc_chips_income.v11_within_limit(items, household_income_line(application))
    row = limit['row']
    if unread and all(still_reading) and not limit['over_limit']:
        # Principle 10: a document still being read gives no colour, so the sum waits too (never red).
        row = (row[0], 'unknown', 'pending', False)
    entries.append(dict(_entry('within_limit', [row]), doc='within_limit', unread=unread))
    return {'kind': 'salary', 'entries': entries, 'over_limit': limit['over_limit']}


def income_card_input(application) -> list:
    """The Income card's routes (request #90 P2f2b; key document v1.2, "Income") for
    ``card_points_income.income_card_score`` (live through ``verdict_income_salary.income_points_score``)
    and for the Income card note (``card_notes``).

    - STR route, only when an STR document is there: the STR, the STR holder's IC (the STR's member tag, else
      the declared earner) and that earner's Relationship.
    - Salary route, when the household has working members (``effective_working_members``, ``any_route``:
      extra proof can only help, principle 7): per earner the payslip, EPF or support letter on file
      (``_earner_entries``), the earner's IC against it, the Relationship. Then ONE
      household Within limit entry (``v11_within_limit`` on ``earner_monthly_income``, against the live line
      ``household_income_line``); its ``over_limit`` makes the route Rule not met.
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
        if members:
            routes.append(_salary_route(application, members, s, bc, gl))
    return routes
