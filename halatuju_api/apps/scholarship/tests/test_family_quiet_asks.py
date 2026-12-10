"""Family list P2, review rounds 1 and 2 (quiet): which asks are family asks, and when raising one is
silent (``family_asks.family_raise_is_silent``).

Silent means only this: the raise does not clear ``query_raised_notified_at``, so the hourly sweep
does not send the student an email of its own about it. The ask itself is still raised.

* Inside the quiet pass (``quiet_sync``), only a newly raised FAMILY ask is silent. A newly raised
  non-family ask (the pathway confirm, an STPM ask, the household size confirm, device, transport)
  clears the stamp as an ordinary sync does, and so does a family ask raised together with one.
* On an OLD case (``profile_completed_at`` before ``FAMILY_EARNERS_LIVE_AT``), a newly raised family
  ask is silent in BOTH sync doors (``sync_check2_queries`` and ``sync_resolution_items``), but only
  until ``FAMILY_EARNERS_LIVE_AT + FAMILY_QUIET_DAYS`` (review round 2). A new case, or a case with no
  ``profile_completed_at``, behaves as before.
* Review round 2 (ruling Q2=A) narrowed the set to the asks whose raise truly changes at go-live:
  ``declared_income_evidence_missing`` alone. No verdict ticket is a family ask now, so the verdict
  door's silent branch is driven here by adding a ticket code to the set for the test only.

Every test sets ``FAMILY_EARNERS_LIVE_AT`` itself; none relies on the real (placeholder) value.
Invented data only."""
from contextlib import ExitStack, contextmanager
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, override_settings
from django.utils import timezone

from apps.scholarship import family_asks, stpm_asks
from apps.scholarship.check2_confirms import _PATHWAY_QUERY_KINDS
from apps.scholarship.check2_queries import sync_check2_queries
from apps.scholarship.check2_specs import (
    CLARIFY_SPECS, DOC_SPECS, _MEMBER_EPF_CODE, _MEMBER_PENSION_CODE, _MEMBER_PROOF_CODE,
    _PARENT_STATUS_CODE, _STR_IC_CODE)
from apps.scholarship.family_asks import (
    FAMILY_ASK_CODES, FAMILY_QUIET_DAYS, family_raise_is_silent, quiet_sync)
from apps.scholarship.resolution import CODE_TO_TICKET, sync_resolution_items
from apps.scholarship.services import send_due_query_emails
from apps.scholarship.tests import test_check2_queries as c2

_LIVE_AT = 'apps.scholarship.family_asks.FAMILY_EARNERS_LIVE_AT'
_FAMILY = 'declared_income_evidence_missing'          # THE family ask (Check 2 document)
_FATHER_PROOF = _MEMBER_PROOF_CODE['father']          # not a family ask since review round 2
_EARNER_IC = 'earner_ic_missing'                      # not a family ask since review round 2 (ticket)
_OFFER_LETTER = 'offer_letter_missing'                # not a family ask (verdict ticket)

#: Not family asks, each with its reason. None may ever join FAMILY_ASK_CODES.
NOT_FAMILY = {
    **{code: 'pathway confirm / explanation: the offer against the course' for code in _PATHWAY_QUERY_KINDS},
    **{code: 'STPM results ask: academic' for code in stpm_asks.CODES},
    'household_size_confirm': 'the household size confirm: the stated size, not who earns',
    'device_status_unknown': 'funding need: a device', 'transport_cost_unknown': 'funding need: transport',
    'other_scholarships_followup': 'the apply-form scholarships question',
    'course_unspecified': 'pathway', 'spm_year_unknown': 'academic', 'reporting_date_unknown': 'pathway',
    'school_leaving_cert_missing': 'academic document', 'semester_result_missing': 'academic document',
    'income_doc_stale': 'any old payslip, whoever it belongs to',
    'water_bill_recheck': 'a bill', 'electricity_bill_recheck': 'a bill', 'utility_bill_missing': 'a bill',
    'utility_holder_unknown': 'a bill', 'utility_address_mismatch': 'a bill',
    'high_utility_expense': 'bills against the declared income', 'high_utility_expense_str': 'bills',
    'high_utility_expense_noincome': 'bills',
    'income_proof_missing': 'the STR document itself', 'str_not_current': 'the STR year',
    'str_recipient_mismatch': 'the STR holder against the student, not the earner list',
    'ic_missing': "the student's own IC", 'offer_letter_missing': 'pathway document',
    'results_slip_missing': 'academic document',
}

#: Review round 2: the round-1 codes taken OUT, each with its reason (the report sends one line each).
ROUND_1_OUT = {
    **{code: 'roster occupation and papers (gaps.household_status_gaps), or the STR earner '
             '(pension.str_earner_income_document_gap): not the earner list'
       for code in _MEMBER_PROOF_CODE.values()},
    **{code: 'a pension the student confirmed (pension_claimed): not the earner list'
       for code in _MEMBER_PENSION_CODE.values()},
    **{code: 'a payslip on file (epf_evidence.employed_epf_members): not the earner list'
       for code in _MEMBER_EPF_CODE.values()},
    'unemployment_epf_missing': 'deprecated: never raised', 'epf_statement_missing': 'deprecated: never raised',
    **{code: 'the STR reading (str_check2_ic_asks): raised for an STR of its own; unclear'
       for code in _STR_IC_CODE.values()},
    'str_needs_recipient_ic': 'a near-miss STR name: the STR reading',
    **{code: 'roster occupation (gaps.household_status_gaps): not the earner list'
       for code in _PARENT_STATUS_CODE.values()},
    'informal_income_detail': 'roster occupation', 'pension_amount_unknown': 'roster occupation',
    'unemployment_detail_unknown': 'roster occupation', 'deceased_parent_detail': 'roster occupation',
    'informal_work_detail': 'roster occupation',
    'household_roster_undercount': 'the described household: unchanged on an old (version 1) roster',
    'sibling_level_unknown': 'sibling counts: unchanged on an old (version 1) roster',
    'sibling_tertiary_funding': 'sibling counts: unchanged on an old (version 1) roster',
    'sibling_school_detail': 'sibling counts: unchanged on an old (version 1) roster',
    'income_earner_undeclared': 'a confirm ticket: never student-visible',
    'father_patronymic_mismatch': 'a confirm ticket: never student-visible',
    **{code: 'a verdict ticket also raised on the STR route and by a document read: a non-family reason'
       for code in ('earner_ic_missing', 'earner_ic_unreadable', 'birth_cert_missing',
                    'birth_cert_unreadable', 'birth_cert_not_genuine', 'birth_cert_mismatch',
                    'guardianship_letter_missing', 'guardianship_letter_unreadable',
                    'guardianship_letter_not_genuine')},
}


@contextmanager
def only_these_asks(family=(), clarify=(), pathway=False, size=False, stpm=False):
    """Drive ``sync_check2_queries`` with exactly these new asks: ``family`` document codes wanted,
    ``clarify`` gaps open, and each confirm (pathway, household size, STPM) raised or not."""
    with ExitStack() as stack:
        for target, value in (
                ('apps.scholarship.check2_queries._gap_sets', (set(clarify), set(family))),
                ('apps.scholarship.check2_deferred.held_doc_requests', set()),
                ('apps.scholarship.check2_queries._sync_pathway_confirm', pathway),
                ('apps.scholarship.check2_queries._sync_household_size_confirm', size),
                ('apps.scholarship.stpm_asks.sync', stpm)):
            stack.enter_context(mock.patch(target, return_value=value))
        yield


def _tickets(codes):
    """What ``resolution._ticketable_unresolved`` returns when exactly ``codes`` are owed."""
    return mock.patch('apps.scholarship.resolution._ticketable_unresolved',
                      return_value={c: {'fact': 'income', 'params': {}} for c in codes})


def _ticket_as_family(code):
    """For the verdict door's silent branch only: no ticket is a family ask since review round 2,
    so the test adds one to the set."""
    return mock.patch.object(family_asks, 'FAMILY_ASK_CODES', FAMILY_ASK_CODES | {code})


class TestTheCodeSet(SimpleTestCase):
    def test_every_family_code_is_a_real_ask(self):
        known = set(DOC_SPECS) | set(CLARIFY_SPECS) | set(CODE_TO_TICKET)
        self.assertEqual(sorted(FAMILY_ASK_CODES - known), [])

    def test_no_listed_non_family_ask_is_in(self):
        for code in sorted(NOT_FAMILY):
            with self.subTest(code=code):
                self.assertNotIn(code, FAMILY_ASK_CODES)

    def test_the_final_set_is_pinned_exactly(self):
        """Was: test_the_asks_that_follow_the_family_are_in (round 1's wide set). Review round 2,
        ruling Q2=A: only the ask that reads the worked-out earner list itself stays in."""
        self.assertEqual(FAMILY_ASK_CODES, frozenset({'declared_income_evidence_missing'}))

    def test_every_round_1_code_taken_out_is_out(self):
        for code in sorted(ROUND_1_OUT):
            with self.subTest(code=code):
                self.assertNotIn(code, FAMILY_ASK_CODES)
        self.assertEqual(len(ROUND_1_OUT), 47)          # round 1 had 48 codes; one stays in


class TestTheRule(SimpleTestCase):
    """The one helper, on stand-ins (no database)."""
    LIVE = timezone.now()

    def _case(self, days_before_live):
        done = None if days_before_live is None else self.LIVE - timedelta(days=days_before_live)
        return SimpleNamespace(profile_completed_at=done)

    def test_the_rule(self):
        """Round 2: the family code is now ``declared_income_evidence_missing``; a member's income
        proof, once a family ask, is now an ordinary ask (the last row)."""
        rows = (   # (days before go-live or None, codes, quiet pass, silent?)
            (3, {_FAMILY}, False, True),                            # old case, family only
            (3, {_FAMILY, 'device_status_unknown'}, False, False),
            (3, {'pathway_confirm'}, False, False),
            (0, {_FAMILY}, False, False),                           # submitted AT go-live: new
            (-2, {_FAMILY}, False, False),                          # new case
            (None, {_FAMILY}, False, False),                        # not submitted: as before
            (-2, {_FAMILY}, True, True),                            # quiet pass, family only
            (-2, {'household_size_confirm'}, True, False),
            (3, set(), False, False),                               # nothing raised
            (3, {_FATHER_PROOF}, False, False),                     # round 2: out of the set
        )
        with mock.patch(_LIVE_AT, self.LIVE):
            for days, codes, quiet, silent in rows:
                with self.subTest(days=days, codes=','.join(sorted(codes)), quiet=quiet):
                    with ExitStack() as stack:
                        if quiet:
                            stack.enter_context(quiet_sync())
                        self.assertIs(family_raise_is_silent(self._case(days), codes), silent)
        self.assertFalse(family_asks._QUIET.get())

    def test_the_seven_day_edge(self):
        """Review round 2: an old case is silent until go-live + 7 days, never at or after it. The
        quiet pass is not limited by the clock."""
        edge = self.LIVE + FAMILY_QUIET_DAYS
        self.assertEqual(FAMILY_QUIET_DAYS, timedelta(days=7))
        rows = (   # (the clock, quiet pass, silent?)
            (('just before', edge - timedelta(microseconds=1)), False, True),
            (('at', edge), False, False),
            (('after', edge + timedelta(days=1)), False, False),
            (('long after, quiet pass', edge + timedelta(days=30)), True, True),
        )
        with mock.patch(_LIVE_AT, self.LIVE):
            for (label, clock), quiet, silent in rows:
                with self.subTest(clock=label):
                    with ExitStack() as stack:
                        stack.enter_context(mock.patch.object(family_asks.timezone, 'now', return_value=clock))
                        if quiet:
                            stack.enter_context(quiet_sync())
                        self.assertIs(family_raise_is_silent(self._case(3), {_FAMILY}), silent)

    def test_the_first_submit_date_decides_old_or_new(self):
        """Post-review check (lead ruling A, 9 Dec 2026): the rule reads ``first_submitted_at``, else
        ``profile_completed_at``, as ``family_earners.submitted_before_cut_off`` does. An old case
        sent back by the student's own edit and re-submitted after go-live stays old: silent until
        go-live + 7 days, never at or after it. A case first sent at or after go-live stays new."""
        edge = self.LIVE + FAMILY_QUIET_DAYS
        old, late = self.LIVE - timedelta(days=3), self.LIVE + timedelta(days=2)
        inside = edge - timedelta(microseconds=1)
        rows = (   # (label, first submit date, submit stamp, the clock, silent?)
            ('old, re-submitted, inside the 7 days', old, late, inside, True),
            ('old, re-submitted, at day 7', old, late, edge, False),
            ('old, re-submitted, after day 7', old, late, edge + timedelta(days=1), False),
            ('old, sent back, not sent again yet', old, None, inside, True),
            ('new, sent back and re-submitted', late, late + timedelta(days=1), inside, False),
            ('first sent AT go-live, re-submitted', self.LIVE, late, inside, False),
            ('no first date, old stamp (a row from before the field)', None, old, inside, True),
            ('no first date, new stamp', None, late, inside, False),
        )
        with mock.patch(_LIVE_AT, self.LIVE):
            for label, first, stamp, clock, silent in rows:
                with self.subTest(case=label):
                    case = SimpleNamespace(first_submitted_at=first, profile_completed_at=stamp)
                    with mock.patch.object(family_asks.timezone, 'now', return_value=clock):
                        self.assertIs(family_raise_is_silent(case, {_FAMILY}), silent)


@override_settings(CHECK2_STUDENT_QUERIES_ENABLED=True)
class _Stamped(c2._Base):
    def setUp(self):
        super().setUp()
        self.app.query_raised_notified_at = timezone.now()
        self.app.save(update_fields=['query_raised_notified_at'])

    def _cleared(self):
        self.app.refresh_from_db()
        return self.app.query_raised_notified_at is None

    def _set_age(self, old):
        """Submitted three days ago; go-live a day ago (old case) or five days ago (new case)."""
        now = timezone.now()
        self.app.profile_completed_at = now - timedelta(days=3)
        self.app.save(update_fields=['profile_completed_at'])
        return mock.patch(_LIVE_AT, now - timedelta(days=1 if old else 5))

    def _near_the_edge(self, before):
        """An old case (submitted ten days ago). Go-live was 7 days less a minute ago (just before
        the edge) or exactly 7 days ago (the edge has come by the time the sync reads the clock)."""
        now = timezone.now()
        self.app.profile_completed_at = now - timedelta(days=10)
        self.app.save(update_fields=['profile_completed_at'])
        live = now - FAMILY_QUIET_DAYS + (timedelta(minutes=1) if before else timedelta(0))
        return mock.patch(_LIVE_AT, live)

    def _assert_no_sweep_email(self):
        with mock.patch('apps.scholarship.emails.send_query_raised_email') as send:
            self.assertEqual(send_due_query_emails(now=timezone.now())['sent'], 0)
        send.assert_not_called()


class TestTheQuietPassQuietsFamilyAsksOnly(_Stamped):
    """Fix 2: inside ``quiet_sync`` (on a NEW case, so only the quiet pass can make it silent)."""

    def _quiet(self, **asks):
        with self._set_age(old=False), only_these_asks(**asks), quiet_sync():
            sync_check2_queries(self.app)
        self.assertTrue(self.app.resolution_items.filter(source='check2', status='open').exists()
                        or any(asks.get(k) for k in ('pathway', 'size', 'stpm')))
        return self._cleared()

    def test_a_new_family_ask_alone_keeps_the_stamp(self):
        self.assertFalse(self._quiet(family=[_FAMILY]))
        self.assertTrue(self.app.resolution_items.filter(code=_FAMILY, status='open').exists())

    def test_a_new_pathway_confirm_clears_it(self):
        self.assertTrue(self._quiet(pathway=True))

    def test_a_new_stpm_ask_clears_it(self):
        self.assertTrue(self._quiet(stpm=True))

    def test_a_new_household_size_ask_clears_it(self):
        self.assertTrue(self._quiet(size=True))

    def test_a_family_ask_with_a_non_family_ask_clears_it(self):
        self.assertTrue(self._quiet(family=[_FAMILY], clarify=['device_status_unknown']))

    def test_a_member_income_proof_clears_it_now(self):
        """New in review round 2: a member's income proof is out of the set."""
        self.assertTrue(self._quiet(family=[_FATHER_PROOF]))


class TestAnOldCaseInTheCheck2Sync(_Stamped):
    """Fix 3, ``sync_check2_queries`` (no quiet pass)."""

    def _sync(self, old, **asks):
        with self._set_age(old), only_these_asks(**asks):
            sync_check2_queries(self.app)
        return self._cleared()

    def test_old_case_new_family_ask_keeps_the_stamp_and_the_sweep_sends_nothing(self):
        self.assertFalse(self._sync(old=True, family=[_FAMILY]))
        self.assertTrue(self.app.resolution_items.filter(code=_FAMILY, status='open').exists())
        self._assert_no_sweep_email()

    def test_new_case_new_family_ask_clears_it(self):
        self.assertTrue(self._sync(old=False, family=[_FAMILY]))

    def test_old_case_new_non_family_ask_clears_it(self):
        for asks in ({'clarify': ['device_status_unknown']}, {'pathway': True}, {'family': [_FATHER_PROOF]}):
            with self.subTest(asks=','.join(asks)):
                self.app.resolution_items.all().delete()
                self.app.query_raised_notified_at = timezone.now()
                self.app.save(update_fields=['query_raised_notified_at'])
                self.assertTrue(self._sync(old=True, **asks))

    def test_old_case_family_and_non_family_together_clear_it(self):
        self.assertTrue(self._sync(old=True, family=[_FAMILY], clarify=['device_status_unknown']))

    def test_no_profile_completed_at_behaves_as_today(self):
        self.app.profile_completed_at = None
        self.app.save(update_fields=['profile_completed_at'])
        with mock.patch(_LIVE_AT, timezone.now() + timedelta(days=1)), only_these_asks(family=[_FAMILY]):
            self.assertEqual(sync_check2_queries(self.app).count(), 0)   # not submitted: no asks
        self.assertFalse(self._cleared())
        self.assertFalse(self.app.resolution_items.exists())

    def test_just_before_the_seven_day_edge_it_is_silent(self):
        with self._near_the_edge(before=True), only_these_asks(family=[_FAMILY]):
            sync_check2_queries(self.app)
        self.assertFalse(self._cleared())

    def test_at_the_seven_day_edge_the_stamp_is_cleared(self):
        with self._near_the_edge(before=False), only_these_asks(family=[_FAMILY]):
            sync_check2_queries(self.app)
        self.assertTrue(self.app.resolution_items.filter(code=_FAMILY, status='open').exists())
        self.assertTrue(self._cleared())


class TestAnOldCaseInTheVerdictSync(_Stamped):
    """Fix 3, ``sync_resolution_items``. Review round 2: no ticket is a family ask, so the silent
    branch is driven by ``_ticket_as_family`` (the door itself is unchanged)."""

    def _sync(self, old, codes):
        with self._set_age(old), _tickets(codes):
            sync_resolution_items(self.app)
        self.assertEqual(set(self.app.resolution_items.filter(source='system').values_list('code', flat=True)),
                         set(codes))
        return self._cleared()

    def test_old_case_new_family_ask_keeps_the_stamp_and_the_sweep_sends_nothing(self):
        with _ticket_as_family(_EARNER_IC):
            self.assertFalse(self._sync(True, [_EARNER_IC]))
            self._assert_no_sweep_email()

    def test_new_case_new_family_ask_clears_it(self):
        with _ticket_as_family(_EARNER_IC):
            self.assertTrue(self._sync(False, [_EARNER_IC]))

    def test_old_case_new_non_family_ask_clears_it(self):
        self.assertTrue(self._sync(True, [_OFFER_LETTER]))

    def test_old_case_family_and_non_family_together_clear_it(self):
        with _ticket_as_family(_EARNER_IC):
            self.assertTrue(self._sync(True, [_EARNER_IC, _OFFER_LETTER]))

    def test_no_profile_completed_at_behaves_as_today(self):
        self.app.profile_completed_at = None
        self.app.save(update_fields=['profile_completed_at'])
        with mock.patch(_LIVE_AT, timezone.now() + timedelta(days=1)), _tickets([_EARNER_IC]):
            self.assertEqual(list(sync_resolution_items(self.app)), [])   # not submitted: no asks
        self.assertFalse(self._cleared())
        self.assertFalse(self.app.resolution_items.exists())

    def test_old_case_earner_ic_emails_with_the_real_set(self):
        """New in review round 2: with the real (narrowed) set the earner IC ticket emails."""
        self.assertTrue(self._sync(True, [_EARNER_IC]))

    def test_just_before_the_seven_day_edge_it_is_silent(self):
        with _ticket_as_family(_EARNER_IC), self._near_the_edge(before=True), _tickets([_EARNER_IC]):
            sync_resolution_items(self.app)
        self.assertFalse(self._cleared())

    def test_at_the_seven_day_edge_the_stamp_is_cleared(self):
        with _ticket_as_family(_EARNER_IC), self._near_the_edge(before=False), _tickets([_EARNER_IC]):
            sync_resolution_items(self.app)
        self.assertTrue(self.app.resolution_items.filter(code=_EARNER_IC).exists())
        self.assertTrue(self._cleared())
