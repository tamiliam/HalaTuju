"""Document promotion decision — owner 2026-07-09: **stage → judge → promote-only-if-better**.

A KEY NAMED document uploaded via the Action Centre is STAGED (created not-live), read + judged, and
only PROMOTED into the live/prime slot when it is USABLE **and** at least as good as the doc already
there. Otherwise it stays staged (filed under Old / Replaced) and the existing proof keeps its slot —
so a worse or wrong re-upload can never bury a good live document. This generalises the former
STR-only keep-better guard to every key doc type.

PURE by design: every function operates on the doc objects it is handed and NEVER queries
``.documents`` — so this module carries no superseded-read obligation and stays out of
``tests.test_superseded_documents.TestStaticReadGuard``. ``resolution``, ``income_engine`` and
``pathway_engine`` are imported lazily inside the functions to avoid the
``resolution → income_engine`` import cycle. The per-type quality signals it reads
(``offer_official_status`` / ``offer_reporting_bonus`` / ``_dedup_clean_rank`` / ``student_str_check``)
are all themselves pure doc-local reads.
"""

# Phase 3 — per-type quality (owner 2026-07-09). The generic proxy below is sharpened for the doc
# types where "which copy is better" has a decisive, already-computed axis:
#   * offer_letter — OFFICIALNESS. An offer is the one KEY NAMED type with NO downstream dedup
#     safety net (it is not in ``income_engine._DEDUP_DOC_TYPES``, so ``dedupe_income_proof`` never
#     re-collapses live offers to the best). So this promote decision is the ONLY keep-better for
#     offers, and a genuine OFFICIAL public offer must outrank a conditional / private / pemakluman
#     one that happens to be uploaded later — otherwise the newer-id tiebreak would bury the good
#     offer. `unknown` (not scored yet) sits between the two so a fresh unscored offer still replaces
#     a known-bad one but never buries a confirmed-official live offer. NON-signature: it reads the
#     already-stored ``authenticity`` (computed on the forced upload extraction), so NO
#     ``MODEL_VERSION`` bump and no re-run needed.
# str / salary_slip / epf / water_bill / electricity_bill already keep the best live copy via
# ``dedupe_income_proof`` AFTER promotion, so the generic proxy is sufficient for them here.
_OFFER_OFFICIAL_RANK = {'genuine': 2, 'unknown': 1, 'not_genuine': 0}

# results_slip / semester_result are ALSO un-deduped (not in `_DEDUP_DOC_TYPES`), so promotion is
# their only keep-better. Phase 2's usable-gate already keeps a live slip when a re-upload is
# unreadable (its name / subject table / CGPA didn't read → `doc_match_verdict` unreadable/pending →
# not usable). This axis handles the NARROWER case the gate misses: TWO both-usable slips where one
# captured MORE of the document — so a fuller live slip isn't silently displaced by a thinner (e.g.
# cropped) but still-usable re-upload on the id tiebreak. NON-signature (field counts), so no
# MODEL_VERSION bump. Caveat to watch in practice: a noisy OCR read could inflate the subject count,
# so this is a soft tiebreak within usable+genuine, never a gate — the officer still overrides.


def _slip_completeness(doc):
    """Field-completeness for a results/semester slip (HIGHER = more of the document captured).
    Sits in the recency slot of the generic proxy (slips have no billing date). Pure — reads the
    stored extraction only (``read_slip`` / ``semester_check`` never query ``.documents``)."""
    dt = getattr(doc, 'doc_type', '')
    if dt == 'results_slip':
        from .academic_engine import read_slip
        s = read_slip(doc)
        return (len(s.get('names') or []), len(s.get('grades') or {}))   # subjects read, then graded
    if dt == 'higher_results':          # third route S3a: CGPA read, then subject rows read
        from .higher_results import _fields
        f = _fields(doc)[1]
        return (1 if str(f.get('cgpa') or '').strip() else 0, len(f.get('results') or []))
    if dt == 'semester_result':
        from .academic_engine import semester_check
        c = semester_check(doc) or {}
        return (sum(1 for k in ('name', 'nric', 'cgpa') if (c.get(k) or '').strip()),)  # of 3 core fields
    return (0,)


def _offer_quality(doc):
    """Quality axis for an offer letter (HIGHER better): officialness first, then a validated
    reporting summons, then the latest upload. Pure — reads stored ``authenticity``/fields only."""
    from .pathway_engine import offer_official_status, offer_reporting_bonus
    official = _OFFER_OFFICIAL_RANK.get(offer_official_status(doc), 1)
    bonus = 1 if offer_reporting_bonus(doc) else 0
    return (official, bonus, getattr(doc, 'id', 0) or 0)


def doc_quality(doc):
    """A comparable quality for a KEY NAMED doc — HIGHER is better; ``None`` means 'news, always
    replace' (mirrors ``income_engine.str_proof_quality`` returning None for a rejected STR).
    Quality is only ever compared WITHIN one ``doc_type``, so the heterogeneous tuple shapes below
    never meet.
      * STR → the currency/source ladder (``str_proof_quality``).
      * offer_letter → ``(usable, official_rank, reporting_bonus, id)`` — a genuine OFFICIAL offer
        beats a conditional/private/pemakluman one (``_offer_quality``); see the note above.
      * results_slip / semester_result → ``(usable, genuine, completeness, id)`` — a fuller slip
        (more subjects/grades, or more of name/nric/cgpa) beats a thinner but equally usable+genuine
        one (``_slip_completeness``); see the note above.
      * every other type → a proxy ``(usable, genuine, recency, id)``: a readable + correct +
        right-person doc (``doc_match_verdict == 'ok'``) beats an unreadable/wrong one; a genuine
        beats a suspect (``_doc_genuine_rank``); a newer dated income/utility doc breaks the tie
        (``_income_doc_recency``); else the latest upload (``id``, monotonic → newer). Every element
        is an int / int-tuple, so the comparison is always well-defined.
    ``usable`` leads every proxy so a usable new doc always beats a not-usable live one (and vice
    versa) before any type-specific axis is consulted."""
    from . import income_engine
    from .resolution import doc_match_verdict
    dt = getattr(doc, 'doc_type', '')
    if dt == 'str':
        return income_engine.str_proof_quality(doc)
    usable = 1 if doc_match_verdict(doc) == 'ok' else 0
    if dt == 'results_slip':            # S4 review: a higher result is never a usable SPM slip
        from .wrong_slip import fills_spm_slot
        usable = usable if fills_spm_slot(doc) else 0
    if dt == 'offer_letter':
        return (usable,) + _offer_quality(doc)
    genuine = income_engine._doc_genuine_rank(doc)
    if dt in ('results_slip', 'semester_result', 'higher_results'):
        return (usable, genuine, _slip_completeness(doc), getattr(doc, 'id', 0) or 0)
    recency = income_engine._income_doc_recency(doc) or (0, 0)
    return (usable, genuine, recency, getattr(doc, 'id', 0) or 0)


def _offer_programme(doc):
    """The programme named on an offer letter, normalised for comparison (blank when unread)."""
    vf = getattr(doc, 'vision_fields', None)
    fields = vf.get('fields') if isinstance(vf, dict) else None
    fields = fields if isinstance(fields, dict) else {}
    # S4 (2026-11-02) moves a printed code into `programme_code`. Returns (codes, name): the CODES are
    # the decisive axis (two letters with different codes are a switch even under one course name —
    # UKxxx vs UMxxx, BA272 vs BA240, DKM vs DTP), and the NAME is compared with every code removed, so
    # a pre-S4 read ("FTV - ASASI …", "NAME - UW…") and an S4 re-read ("ASASI …" + "FTV") agree.
    import re
    from .offer_course_match import COURSE_CODE_RE
    prog = (fields.get('programme') or '').upper()
    field_code = (fields.get('programme_code') or '').upper()
    codes = set(COURSE_CODE_RE.findall(prog)) | set(COURSE_CODE_RE.findall(field_code))
    rest = COURSE_CODE_RE.sub(' ', prog)
    # A leading short code: "FTV - …", "FTV-…", "BA272 …" (UiTM's own code needs no dash).
    lead = (re.match(r'\s*([A-Z]{2,4}\d{0,3})\s*[-–—:/]', rest)
            or re.match(r'\s*([A-Z]{2,3}\d{3})\s', rest))
    if lead:
        codes.add(lead.group(1))
        rest = rest[lead.end():]
    codes |= {t for t in re.findall(r'[A-Z0-9]+', COURSE_CODE_RE.sub(' ', field_code)) if t}
    for c in codes:
        rest = re.sub(rf'(?<![A-Z0-9]){re.escape(c)}(?![A-Z0-9])', ' ', rest)
    return codes, ' '.join(re.findall(r'[a-z0-9]+', rest.lower()))


def is_pathway_switch(new_doc, existing_doc):
    """Do these two offer letters describe DIFFERENT programmes — i.e. the student switched?

    The discriminator is the PROGRAMME, deliberately not the institution. Both real cases prove
    why: #13 (a genuine switch) reads "FTV - ASASI TEKNOLOGI KEJURUTERAAN" against "DSPD - DIPLOMA
    SAINS KOMPUTER" — clearly different. #107 (a re-scan of ONE letter) extracted the institution
    as "INSTITUT PENDIDIKAN GURU MALAYSIA" on one pass and "INSTITUT PENDIDIKAN GURU KAMPUS KOTA
    BHARU" on the other — the letterhead body vs the campus, from the same document — so comparing
    institutions would have called that a switch. Its programme string is identical on both passes.

    Returns False unless BOTH programmes read: an unread programme is not evidence of a switch, and
    defaulting to False keeps the ordinary quality comparison in charge.
    """
    if getattr(new_doc, 'doc_type', '') != 'offer_letter':
        return False
    (new_codes, new_name), (old_codes, old_name) = _offer_programme(new_doc), _offer_programme(existing_doc)
    if not (new_name or new_codes) or not (old_name or old_codes):
        return False
    if new_codes and old_codes and not (new_codes & old_codes):
        return True                     # different printed codes: a different programme
    return bool(new_name and old_name and new_name != old_name)


def _str_matched(doc, *, counting=False) -> bool:
    """An STR whose recipient a household card matched, on name or NRIC (False for any other doc);
    with ``counting``, only one that still COUNTS — this cycle's (current / unconfirmed), never a
    stale / future / rejected one (TD-409 review: guarding those undid TD-403)."""
    from .income_engine import student_str_check
    sc = student_str_check(doc) or {}
    return 'match' in (sc.get('name_status'), sc.get('nric_status')) and (
        not counting or sc.get('current_status') in ('current', 'unconfirmed'))


def _unread_over_a_read_ic(new_doc, existing_doc) -> bool:
    """An IC our PDF renderer was too busy to open, against a live one that HAS been read (audit fix 1.1b). The
    quality proxy ranks both "not ok" when the live card still waits for its second opinion, and the newer id won.
    A card read as the wrong person's, or as unreadable, is not protected."""
    if getattr(new_doc, 'doc_type', '') not in ('ic', 'parent_ic'):
        return False
    from .read_errors import ic_busy_read_owed
    from .resolution import doc_match_verdict
    return (ic_busy_read_owed(new_doc) and bool(existing_doc.vision_name or existing_doc.vision_nric)
            and doc_match_verdict(existing_doc) not in ('mismatch', 'unreadable'))


def _strangers_str_after_the_lock(new_doc) -> bool:
    """An STR that positively names a stranger, sent after the interview lock (audit fix 2.1a). A rejected one is
    'news' and would take the slot unread; the family's own rejected STR names nobody else, so it still does.
    The lock is asked last: it is the one question here that reads the database (the case's status)."""
    from .refile_lock import closed
    from .rerun_rejudge import _str_names_a_stranger
    return getattr(new_doc, 'doc_type', '') == 'str' and _str_names_a_stranger(new_doc) and closed(new_doc)


def should_promote(new_doc, existing_doc, *, usable):
    """Should ``new_doc`` take the live slot from ``existing_doc``?
      * after the interview lock, a paper the read judged (``refile_lock.stamped``) → its stored ``live``,
        first and alone. No stamp, or one a later read or re-file outdated → the base rules below.
      * a paper the reader would have moved after the interview lock (``refile_lock``) → never, even
        into an empty slot or as news.
      * after the lock, a family IC that is unread, numberless or another person's, while that person has a read
        IC live under any request code → keep (``refile_lock.why_ic_is_held``).
      * empty slot → promote.
      * a stranger's STR after the interview lock → keep, approved or rejected (``_strangers_str_after_the_lock``).
      * ``doc_quality(new) is None`` (NEWS — e.g. a genuine Ditolak STR) → promote, checked BEFORE
        ``usable`` (a rejected STR reads not-usable via ``doc_match_verdict``, yet a real negative
        status must still replace — load-bearing; see ``test_recognised_new_doc_still_replaces``).
      * not usable → keep the existing live doc (the new one stays staged; the circuit-breaker owns
        the escalation after repeated tries).
      * an IC we were too busy to open, over one we have read → keep (``_unread_over_a_read_ic``).
      * ``doc_quality(existing) is None`` → promote (the live doc is itself 'news' / rejected).
      * else promote iff ``quality(new) >= quality(existing)`` (equal ties promote — the fresher copy).
    """
    from .refile_lock import is_marked, stamped, why_ic_is_held
    answer = stamped(new_doc)
    if answer is not None:
        return bool(answer['live'])
    if is_marked(new_doc) or why_ic_is_held(new_doc):
        return False
    if existing_doc is None:
        return True
    if _strangers_str_after_the_lock(new_doc):
        return False
    qn = doc_quality(new_doc)
    if qn is None:
        return True
    if not usable:
        return False
    if _unread_over_a_read_ic(new_doc, existing_doc):
        return False
    qe = doc_quality(existing_doc)
    if qe is None:
        return True
    # TD-409 (ruling A: an unmatched STR never counts): an STR no household card matched — now 'pending',
    # so `usable` — never displaces a matched one that still COUNTS. A stale / future / rejected matched
    # copy is not protected: a newer STR (say the mother's, her IC not yet on file) replaces it (TD-403).
    if _str_matched(existing_doc, counting=True) and not _str_matched(new_doc):
        return False
    # A PATHWAY SWITCH is news, not a better copy of the same news (owner 2026-07-23). The
    # quality bar below assumes both documents describe the SAME fact — true for a re-scan of one
    # offer, false when the student has changed course. #13 switched from Asasi Teknologi
    # (Politeknik Nilai) to Diploma Sains Komputer and the new letter READ WORSE (its institution
    # extracted as bare "KUALA LUMPUR"); it promoted only because it still cleared the bar. Had it
    # not, the old letter would have kept the live slot and every downstream verdict would have
    # described a course the student had left. `usable` above still applies — an unreadable upload
    # can never displace a good one; this bypasses the COMPARISON, not the floor.
    if is_pathway_switch(new_doc, existing_doc):
        return True
    return qn >= qe
