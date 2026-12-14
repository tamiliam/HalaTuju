"""How old a proof is allowed to be, and which of several documents of one kind wins:
`stale_income_proof` and the de-duplication ranking.

Moved here VERBATIM from `income_engine.py` at code health H16 (2026-09-20).
Moves only: not a line of this body was reworded. See `__init__.py`.
"""
from __future__ import annotations

import re

from django.utils import timezone

from ..document_snapshot import live_docs
from .salary_figures import _doc_fields, _parse_rm
from .utilities import _parse_billing_month, _reconciled_holder_name, _utility_name_unrelated


# ``declared_income_gaps`` — the Check-2 ask about a DECLARED informal wage — now lives in
# ``income_declared_gaps.py`` (TD-262 F2), where it gained the "already shown another way" arm
# that ends the dead-end chase. Its importers name that module directly: a re-export here would
# have been a second home for the name, and a suppression to keep the linter quiet about it.


# ── Stale income document (reviewer-query automation S2) ─────────────────────
# A salary slip is monthly; reviewers routinely ask "this slip is from December — do you
# have one from the last three months?". Deterministic: if a salary slip is on file but the
# MOST RECENT one is older than ~3 months, ask for a current one. (STR staleness is already
# handled by _str_currency → 'stale'; EPF statements are often annual, so this targets
# salary slips only — exactly the reviewer behaviour.)
_INCOME_DOC_CURRENT_MONTHS = 3
#: Job-list split (owner 9 Dec 2026): a member on "Unemployed, job ended in the last 12 months"
#: (``family.RECENTLY_UNEMPLOYED``) may hold only his last slip, from before the job ended. A slip
#: not older than this many months is usable income paper for him and counts in the normal way;
#: an older one is not usable. Applies to that member only.
RECENTLY_UNEMPLOYED_SLIP_MONTHS = 12
# "Today" for a slip's age is the MALAYSIAN date (TD-209): ``timezone.localdate()``, never the UTC
# date. A caller may pass ``today=``; tests fix the day by patching ``timezone.localdate``.


def _salary_period_age_months(f, today):
    """Months between *today* and a salary slip's pay period (from its OCR'd 'period'),
    or None when the period can't be read. Reuses the tolerant month-year parser."""
    ym = _parse_billing_month(f.get('period'))
    if not ym:
        return None
    year, month = ym
    return (today.year - year) * 12 + (today.month - month)


def recently_unemployed(application, member):
    """True when the family details hold *member* and every occupation they hold for that role is
    ``family.RECENTLY_UNEMPLOYED``. A role shared with another code (two brothers, one working)
    is not, so the 12-month reading never reaches a working member's slip."""
    from ..family import RECENTLY_UNEMPLOYED, _roster_occupations
    try:
        codes = _roster_occupations(application, (member or '').strip()) if member else None
    except (AttributeError, TypeError):
        # A junk roster entry (an occupation that is not text) reads as not recently unemployed,
        # so the slip reads as it always did (review round 1: F4 passes the member, which reaches here).
        return False
    return bool(codes) and all(code == RECENTLY_UNEMPLOYED for code in codes)


def _slip_holder_earns_nothing(application, member):
    """True when the family details hold *member* and every occupation they hold for that role is a
    no-income line (``family.NON_EARNING``). A role shared with an earner (two brothers, one working)
    is not. Read like ``recently_unemployed``: a junk roster entry reads as False."""
    from ..family import NON_EARNING, _roster_occupations
    try:
        codes = _roster_occupations(application, (member or '').strip()) if member else None
    except (AttributeError, TypeError):
        return False
    return bool(codes) and all(code in NON_EARNING for code in codes)


def recent_slip_age(application, doc, today=None, member=None):
    """The pay-period age in months of *doc*, a slip read for a recently unemployed member
    (``recently_unemployed``); None for any other slip, or when the period cannot be read.

    *member* is the member the caller is asking about. Review round 1 (F4): on the STR route a
    BLANK-tagged slip counts for the earner (``identity_checks._cluster_docs``), so the slip's own
    tag cannot say whose it is; every caller that knows the member passes it. With no *member*
    (``stale_income_proof``, which asks about no one) the slip's own tag is read, as before."""
    if member is None:
        member = getattr(doc, 'household_member', '')
    member = (member or '').strip()
    if not recently_unemployed(application, member):
        return None
    return _salary_period_age_months(_doc_fields(doc), today or timezone.localdate())


def slip_too_old_for_member(application, doc, today=None, member=None):
    """True when *doc* is a slip of a recently unemployed member whose pay period is older than
    ``RECENTLY_UNEMPLOYED_SLIP_MONTHS``: it is not usable income paper, as if it were missing.
    A slip whose period cannot be read is never rejected by age; every other member's slip is
    untouched (False). *member*: the member asked about (``recent_slip_age``)."""
    age = recent_slip_age(application, doc, today, member=member)
    return age is not None and age > RECENTLY_UNEMPLOYED_SLIP_MONTHS


def stale_income_proof(application, today=None):
    """True when a salary slip is on file but NONE is current (every readable one is older
    than ~3 months) — the student should upload a recent slip. False when there is a current
    slip, no salary slip at all, or no slip period could be read (never guess from an
    unreadable date). Pure; tolerant of a test double without `.documents`.

    Job-list split: every slip of a recently unemployed member (``recently_unemployed``, read from
    the slip's own tag) is left out of the reading, whatever its age: one no older than
    ``RECENTLY_UNEMPLOYED_SLIP_MONTHS`` is his usable paper (his last slip is all he has), and an
    older one counts for nothing (review round 2, S1: the missing-paper ask covers it). Neither
    counts as current, so every other member's old slip still raises this ask as before.

    On a new case or a draft, a slip tagged to a member on a no-income line
    (``_slip_holder_earns_nothing``) is left out too: he earns nothing, so his old slip raises no
    ask. On an old case, or inside ``family_earners.before_job_split`` (the dry run's "before"),
    it is read as on live (``family_earners.reads_before_job_split``, as the F5 EPF rule does)."""
    if today is None:
        today = timezone.localdate()             # TD-209: the Malaysian date (was the server's)
    docs = getattr(application, 'documents', None)
    if docs is None:
        return False
    slips = list(live_docs(application, 'salary_slip'))
    if not slips:
        return False
    from ..family_earners import reads_before_job_split
    old_case = reads_before_job_split(application)   # as on live: an old case, or the dry run's before
    ages = []
    for s in slips:
        tag = (getattr(s, 'household_member', '') or '').strip()
        if recently_unemployed(application, tag):
            continue
        if not old_case and _slip_holder_earns_nothing(application, tag):
            continue
        age = _salary_period_age_months(_doc_fields(s), today)
        if age is not None:
            ages.append(age)
    if not ages:                                   # no readable period → don't guess
        return False
    return min(ages) > _INCOME_DOC_CURRENT_MONTHS  # the freshest slip is still stale


# ── One-live-copy dedup for income proof (owner 2026-07-05) ──────────────────────────────
# The student re-uploads the same/older salary slip or STR screenshot repeatedly; each officer
# re-request lands it in its own slot, so several LIVE copies of one person's proof pile up in the
# cockpit. We only need ONE — the most recent. This collapses a person's copies to a single live
# doc (the newest) and supersedes the rest into the Old / Replaced history. Recency:
#   salary_slip → the pay period (newest month wins); str → the shown year; epf → the statement
#   date (newest wins). A copy whose date can't be read never outranks a dated one; a non-genuine
#   copy never outranks a genuine one; ties fall to the latest upload (id).
_DEDUP_DOC_TYPES = ('salary_slip', 'str', 'epf', 'water_bill', 'electricity_bill')
# Dedup scope: these types are HOUSEHOLD-level (one per household, carry no reliable member tag),
# so they collapse across ALL members; salary_slip / epf are per-member (each earner has their own).
_HOUSEHOLD_WIDE_DEDUP = ('str', 'water_bill', 'electricity_bill')


def _doc_genuine_rank(doc):
    """1 when the doc is NOT flagged non-genuine (genuine / never-scored), 0 when its genuineness is
    suspect / not_<type> / wrong-type / low-confidence. Dedup ranks this FIRST so a non-genuine copy
    (a SARA letter in the STR slot, an EPF filed as a payslip) can NEVER supersede a genuine one — we
    keep the real document even when a fake / wrong-type copy is newer."""
    from ..genuineness.bands import stored_status
    st = stored_status(getattr(doc, 'vision_fields', None)).strip()        # TD-293
    return 1 if st in ('', 'genuine', 'likely_genuine') else 0


def _income_doc_recency(doc):
    """A sortable recency value for a de-dupable income-proof doc (higher = keep), or None when no
    date can be read. salary_slip → (year, month) pay period; str → (year, 0) of the shown year;
    epf → (year, month) of the statement date (year-only if that's all that reads); water/electricity
    bill → (year, month) of the billing period."""
    dt = getattr(doc, 'doc_type', '')
    f = _doc_fields(doc)
    if dt == 'salary_slip':
        return _parse_billing_month(f.get('period'))          # (y, m) or None
    if dt in ('water_bill', 'electricity_bill'):
        return _parse_billing_month(f.get('billing_period'))  # newest billing month wins
    if dt == 'epf':
        ym = _parse_billing_month(f.get('statement_date'))
        if ym:
            return ym
        m = re.search(r'(20\d{2})', str(f.get('year') or f.get('statement_date') or ''))
        return (int(m.group(1)), 0) if m else None
    if dt == 'str':
        m = re.search(r'(20\d{2})', str(f.get('year') or ''))
        return (int(m.group(1)), 0) if m else None
    return None


def _dedup_clean_rank(doc):
    """A quality gate in the dedup sort. Utility bills (owner 2026-07-08): a genuine,
    readable bill in a KNOWN holder's name (student / declared parent / roster) outranks a
    stranger-named or unreadable one — so a newer wrong-name / unreadable scan can never bury a
    clean, verified bill. Payslip / EPF (audit fix 2.1a): one judged 'mismatch' (a stranger's, the wrong
    paper) ranks 0, so it never buries a good copy filed under another request. Returns 1 for every
    other doc, so the STR ordering is unchanged."""
    dt = getattr(doc, 'doc_type', '')
    if dt in ('salary_slip', 'epf'):
        from ..resolution import doc_match_verdict
        return 0 if doc_match_verdict(doc) == 'mismatch' else 1
    if dt not in ('water_bill', 'electricity_bill'):
        return 1
    app = getattr(doc, 'application', None)
    f = _doc_fields(doc)
    name = (f.get('name', '') or '').strip()
    if app is not None and _utility_name_unrelated(app, _reconciled_holder_name(app, name)):
        return 0                                              # a stranger's bill — demote
    if not (f.get('address', '') or '').strip():
        return 0                                              # address unreadable
    if _parse_rm(f.get('amount')) is None:
        return 0                                              # amount unreadable
    return 1


#: TD-718 (owner ruling 2026-11-25; repair rounds 4-5): the household STR de-dupe ranks the live
#: currency (``student_str_check``) in THREE tiers — HIGHER wins, across household members. The tier
#: lifts a copy ABOVE the base order only on POSITIVE evidence, never on absence of evidence, and never
#: on a judgement that can change after the de-dupe ran (which ICs are on file, how they read). And
#: (round 5) only on evidence that is ON THE PAGE ITSELF plus the household's IC cards — never on
#: evidence borrowed from another income document:
#:   2 — an approval (``current`` / ``unconfirmed``) whose OWN recipient name or NRIC hits a household
#:       member's IC card (``str_route.str_recipient_hits_a_household_card``), taken WITHOUT the
#:       IC-number chain: ``chain_verified_earner`` compares the birth certificate with the NEWEST live
#:       STR, so while two copies are live an outsider's approval borrowed the family's newer page's
#:       match and buried it (round 5). The check's own 'match' is required too, so tier 2 always
#:       implies the TD-409 same-slot guard ``promotion._str_matched(doc, counting=True)`` — the same
#:       idea, minus the chain (a test pins the implication). No lower tier ever supersedes it, whatever
#:       the dates — not even a rejection filed under ANOTHER member (owner 2026-07-07: a valid, genuine,
#:       approved STR wins regardless of the member tag). In the SAME slot a rejection still replaces it
#:       through ``promotion.should_promote`` (a rejection is news).
#:   1 — every OTHER approval (no own card hit: not judged yet, pending our read, a stranger's, or one
#:       matched only through the birth-certificate chain), plus
#:       ``rejected`` and ``unreadable`` (amber, passes the gate): between themselves the base order
#:       (has-a-date, recency, upload) decides exactly as before TD-718, so a newer unread page replaces
#:       a rejection or an unmatched approval, and a newer rejection replaces an unread page. A
#:       stranger's copy is NOT demoted below this (round 3's stranger tier is gone): that verdict
#:       depends on the ICs on file and their OCR, so it can be wrong or late.
#:   0 — every other state (``not_approved``, ``wrong_type``, ``stale``, ``future``, blank / unknown):
#:       all fail the gate, so none may supersede tiers 1-2. Agrees with the same-slot order in
#:       ``str_route._STR_CURRENCY_RANK`` (unreadable above not_approved / stale / future / wrong_type).
_STR_APPROVED_STATES = ('current', 'unconfirmed')      # the same pair as promotion._str_matched(counting=True)
_STR_DEDUP_TIER = {'current': 1, 'unconfirmed': 1, 'rejected': 1, 'unreadable': 1}   # 2: own-card approval
#: Every NON-STR doc gets this constant, so this tier never changes the salary / EPF / bill ordering.
_NON_STR_DEDUP_TIER = 1


def _dedup_str_rank(doc):
    """TD-718 (rounds 4-5): 2 for an approval whose OWN recipient name or NRIC hits a household IC card
    (``str_recipient_hits_a_household_card``, no IC-number chain; the same idea as
    ``promotion._str_matched(doc, counting=True)``, minus the chain, so tier 2 implies it); 1 for every
    other approval (unjudged, pending, a stranger's, or matched only through the chain), a rejection and
    an unread page; 0 for every other state; ``_NON_STR_DEDUP_TIER`` for every NON-STR doc. Pure; never
    raises on an empty reading or a doc with no application."""
    if getattr(doc, 'doc_type', '') != 'str':
        return _NON_STR_DEDUP_TIER
    from .str_route import str_recipient_hits_a_household_card, student_str_check
    sc = student_str_check(doc) or {}
    state = sc.get('current_status')
    if (state in _STR_APPROVED_STATES and 'match' in (sc.get('name_status'), sc.get('nric_status'))
            and str_recipient_hits_a_household_card(doc)):
        return 2
    return _STR_DEDUP_TIER.get(state, 0)


def _dedup_person_rank(doc):
    """Audit fix 2.1a: after the interview lock, 0 for a payslip or EPF that is another person's, so it ranks below
    every copy that is not, however genuine it is. 1 for every other doc. A number that is off under the person's own
    name is a misread, not another person (application 73, below)."""
    from ..refile_lock import strangers_proof
    return 0 if strangers_proof(doc) else 1


def income_dedup_rank(doc):
    """Which live copy of an income proof KEEPS the slot — HIGHER wins. Reads stored fields, and
    for a paper that clashes with its person also whether the case is locked (``_dedup_person_rank``).

    ⚠ GENUINENESS LEADS, and that is the whole point: a non-genuine copy may never supersede a
    genuine one (but for another person's paper after the lock, ``_dedup_person_rank``). It is
    deliberately a DIFFERENT order from ``promotion.doc_quality``, which leads with ``usable`` — and the difference is not academic. Application 73 holds a genuine payslip
    whose OCR misread one digit of the earner's IC (so it reads NOT usable) beside a WhatsApp photo
    scored ``not_salary`` that read no identity at all (so nothing contradicts, and it reads
    usable). By ``doc_quality`` the photo wins; by this rank the payslip does. At upload both run —
    promotion first, then ``dedupe_income_proof`` — so the de-dup is what makes the promote proxy
    safe for these types, and any OTHER caller settling an income slot must run this one too.
    TD-718: for STR, the currency TIER comes second (``_dedup_str_rank``: an approval whose own page
    hits a household IC card 2; any other approval, a rejection or an unread page 1; every failing
    state 0) — the STR dedupe is household-wide, so without it a newer received / application page
    filed under another member buried a live Lulus or a live amber page. Only positive evidence on the
    page itself (its name or NRIC hits a card) lifts an approval above the base order (rounds 4-5),
    so an approval nobody matched yet — an outsider's, one whose member's IC is not on file, or one
    matched only through the birth-certificate chain (which reads the newest live STR, not this page) —
    competes with the family's own pages by the usual date and upload order.
    """
    return (_dedup_person_rank(doc), _doc_genuine_rank(doc), _dedup_str_rank(doc), _dedup_clean_rank(doc),
            1 if _income_doc_recency(doc) else 0,
            _income_doc_recency(doc) or (0, 0), doc.id)


def dedupe_income_proof(application, member, doc_type):
    """Collapse LIVE copies of ``doc_type`` to a SINGLE best live doc, superseding the rest into
    Old / Replaced. Ranks by (genuine, STR tier, has-a-date, recency, id): a genuine copy is never
    superseded by a non-genuine one; an approved STR whose own recipient hits a household card never by
    any other STR, and any other approval, a rejected or an unread one never by a failing state (TD-718,
    ``_dedup_str_rank``; between those the usual order decides); then the newest pay month /
    latest-dated STR wins, then the latest upload.
    Runs across request_codes (an officer re-request no longer leaves a parallel live copy). Retains
    the superseded rows + blobs — never a hard delete. Returns the superseded ids.

    Scope differs by type: salary_slip / epf are PER-MEMBER (each earner has their own), so they
    dedup within ``member``. STR + utility bills are HOUSEHOLD-level (``_HOUSEHOLD_WIDE_DEDUP``) —
    STR pays ONE recipient per household, and utility bills / STR screenshots are re-uploaded under
    an inconsistent (often blank) member tag — so they collapse across ALL members of the
    application, ignoring the passed ``member``. Utility bills additionally rank a clean, readable,
    known-holder bill above a stranger-named / unreadable one (``_dedup_clean_rank``) so a newer bad
    scan never buries a verified bill (owner 2026-07-08)."""
    if doc_type not in _DEDUP_DOC_TYPES:
        return []
    docs = getattr(application, 'documents', None)
    if docs is None:
        return []
    q = docs.filter(doc_type=doc_type, superseded_at__isnull=True)
    if doc_type not in _HOUSEHOLD_WIDE_DEDUP:   # salary/epf: per-member; STR + utility: household-wide
        q = q.filter(household_member=member)
    live = list(q)
    if len(live) < 2:
        return []
    live.sort(key=income_dedup_rank, reverse=True)
    keep, losers = live[0], live[1:]
    ids = [d.id for d in losers]
    import logging
    from django.db import IntegrityError, transaction
    from django.utils import timezone as _tz
    # TD-115 (A1.8): supersede the losers FIRST, then re-tag the keep — the slot's unique index admits
    # one live row, and the inherited member may be a loser's still-live slot. One transaction.
    with transaction.atomic():
        docs.filter(id__in=ids).update(superseded_at=_tz.now(), superseded_by=keep)
        # Preserve recipient attribution: if the kept STR copy is blank-tagged but a superseded sibling
        # names the recipient, inherit it so the cockpit still shows e.g. "Mother's STR proof".
        if doc_type == 'str' and not (getattr(keep, 'household_member', '') or '').strip():
            for d in losers:
                m = (getattr(d, 'household_member', '') or '').strip()
                if m:
                    keep.household_member = m
                    for attempt in (1, 2):
                        try:
                            with transaction.atomic():      # savepoint: a rival must not 500 the upload
                                keep.save(update_fields=['household_member'])
                            break
                        except IntegrityError:
                            if attempt == 1:    # a rival went live in that slot: it loses to keep, retry once
                                docs.filter(doc_type=doc_type, household_member=m,
                                            request_code=keep.request_code, superseded_at__isnull=True,
                                            ).exclude(id=keep.id).update(
                                    superseded_at=_tz.now(), superseded_by=keep)
                                continue
                            keep.household_member = ''   # still clashing: stay untagged, log, no 500
                            logging.getLogger('apps.scholarship.income_engine').warning(
                                'AUDIT str_dedupe_retag_conflict app=%s doc=%s member=%r',
                                getattr(application, 'id', None), keep.id, m)
                    break
    return ids
