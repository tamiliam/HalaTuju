"""The STR route: the words a decision letter uses, the currency and recognised sources, the
recipient-to-household match, proof quality, and the student-facing STR check.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
from __future__ import annotations

import re

from django.utils import timezone

from ..read_errors import ic_second_opinion_deferred, read_deferred
from ..stored_figure import figure_text, stored_text
from .buckets import _name_bucket, _nric_bucket, _romanised_near_miss
from .identity_checks import _member_ic_doc, chain_verified_earner
from .relationships import _MEMBER_ORDER


# TD-718 R3/R7: 'tidak lulus', 'tidak diluluskan' and 'not approve(d)' are rejections (checked BEFORE the
# approved test, on the lower-cased, whitespace-collapsed status, so they never read approved).
_STR_REJECTED_WORDS = ('tolak', 'tidak layak', 'tidak lulus', 'tidak diluluskan', 'gagal', 'reject',
                       'not approve')
# Positive STR approval signals (TD-718 R3, strict): the WHOLE word "Lulus" (so "Lulus Rayuan" and
# "Lulus (Dalam Proses Bayaran)" approve, but "KeLULUSan" in "Dalam Proses Kelulusan" / "Menunggu
# Kelulusan" does not), "diluluskan", the exact phrase "Kekal Kelulusan Asal", or 'approve' as a
# substring. NOTE: SARA's 'Layak' is deliberately NOT here — SARA (Sumbangan Asas Rahmah) is a
# different programme from STR, and the STR status on the MySTR portal is 'Lulus', never 'Layak'.
# (#5b SARA≠STR, 2026-06-11)
_STR_APPROVED_WORDS = (r'\blulus\b', r'diluluskan', r'\bkekal\s+kelulusan\s+asal\b', r'approve')
_STR_APPROVED_RE = re.compile('|'.join(_STR_APPROVED_WORDS))
# TD-718 (owner 2026-11-24): a MySTR status that says the application was only RECEIVED, or that an
# appeal is not decided yet. Anyone can apply, so neither is an approval -> 'not_approved' (red).
# "dalam proses" is a real Semakan status on its own and also covers "dalam proses rayuan" and
# "dalam proses kelulusan". An approved word is checked first and wins ("Lulus (Dalam Proses Bayaran)").
_STR_PENDING_WORDS = ('permohonan diterima', 'dalam proses')
_STR_YEAR_RE = re.compile(r'(20\d{2})')
# The three genuine MySTR proof formats (docs/scholarship/str-proof-spec.md). Anything else — a
# SALINAN / application copy, a SARA letter, a salary slip, a random doc — is classified 'unknown'
# by the extractor and is NOT an STR proof at all.
_STR_RECOGNISED_SOURCES = ('letter', 'semakan_status', 'dashboard')


# The RED band of the STR-currency ladder — states where the doc on file positively fails
# to prove a current STR (wrong kind of document, rejected, unreadable status, or a previous
# year's). Code-health S4 #13: this tuple is THE shared source of truth — the 8b4686b1
# state-split left three consumers (the cluster coach, the re-upload reconcile, the
# submission blocker) each carrying its own stale subset, so the two WORST states
# (wrong_type/unreadable) were silently treated as fine by some of them.
# NB 'unreadable' is deliberately NOT here: it is AMBER per the spec (the status token
# didn't read — misread ≠ disproven). (A never-scanned or outage-deferred doc read 'unreadable'
# too until 2026-10-24; it now reads 'unknown', in no tuple here — `_read_str_check`.)
STR_RED_STATES = ('wrong_type', 'rejected', 'stale', 'not_approved')
#: The states in which the STR FAILS as proof (TD-718 adds 'not_approved'): the income verdict falls
#: through to the salary route and the submission gate asks for salary papers (`str_not_breached`).
STR_FAILED_STATES = ('wrong_type', 'rejected', 'not_approved')
# The student coach nudges on the fixable non-green states too (an unreadable status →
# re-upload cleanly; a dateless 'unconfirmed' approval → a dated proof confirms the cycle; a
# LATER year's page → this year's STR, TD-403 — NOT red: it is nobody's fault, see `_str_currency`).
STR_COACH_STATES = STR_RED_STATES + ('unreadable', 'unconfirmed', 'future')
#: TD-403 (owner ruling 2026-10-26): the states in which an STR on file is NOT this year's income
#: proof by its YEAR — an earlier year ('stale') or a later one ('future'). Neither carries income.
STR_NOT_THIS_YEAR_STATES = ('stale', 'future')


#: Statuses an application holds BEFORE the student's Submit. Past these, a missing
#: `profile_completed_at` is a legacy row, not an unsubmitted one (`str_this_year`).
_PRE_SUBMIT_STATUSES = ('submitted', 'shortlisted')


def str_this_year(application):
    """THE ONE SEAM for "this year" in the STR rule — the calendar year an STR must be from to count
    as income proof for ``application`` (TD-403). Every reader of STR currency reaches it through
    ``_read_str_check``; ``test_td403_str_this_year.TheSeam`` fails if anything else computes it.

      * NOT YET SUBMITTED → TODAY in Malaysia (owner ruling 2026-10-26): ``timezone.localdate``
        under ``TIME_ZONE = 'Asia/Kuala_Lumpur'``, so it turns over at Malaysian midnight on
        1 January, not at UTC midnight eight hours later. Strict all year (no Jan–Mar grace).
      * SUBMITTED → the Malaysian calendar year of the SUBMISSION, ``profile_completed_at`` (owner
        ruling 2026-10-26, second part: "If the STR was current at the point of submission, we let
        it be, even if by the time the student is considered the date has passed 1 Jan"). That
        stamp is written once, at the student's Submit (``services.confirmation``), and nothing
        clears it; a reviewer's decision reopen (``reopen``) does not touch it. An STR uploaded AFTER submission (answering a request) is judged against
        the submission year too: the assessment is for that intake, and a reviewer can still ask
        for a newer one by hand.
      * A row past submission with no stamp (legacy) → its intake (cohort) year, else today.

    The test suite pins it (``conftest._str_year_pinned``) so its 2026-dated fixtures do not rot."""
    submitted_at = getattr(application, 'profile_completed_at', None)
    if submitted_at:
        return timezone.localtime(submitted_at).year
    if (getattr(application, 'status', '') or '') not in _PRE_SUBMIT_STATUSES:
        cohort_year = getattr(getattr(application, 'cohort', None), 'year', None)
        if cohort_year:
            return int(cohort_year)
    return timezone.localdate().year


def _str_currency(status_raw, year_str, cohort_year, source_type=''):
    """Structured STR currency state for the verdict (docs/scholarship/str-proof-spec.md). The
    FORMAT GATE runs first: a document that is not one of the three genuine MySTR proofs is
    ``wrong_type`` — never softened to ``unconfirmed``.

      'rejected'    — a clear negative status (Ditolak / Tidak Layak / Gagal) → RED.
      'wrong_type'  — NOT a recognised STR proof (``source_type='unknown'``: a SALINAN / SARA
                      letter / salary slip / other). NOT an STR at all → RED; the income verdict
                      falls through to the salary route.
      'not_approved'— TD-718 (owner 2026-11-24): a recognised format whose status READ as a
                      not-yet-approved word ("Permohonan Diterima", "Dalam Proses [Rayuan]") and
                      carries no approved word → RED, like a SALINAN; the salary route applies.
      'unreadable'  — a recognised format but the approval status did NOT read AND no current-cycle
                      date is shown, so approval can't be confirmed → AMBER (Unsure). NB not a claim
                      the page is cropped — the status token may simply have been misread.
      'stale'       — approved, but a readable year OLDER than the cohort year (STR is annual) → AMBER.
      'unconfirmed' — a recognised format, approved (Lulus), but NO date to pin the cycle
                      (dashboard / collapsed Semakan) → BLUE (probably current).
      'current'     — a recognised format, approved, DATED current (letter date / Semakan payment
                      date ≥ cohort year) → GREEN.

    The STR model is exactly Name · IC · Status · Year (owner 2026-07-07). Only two questions
    decide currency: **Status** — is it approved? (a readable "Lulus"/"diluluskan"; on a dashboard/
    Semakan the "Lulus" IS shown); and **Year** — is it for the current cycle? proven by a DATE (the
    letter date, or a Maklumat-Pembayaran credit date), NEVER by an amount. The approved/paid AMOUNT
    is ignored entirely — it varies without meaning and a prior-year figure is irrelevant (this
    RETIRES the old paid-amount rescue: a misread approval no longer greens off a number; a readable
    "Lulus" is required, else the doc reads 'unreadable' and a re-read / interview settles it).

    A dateless approved STR is not GREEN: a year-old dashboard/Semakan screenshot also shows
    "Lulus", so without a date we can't confirm the cycle (→ BLUE, confirm at interview / open
    Maklumat Pembayaran). A blank/legacy ``source_type`` (extracted before classification) is
    TOLERATED — it falls through to the status assessment rather than being forced to wrong_type;
    a re-run repopulates it.

    ⚠ TD-403 (owner ruling 2026-10-26): ``cohort_year`` is now THIS calendar year (``str_this_year``
    — the caller passes it), and the YEAR is asked of every recognised format, the dashboard too:
      'future'      — a recognised STR page read as a LATER year (live: a 2027 'semakan_status' page,
                      'berjaya' — next year's APPLICATION status, not an approval). Not this year's
                      proof, whatever its status says, and NOT the family's fault → never 'stale',
                      never red; the gate asks neutrally for this year's STR (``str_not_this_year``).
      'stale'       — any recognised page of an EARLIER year, on every format (a dashboard's read
                      year too, ahead of its 'unconfirmed' ceiling) and WHETHER OR NOT its status
                      read (review of 0d32b712: an unread-status 2025 page read 'unreadable', which
                      `str_not_breached` counts, so it passed where the same page saying "Lulus" was
                      blocked). So 'stale' no longer implies an approval — the chips do not claim
                      "Lulus" for it — and 'unreadable' is only ever this year's or a dateless page.
                      An earlier year's REJECTION is 'stale' too (review of 5454063c): it is not
                      news about this year, so it must not replace a live STR the way a 'rejected'
                      does (``str_proof_quality`` None). 'rejected' is this year's or a dateless one.
    No year read stays 'unconfirmed' (Probable — the officer checks)."""
    s = ' '.join((status_raw or '').lower().split())     # any case, any spacing
    st = (source_type or '').strip().lower()
    m = _STR_YEAR_RE.search(year_str or '')
    read_year = int(m.group(1)) if m else None
    this_year = int(cohort_year) if cohort_year else None
    if st != 'unknown' and read_year and this_year and read_year != this_year:
        # TD-403: another year's page is never this year's proof — read status or not, approved or
        # rejected, dashboard or not. Later → 'future' (no fault of the family's); earlier → 'stale'.
        return 'future' if read_year > this_year else 'stale'
    if any(w in s for w in _STR_REJECTED_WORDS):
        return 'rejected'
    if st == 'unknown':
        return 'wrong_type'          # not a genuine STR proof at all (SALINAN / SARA / payslip / …)
    if not _STR_APPROVED_RE.search(s):
        # TD-718: a READ status that says "received" / "appeal not decided" is not an approval (red);
        # a status that did not read at all stays amber (misread is not disproven).
        if any(w in s for w in _STR_PENDING_WORDS):
            return 'not_approved'
        return 'unreadable'          # no readable "Lulus"/"diluluskan" → STR approval can't be confirmed
    # SURFACE CEILING (owner 2026-07-07): a DASHBOARD confirms APPROVAL but is a self-service snapshot
    # that cannot certify the cycle to certainty — its max band is Probable. So an approved dashboard
    # caps at 'unconfirmed' (BLUE) regardless of any date read. Only the LETTER (dated) and the
    # SEMAKAN STATUS (dated Maklumat-Pembayaran) can reach 'current' (GREEN / Certain).
    if st == 'dashboard':
        return 'unconfirmed'
    # Letter / Semakan / blank-legacy. The Year question: a DATE (letter date / Maklumat-Pembayaran
    # credit date) pins the cycle. No date → unconfirmed (BLUE); this year → current (GREEN). (An
    # earlier or later year has already returned above, TD-403.)
    return 'current' if read_year else 'unconfirmed'


def _str_recipient_household_match(application, name, nric, tagged_member='', read_into=None):
    """Exhaustively match an STR recipient's NAME and NRIC — INDEPENDENTLY — against every
    parent/guardian (and any other roster member) whose IC is on file. Returns
    ``(name_status, nric_status, member)``.

    A genuine STR is a HOUSEHOLD benefit and the letter can carry either spouse's name/IC
    (owner 2026-07-07: "match the STR against ANY parent/guardian; only when ALL attempts fail is
    it breached"), so we try everyone — not just the declared earner — and each field settles on
    its own: a recipient whose NAME hits the father and whose NRIC hits the mother is a clean
    household match on BOTH (e.g. #45). 'match' iff the field hits any member's IC; 'mismatch' iff
    at least one IC was compared and none hit; 'no_ref' when there was nothing to compare against.
    ``member`` resolves to the name-matched member (preferred), else the nric-matched member, else
    the tagged/earner fallback.

    ``read_into`` (TD-285, owner's F1 ruling 2026-09-29), when given, is a dict that collects the
    comparison set PER FIELD (review F-A): ``name`` — the members whose IC's NAME read; ``nric`` —
    whose IC's NRIC read; ``on_file`` — whose IC is on file at all. So ``income_str_ownership``
    can tell "a stranger" from "we cannot judge" without a second read of the same ICs."""
    members = list(dict.fromkeys([m for m in ([tagged_member] + list(_MEMBER_ORDER)) if m]))
    name_hit = nric_hit = None
    name_seen = nric_seen = clean_name_seen = clean_nric_seen = earner_deferred = False
    for m in members:
        ic = _member_ic_doc(application, m)
        if ic is None:
            continue
        ic_name = (getattr(ic, 'vision_name', '') or '').strip()
        ic_nric = (getattr(ic, 'vision_nric', '') or '').strip()
        # TD-404: a name one romanised syllable away from this card (TAN AH KOW / TAN AH KAU) is not a
        # comparison this card can settle — counted as "not compared on the name", the F1 "cannot judge"
        # path (the IC/NRIC is asked), never a stranger's positive mismatch. NRIC still decides alone.
        if ic_name and name_hit is None and _romanised_near_miss(name, ic_name):
            ic_name = ''
            if read_into is not None:          # the gate asks for the STR's IC-number page (review)
                read_into.setdefault('near_miss', []).append(m)
        deferred = ic_second_opinion_deferred(ic)
        earner_deferred = earner_deferred or (deferred and m == tagged_member)
        clean_name_seen = clean_name_seen or (bool(ic_name) and not deferred)
        clean_nric_seen = clean_nric_seen or (bool(ic_nric) and not deferred)
        if read_into is not None:
            for field, value in (('on_file', True), ('name', ic_name), ('nric', ic_nric)):
                if value and m not in read_into[field]:
                    read_into[field].append(m)
        if ic_name:
            name_seen = True
            if name_hit is None and _name_bucket(name, ic_name) == 'match':
                name_hit = m
        if ic_nric:
            nric_seen = True
            if nric_hit is None and _nric_bucket(nric, ic_nric) == 'match':
                nric_hit = m
    name_status = 'match' if name_hit else ('mismatch' if (name and name_seen) else 'no_ref')
    nric_status = 'match' if nric_hit else ('mismatch' if (nric and nric_seen) else 'no_ref')
    # TD-390, scoped by review (2026-10-25): a mismatch is held back ONLY when the earner's OWN card is
    # half-read AND no cleanly-read card was compared on that field. A clean card's positive mismatch
    # always stands — another member's deferred card never clears a stranger's STR.
    held = False
    if earner_deferred and name_status == 'mismatch' and not clean_name_seen:
        name_status, held = 'no_ref', True
    if earner_deferred and nric_status == 'mismatch' and not clean_nric_seen:
        nric_status, held = 'no_ref', True
    if held and read_into is not None:
        read_into['held'] = True     # owner ruling 2026-10-25: the gate says "still checking", not pass
    return name_status, nric_status, (name_hit or nric_hit or tagged_member or '')


# STR-proof QUALITY ranking for the upload keep-better guard (owner: #83 wrong-type, #30 dashboard
# < Semakan). A re-upload must never displace a live proof of STRICTLY HIGHER quality with a thinner
# one. Quality is a tuple (currency_rank, source_rank), CURRENCY FIRST — so #112 is correctly NOT a
# regression: its live Lulus DASHBOARD (unconfirmed) outranks the older 'Dalam Proses Rayuan'
# SEMAKAN (not approved; 'not_approved' since TD-718) on currency, which dominates the source tiebreak. The source tier
# only decides ties (both Lulus + dateless): a Semakan (shows the payment-dates page → can reach
# 'current') carries MORE than a Dashboard (home totals, capped at 'unconfirmed'), which carries
# more than an unrecognised page.
# TD-403 (review of 5454063c): another year's page — earlier ('stale') or later ('future') — ranks
# BELOW an unreadable one. 'stale' used to rank above it on "stale ⇒ approved", no longer true; and an
# unreadable page of THIS year counts at the gate where another year's never does, so a blurred 2026
# re-upload must be able to replace a live 2025 STR (and neither may ever replace a current one).
# TD-718: 'not_approved' (a received / appeal-pending page) ranks with another year's page: below an
# approved copy (so it can never displace this year's Lulus) and below an unreadable one (which counts
# at the gate where it does not), above a non-STR. Unlike 'rejected' it is NOT news that must replace.
_STR_CURRENCY_RANK = {'current': 4, 'unconfirmed': 3, 'unreadable': 2, 'stale': 1, 'future': 1,
                      'not_approved': 1, 'wrong_type': 0}
_STR_SOURCE_RANK = {'letter': 3, 'semakan_status': 2, 'dashboard': 1}


def str_proof_quality(doc):
    """A comparable (currency_rank, source_rank) quality tuple for an STR proof — HIGHER is better.
    Returns ``None`` for a non-STR doc OR a 'rejected' read: a genuine Ditolak is NEWS (a real
    negative status), so it must ALWAYS replace, never be kept out by the guard."""
    sc = student_str_check(doc)
    if not sc:
        return None
    cs = sc.get('current_status', '')
    if cs == 'rejected':
        return None
    vf = getattr(doc, 'vision_fields', None)
    src = stored_text((vf.get('fields') or {}).get('source_type')) if isinstance(vf, dict) else ''   # TD-1285
    return (_STR_CURRENCY_RANK.get(cs, 0), _STR_SOURCE_RANK.get(src.lower(), 0))


def student_str_check(doc):
    """``_read_str_check`` (below) — taken ONCE per document inside a Check-2 gap pass (TD-308,
    ``str_check_memo``), and every time everywhere else."""
    if getattr(doc, 'doc_type', '') != 'str':
        return None
    from ..str_check_memo import remembered
    return remembered(doc, _read_str_check)


def str_recipient_hits_a_household_card(doc) -> bool:
    """TD-718 (repair round 5): does the recipient name or NRIC printed on THIS STR page hit a household
    member's IC card? The same ``_str_recipient_household_match`` call ``_read_str_check`` makes, with
    the same fields and the same ``tagged`` fallback, but taken WITHOUT the IC-number chain: the chain
    (``chain_verified_earner``) compares the birth certificate with the NEWEST live STR, not with this
    page, so it may not lift this page's household rank. Pure; False for a non-STR doc, a doc with no
    application or nothing read; never raises."""
    if getattr(doc, 'doc_type', '') != 'str':
        return False
    app = getattr(doc, 'application', None)
    vf = doc.vision_fields if isinstance(getattr(doc, 'vision_fields', None), dict) else {}
    f = vf.get('fields', {}) if isinstance(vf.get('fields', {}), dict) else {}
    name, nric = stored_text(f.get('recipient_name')), stored_text(f.get('recipient_nric'))   # TD-1285
    if app is None or not (name or nric):
        return False
    tagged = ((getattr(app, 'income_earner', '') or '').strip()
              or (getattr(doc, 'household_member', '') or '').strip())
    name_status, nric_status, _ = _str_recipient_household_match(app, name, nric, tagged)
    return 'match' in (name_status, nric_status)


def _read_str_check(doc):
    """For an STR document: the recipient facts (name · NRIC · status · year) matched against the
    HOUSEHOLD — every parent/guardian's IC, on name OR nric independently — plus whether it's
    CURRENT (this calendar year + approved — TD-403). Returns ``{name, nric, status, year, member,
    name_status, nric_status, current_status, ic_present}`` or None for a non-STR doc.

    name_status / nric_status: 'match' | 'mismatch' | 'no_ref' (household-level — see
    ``_str_recipient_household_match``). current_status: the STR-currency ladder (``_str_currency``)."""
    if getattr(doc, 'doc_type', '') != 'str':
        return None
    app = doc.application
    # Where the recipient resolves when neither name nor nric hits an IC: the declared earner on
    # the STR route, else the doc's own member tag.
    tagged = ((getattr(app, 'income_earner', '') or '').strip()
              or (getattr(doc, 'household_member', '') or '').strip())

    vf = doc.vision_fields if isinstance(getattr(doc, 'vision_fields', None), dict) else {}
    f = vf.get('fields', {}) if isinstance(vf.get('fields', {}), dict) else {}
    # TD-1285: a stored number never crashes. The YEAR is a figure (2026 reads as '2026'); the name,
    # NRIC and status are words: anything not text is not read ('' - an IC number stored as a number
    # has lost its leading zero, so it may never match).
    name, nric, status = (stored_text(f.get(k)) for k in ('recipient_name', 'recipient_nric', 'status'))
    year = figure_text(f.get('year'))

    ic_read_members = {'on_file': [], 'name': [], 'nric': []}
    name_status, nric_status, member = _str_recipient_household_match(
        app, name, nric, tagged, read_into=ic_read_members)
    # IC-NUMBER chain (#9): a BC↔STR IC-number match confirms the recipient is the verified earner,
    # regardless of a wrong/absent card in the slot. (Currency below is a separate test — a
    # confirmed recipient can still hold a stale/rejected STR.)
    if member and chain_verified_earner(app, member):
        name_status = nric_status = 'match'
    # TD-390 (owner ruling 2026-10-25): the match was held back ONLY because the earner's own card is
    # half-read and no clean card decides it — the income gate waits ("still checking"), never passes.
    pending_our_read = bool(ic_read_members.pop('held', False)) and 'match' not in (name_status, nric_status)

    this_year = str_this_year(app)  # TD-403: today, or the submission year once submitted
    ic = _member_ic_doc(app, member) if member else None
    return {
        'name': name, 'nric': nric, 'status': status, 'year': year,
        'member': member, 'name_status': name_status, 'nric_status': nric_status,
        # NOT READ YET (none, or deferred by OUR outage) is 'unknown' — the state the student and
        # officer screens already draw grey — never 'unreadable', which asks for a re-upload (2026-10-24).
        'current_status': ('unknown' if read_deferred(vf)
                           else _str_currency(status, year, this_year, stored_text(f.get('source_type')))),
        'ic_present': ic is not None,
        'pending_our_read': pending_our_read,
        # TD-285 (F1, F-A): whose ICs, on which FIELD, the recipient was compared against, and
        # whose IC is on file at all. Server-side only — the
        # student serializer strips it, so the documents payload is byte-identical.
        'ic_read_members': ic_read_members,
    }
