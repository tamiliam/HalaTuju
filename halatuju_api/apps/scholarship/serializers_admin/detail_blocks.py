"""The computed-block getters of the cockpit payload (verdict, award, agreement, household, interview, nudge and the rest)."""

import logging
import re

from django.core.exceptions import ObjectDoesNotExist
from django.db import DatabaseError

from .interviews import InterviewSessionSerializer, interview_schedule_payload
from .names import _admin_name_by_email


logger = logging.getLogger('apps.scholarship.services')

#: Review round 4 (S3): the faults `required_doc_rows` may meet in the documents' stored reads, the gate and
#: the requirements (a lookup or index, a missing row, a bad value, a division, a stored pattern). Named,
#: not a bare `Exception` (no noqa): the rows are advisory, so any of these serves None (not served).
_ROW_FAULTS = (DatabaseError, ObjectDoesNotExist, LookupError, ValueError, AttributeError, TypeError,
               ImportError, ArithmeticError, re.error)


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


class ServesTheDetailBlocks:
    """The computed blocks of the cockpit payload. Moved out of AdminApplicationDetailSerializer unchanged (audit A3.7)."""

    def get_officer_requests(self, obj):
        from ..services import officer_requests_state
        return officer_requests_state(obj)

    def get_disbursements(self, obj):
        from ..disbursement import disbursement_dict
        return [disbursement_dict(d) for d in obj.disbursements.all()]

    def get_has_file(self, obj):
        from ..maintenance_scope import has_file
        return has_file(obj)

    def get_maintenance_controls(self, obj):
        """S3 review M1: a PAYABLE student with no file (awarded + wallet id, not yet activated) is held
        from the COCKPIT, since no scholar file exists. `can_hold` needs the viewer (context 'admin'):
        None when the caller passed none — the screen keeps its last answer; the door re-judges. It is the
        door's own rule (`views_admin.base.may_hold`: the case half and Payments: Prepare; S4a review S2),
        never Payments: Prepare alone, so the offer equals the door."""
        from ..maintenance import can_set_substate
        from ..views_admin.base import may_hold
        admin = self.context.get('admin')
        return {'can_set_substate': can_set_substate(obj),
                'can_hold': may_hold(admin, obj) if admin is not None else None}

    def get_paid_to_date(self, obj):
        from .. import payments
        return str(payments.paid_to_date(obj))

    def _verdict(self, obj):
        """Compute the four-fact verdict ONCE per serialised application — get_verdict,
        get_proposed_award_amount and get_award_disqualifier all share it."""
        cached = getattr(obj, '_cached_verdict', None)
        if cached is None:
            from ..verdict_engine import build_verdict
            cached = build_verdict(obj)
            obj._cached_verdict = cached
        return cached

    def get_proposed_award_amount(self, obj):
        from ..award import proposed_award_amount
        amount = proposed_award_amount(obj, verdict=self._verdict(obj))
        return None if amount is None else str(amount)

    def get_award_disqualifier(self, obj):
        from ..award import verdict_disqualifier
        return verdict_disqualifier(self._verdict(obj)) or None

    def get_assigned_to_corrections(self, obj):
        from ..reopen import reviewer_correction_count
        return reviewer_correction_count(obj.assigned_to)

    def get_bursary_agreement_enabled(self, obj):
        from django.conf import settings
        return bool(getattr(settings, 'BURSARY_AGREEMENT_ENABLED', False))

    def get_bursary_agreement(self, obj):
        from django.conf import settings
        if not getattr(settings, 'BURSARY_AGREEMENT_ENABLED', False):
            return None
        from ..agreement_guard import live_agreement     # A1.13: a withdrawal's voided row is none
        if (agreement := live_agreement(obj)) is None:
            return None
        from ..serializers import BursaryAgreementSerializer
        return BursaryAgreementSerializer(agreement).data

    def get_decision_reopen_reason(self, obj):
        if obj.decision_reopened_at is None:
            return ''
        from ..reopen import open_reopen
        row = open_reopen(obj)
        return row.reason if row else ''

    def get_last_decision_reopen(self, obj):
        from ..reopen import latest_reopen
        row = latest_reopen(obj)
        if row is None:
            return None
        return {
            'reopened_by': row.reopened_by,
            'reopened_by_name': _admin_name_by_email(row.reopened_by),
            'reviewer_name': row.reviewer.name if row.reviewer else '',
            'reason': row.reason,
            'created_at': row.created_at,
            'resulted_in_change': row.resulted_in_change,
        }

    def get_anomalies(self, obj):
        """S16 Phase A: deterministic pre-interview flag list. Pure rules,
        no LLM calls. Returns ``[]`` when nothing flags. Identity NRIC/name
        mismatches are deduped out (the verdict + caveat own them)."""
        from ..anomaly_engine import detect_anomalies
        return [a for a in detect_anomalies(obj)
                if a['code'] not in self._DEDUPED_ANOMALIES]

    def get_household_check(self, obj):
        """Document-vs-stated reconciliation for the cockpit income/size verified ticks
        (2026-07-15). Non-mutating: reports what the documents/roster say and whether they
        corroborate the student's stated figures — the reviewer reconciles a mismatch."""
        from .. import income_engine
        from ..check2_confirms import household_size_confirmed_now
        size = income_engine.household_size_accounted(obj)
        # `confirmed`: the household_size_confirm Check-2 query was accepted (the student said Yes,
        # the roster count is right, or an officer resolved it; a waive is not an accept) AND today's
        # roster count and stated size are the numbers on the ask (request #913, A3: accepted numbers
        # that are not today's, or no over-count left, give no tick).
        # The cockpit then shows the roster count with a tick + "Declared: M" and uses it for
        # per-capita — a non-mutating display switch, never a rewrite of the stated size.
        live = ({'described': size['described'], 'size': size['stated']}
                if size['overcount'] else None)   # = household_size_shortfall, already computed
        size = {**size, 'confirmed': household_size_confirmed_now(obj, shortfall=live)}
        return {
            'income': income_engine.household_income_reconciliation(obj),
            'size': size,
        }

    def get_income_shown(self, obj):
        """The per-earner income answer the cockpit reads instead of re-deriving evidence from
        document presence (TD-262 chunks 2+3). One entry per roster member code — the officer's
        panel draws a member as soon as a document is TAGGED to them, which can be someone the
        wizard never listed, so narrowing this to the declared working members would leave the
        panel without an answer for exactly the earner an officer is looking at."""
        from ..income_engine import _MEMBER_ORDER
        from ..income_shown import income_shown_map
        return income_shown_map(obj, _MEMBER_ORDER)

    def get_chosen_programme(self, obj):
        """Serve the stored chosen_programme, but fill a BLANK institution for a multi-campus
        POLY diploma from the student's live offer (the selection tree offers only a programme, so
        the offer is the sole campus source — owner 2026-07-17). Read-time so it can't go stale
        waiting for a re-run/backfill; catalogue-validated + poly-only in the helper, and it never
        overwrites a non-blank institution. The write-side merge still fills the STORED value on
        offer upload; this guarantees the cockpit is right even when that hasn't fired yet."""
        from .. import offer_pathway as op
        cp = obj.chosen_programme if isinstance(obj.chosen_programme, dict) else {}
        if (cp.get('course_id') or '').startswith('POLY-') and not (cp.get('institution') or '').strip():
            inst = op.poly_institution_from_live_offer(obj)
            if inst:
                return {**cp, 'institution': inst}
        return cp

    def get_chosen_programme_display(self, obj):
        """The {title, stream} display split (card_display.programme_split): PISMP shows the constant
        degree as the title + the bidang as the stream; STPM/Matric carry the track; else stream=''."""
        from .. import card_display
        return card_display.programme_split(obj)

    def get_interview_agenda(self, obj):
        """The interviewer's folded Check-3 agenda — anomalies + the 'needs interview' verdict
        ambers + a standing Motivation & grit section. Open Check-2 queries / doc-requests are NOT
        echoed here (owner 2026-07-06); they stay in Check-2 Outstanding. ``[{code, kind, params}]``."""
        from ..views_admin import interview_agenda_full
        return interview_agenda_full(obj)

    def get_verdict(self, obj):
        """S1 verification verdict: the four-fact rollup the coordinator audits
        (identity / academic / income / pathway). Pure deterministic engine, no
        LLM calls — mirrors get_anomalies."""
        return self._verdict(obj)

    def get_ai_fact_bands(self, obj):
        """F2: the AI Prediction band per fact ({fact: band key}) from the SAME verdict as `verdict`.
        One home (`fact_bands`): the tiles and the grey line render it, the QC floor refuses on it."""
        from ..fact_bands import fact_bands
        return fact_bands(self._verdict(obj))

    def get_qc_floor_facts(self, obj):
        """F2 / I-10: the facts that stop a QC accept of a Recommend ('gap' or Rule not met), so the
        QC panel shows the floor before the 400. The birth-state fact joins on the web, as before."""
        from ..fact_bands import floor_facts
        return floor_facts(self._verdict(obj))

    def get_shows_reporting_date_box(self, obj):
        """F3 review fix 1: the cockpit's reporting-date box, ONE server answer (`course_start.shows_box`).
        The web reads this, so the box, its "Still to do" line and the Recommend refusal agree."""
        from .. import course_start
        return course_start.shows_box(obj)

    def get_second_look(self, obj):
        """LL2b: the QC panel's "Facts in doubt", read from the STORED snapshot + the reviewer's verdict
        (never a fresh engine run), and the QC's stored answers (None = not checked by the QC)."""
        from .. import second_look
        return {'in_doubt': second_look.for_application(obj),
                'answers': second_look.stored(obj.officer_verdict)}

    def get_submission_review(self, obj):
        """Check 2 STEP 1: the deterministic facts ledger + completeness gaps +
        consistency flags. Pure rules, no LLM — mirrors get_verdict / get_anomalies."""
        from ..submission_review import submission_review
        return submission_review(obj)

    def get_query_sla(self, obj):
        """Check 2 STEP 2/3: the query SLA clock for the cockpit — deadline, whether it
        lapsed, open clarify-query count, days left, whether the app is ready for
        assignment, and whether it's proceeding WITH queries still open (the
        'ready-with-open-queries' reviewer flag, design §5)."""
        from ..services import is_ready_for_assignment, query_sla
        from ..check2_queries import clarify_overflow_count
        sla = query_sla(obj)
        ready = is_ready_for_assignment(obj)
        return {
            'deadline': sla['deadline'],
            'lapsed': sla['lapsed'],
            'open_count': sla['open_count'],
            'days_left': sla['days_left'],
            'ready_for_assignment': ready,
            'proceeding_with_open_queries': ready and sla['open_count'] > 0,
            # V3 (#7): higher-priority clarify gaps crowded out by the cap right now — the cockpit
            # shows "N more queries waiting" so a capped-out query is visible to the officer.
            'clarify_overflow': clarify_overflow_count(obj),
        }

    def get_funding_estimate(self, obj):
        """Check 2: the deterministic per-pathway funding-need estimate (the gap after
        government coverage) for award sizing. Pure rules, no LLM."""
        from ..funding_estimate import estimate_funding
        return estimate_funding(obj)

    def get_resolution_items(self, obj):
        """S3 resolution queue: sync the system tickets against the live verdict AND
        the Check-2 AI clarify queries, then return the OPEN items (system + officer +
        check2) so the officer sees exactly what the student still owes. Idempotent."""
        from django.db.models import Q
        from ..resolution import sync_resolution_items
        from ..check2_queries import sync_check2_queries
        from ..serializers import ResolutionItemSerializer
        sync_resolution_items(obj)
        sync_check2_queries(obj)
        # Open items (awaiting the student) PLUS items the student has answered that no
        # officer has actioned yet (status='resolved', resolved_by='student'). The latter
        # surface in the cockpit WITH their answer so the officer can review and Accept
        # (re-stamps resolved_by → officer, leaving the queue) or Ask again (reopen).
        queue = obj.resolution_items.filter(
            Q(status='open') | Q(status='resolved', resolved_by='student')
        )  # ordered -created_at
        return ResolutionItemSerializer(queue, many=True).data

    def _completeness(self, obj):
        """`application_completeness` ONCE per serialised application, kept on THIS serializer (never
        on the model instance, so a later payload of the same object recomputes) — `completeness`
        and `handoff` share it, so the hand-off costs the detail GET no extra query."""
        cache = self.__dict__.setdefault('_completeness_by_obj', {})
        if id(obj) not in cache:
            from ..services import application_completeness
            cache[id(obj)] = application_completeness(obj)
        return cache[id(obj)]

    def get_completeness(self, obj):
        """Phase C: the 7-part completeness breakdown, so the admin can see
        exactly which steps a student still owes (drives the accept-gate UI)."""
        return self._completeness(obj)

    def get_handoff(self, obj):
        """Owner 28 Nov: may Recommend hand the case to QC — `{ready, missing}`, the SAME rule
        verify-accept enforces (`services.handoff_ready`). The cockpit decides from this, never from
        `completeness.complete`, which stays the full answer for every other screen."""
        from ..services import handoff_payload
        return handoff_payload(obj, self._completeness(obj))

    def get_consent_blockers(self, obj):
        """The exact gate that must clear before a shortlisted student can submit — the SAME
        list the consent POST enforces (an incomplete section, a red Identity / Academic / Pathway card
        (#90 P2c), an income document, our IC service down). Lets the cockpit answer "why can't this
        student submit yet?" instead of the owner guessing. Empty = ready to submit. The gate reads the
        verdict this serializer already built (``_verdict``), so no second engine run."""
        return list(self._consent_codes(obj))

    def _consent_codes(self, obj):
        """`consent_blockers` ONCE per serialised application (kept on THIS serializer, as `_completeness`
        is): `consent_blockers` and `required_doc_rows` share it, so the Documents panel reads the very
        answer the gate gives at no extra query (#90 P2e review round 4)."""
        cache = self.__dict__.setdefault('_consent_codes_by_obj', {})
        if id(obj) not in cache:
            from ..services import consent_blockers
            self._verdict(obj)
            cache[id(obj)] = tuple(consent_blockers(obj))
        return cache[id(obj)]

    def get_ai_card_notes(self, obj):
        """Request #90 P2c: the rows under the Identity, Academic and Pathway cards (``card_notes``):
        Found / Needed / "To make it Certain", as codes. Certain cards have no row."""
        from ..card_notes import card_notes
        from ..services.consent_blockers import FAIL_SOFT_ERRORS
        verdict = self._verdict(obj)
        try:
            return card_notes(obj, verdict)
        except FAIL_SOFT_ERRORS:  # P2c review r1 finding 4: the notes are advisory, never a 500
            import logging
            logging.getLogger('apps.scholarship.services').exception(
                'officer detail: card notes failed for application %s', obj.pk)
            return []

    def get_required_doc_rows(self, obj):
        """Request #90 P2e: every required document for the Documents panel (``required_doc_rows``)."""
        try:
            return required_doc_rows(obj, codes=self._consent_codes(obj))
        except _ROW_FAULTS:
            # Advisory rows, never a 500. None (not []) = "not served": the drawer falls back to its own rows.
            logger.exception('officer detail: required doc rows failed for application %s', obj.pk)
            return None

    def get_nudge(self, obj):
        """The "you haven't submitted yet" reminder state for the cockpit button — applicable /
        sent_at / available / available_at (see nudge.nudge_state). Server is the single source
        of truth; the FE only renders it."""
        from ..nudge import nudge_state
        return nudge_state(obj)

    def get_interview_session(self, obj):
        """Phase C: the latest interview session (draft or submitted), or None."""
        session = obj.interview_sessions.first()  # ordering = -created_at
        return InterviewSessionSerializer(session).data if session else None

    def get_interview_schedule(self, obj):
        """Interview booking state + proposed slots (reviewer view → includes the
        reviewer's other-student busy times so the propose grid greys them out)."""
        return interview_schedule_payload(obj, include_reviewer_busy=True)
