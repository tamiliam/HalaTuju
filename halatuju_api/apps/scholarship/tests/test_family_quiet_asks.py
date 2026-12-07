"""Family list P2, review round 1 (quiet): which asks are family asks, and when raising one is
silent (``family_asks.family_raise_is_silent``).

Silent means only this: the raise does not clear ``query_raised_notified_at``, so the hourly sweep
does not send the student an email of its own about it. The ask itself is still raised.

* Inside the quiet pass (``quiet_sync``), only a newly raised FAMILY ask is silent. A newly raised
  non-family ask (the pathway confirm, an STPM ask, the household size confirm, device, transport)
  clears the stamp as an ordinary sync does, and so does a family ask raised together with one.
* On an OLD case (``profile_completed_at`` before ``FAMILY_EARNERS_LIVE_AT``), a newly raised family
  ask is silent in BOTH sync doors (``sync_check2_queries`` and ``sync_resolution_items``). A new
  case, or a case with no ``profile_completed_at``, behaves as before.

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
from apps.scholarship.check2_specs import CLARIFY_SPECS, DOC_SPECS, _MEMBER_PROOF_CODE
from apps.scholarship.family_asks import FAMILY_ASK_CODES, family_raise_is_silent, quiet_sync
from apps.scholarship.resolution import CODE_TO_TICKET, sync_resolution_items
from apps.scholarship.services import send_due_query_emails
from apps.scholarship.tests import test_check2_queries as c2

_LIVE_AT = 'apps.scholarship.family_asks.FAMILY_EARNERS_LIVE_AT'
_FATHER_PROOF = _MEMBER_PROOF_CODE['father']          # a family ask (Check 2 document)
_EARNER_IC = 'earner_ic_missing'                      # a family ask (verdict ticket)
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


class TestTheCodeSet(SimpleTestCase):
    def test_every_family_code_is_a_real_ask(self):
        known = set(DOC_SPECS) | set(CLARIFY_SPECS) | set(CODE_TO_TICKET)
        self.assertEqual(sorted(FAMILY_ASK_CODES - known), [])

    def test_no_listed_non_family_ask_is_in(self):
        for code in sorted(NOT_FAMILY):
            with self.subTest(code=code):
                self.assertNotIn(code, FAMILY_ASK_CODES)

    def test_the_asks_that_follow_the_family_are_in(self):
        for code in ('father_income_proof_missing', 'brother_income_proof_missing',
                     'mother_pension_proof_missing', 'sister_epf_missing', 'mother_ic_for_str_missing',
                     'father_status_unknown', 'sibling_level_unknown', 'household_roster_undercount',
                     'earner_ic_missing', 'earner_ic_unreadable', 'income_earner_undeclared',
                     'birth_cert_missing', 'guardianship_letter_missing', 'father_patronymic_mismatch'):
            with self.subTest(code=code):
                self.assertIn(code, FAMILY_ASK_CODES)


class TestTheRule(SimpleTestCase):
    """The one helper, on stand-ins (no database)."""
    LIVE = timezone.now()

    def _case(self, days_before_live):
        done = None if days_before_live is None else self.LIVE - timedelta(days=days_before_live)
        return SimpleNamespace(profile_completed_at=done)

    def test_the_rule(self):
        rows = (   # (days before go-live or None, codes, quiet pass, silent?)
            (3, {_FATHER_PROOF}, False, True),                      # old case, family only
            (3, {_FATHER_PROOF, 'device_status_unknown'}, False, False),
            (3, {'pathway_confirm'}, False, False),
            (0, {_FATHER_PROOF}, False, False),                     # submitted AT go-live: new
            (-2, {_FATHER_PROOF}, False, False),                    # new case
            (None, {_FATHER_PROOF}, False, False),                  # not submitted: as before
            (-2, {_FATHER_PROOF}, True, True),                      # quiet pass, family only
            (-2, {'household_size_confirm'}, True, False),
            (3, set(), False, False),                               # nothing raised
        )
        with mock.patch(_LIVE_AT, self.LIVE):
            for days, codes, quiet, silent in rows:
                with self.subTest(days=days, codes=','.join(sorted(codes)), quiet=quiet):
                    with ExitStack() as stack:
                        if quiet:
                            stack.enter_context(quiet_sync())
                        self.assertIs(family_raise_is_silent(self._case(days), codes), silent)
        self.assertFalse(family_asks._QUIET.get())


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
        self.assertFalse(self._quiet(family=[_FATHER_PROOF]))
        self.assertTrue(self.app.resolution_items.filter(code=_FATHER_PROOF, status='open').exists())

    def test_a_new_pathway_confirm_clears_it(self):
        self.assertTrue(self._quiet(pathway=True))

    def test_a_new_stpm_ask_clears_it(self):
        self.assertTrue(self._quiet(stpm=True))

    def test_a_new_household_size_ask_clears_it(self):
        self.assertTrue(self._quiet(size=True))

    def test_a_family_ask_with_a_non_family_ask_clears_it(self):
        self.assertTrue(self._quiet(family=[_FATHER_PROOF], clarify=['device_status_unknown']))


class TestAnOldCaseInTheCheck2Sync(_Stamped):
    """Fix 3, ``sync_check2_queries`` (no quiet pass)."""

    def _sync(self, old, **asks):
        with self._set_age(old), only_these_asks(**asks):
            sync_check2_queries(self.app)
        return self._cleared()

    def test_old_case_new_family_ask_keeps_the_stamp_and_the_sweep_sends_nothing(self):
        self.assertFalse(self._sync(old=True, family=[_FATHER_PROOF]))
        self.assertTrue(self.app.resolution_items.filter(code=_FATHER_PROOF, status='open').exists())
        self._assert_no_sweep_email()

    def test_new_case_new_family_ask_clears_it(self):
        self.assertTrue(self._sync(old=False, family=[_FATHER_PROOF]))

    def test_old_case_new_non_family_ask_clears_it(self):
        for asks in ({'clarify': ['device_status_unknown']}, {'pathway': True}):
            with self.subTest(asks=','.join(asks)):
                self.app.resolution_items.all().delete()
                self.app.query_raised_notified_at = timezone.now()
                self.app.save(update_fields=['query_raised_notified_at'])
                self.assertTrue(self._sync(old=True, **asks))

    def test_old_case_family_and_non_family_together_clear_it(self):
        self.assertTrue(self._sync(old=True, family=[_FATHER_PROOF], clarify=['device_status_unknown']))

    def test_no_profile_completed_at_behaves_as_today(self):
        self.app.profile_completed_at = None
        self.app.save(update_fields=['profile_completed_at'])
        with mock.patch(_LIVE_AT, timezone.now() + timedelta(days=1)), only_these_asks(family=[_FATHER_PROOF]):
            self.assertEqual(sync_check2_queries(self.app).count(), 0)   # not submitted: no asks
        self.assertFalse(self._cleared())
        self.assertFalse(self.app.resolution_items.exists())


class TestAnOldCaseInTheVerdictSync(_Stamped):
    """Fix 3, ``sync_resolution_items``."""

    def _sync(self, old, codes):
        with self._set_age(old), _tickets(codes):
            sync_resolution_items(self.app)
        self.assertEqual(set(self.app.resolution_items.filter(source='system').values_list('code', flat=True)),
                         set(codes))
        return self._cleared()

    def test_old_case_new_family_ask_keeps_the_stamp_and_the_sweep_sends_nothing(self):
        self.assertFalse(self._sync(True, [_EARNER_IC]))
        self._assert_no_sweep_email()

    def test_new_case_new_family_ask_clears_it(self):
        self.assertTrue(self._sync(False, [_EARNER_IC]))

    def test_old_case_new_non_family_ask_clears_it(self):
        self.assertTrue(self._sync(True, [_OFFER_LETTER]))

    def test_old_case_family_and_non_family_together_clear_it(self):
        self.assertTrue(self._sync(True, [_EARNER_IC, _OFFER_LETTER]))

    def test_no_profile_completed_at_behaves_as_today(self):
        self.app.profile_completed_at = None
        self.app.save(update_fields=['profile_completed_at'])
        with mock.patch(_LIVE_AT, timezone.now() + timedelta(days=1)), _tickets([_EARNER_IC]):
            self.assertEqual(list(sync_resolution_items(self.app)), [])   # not submitted: no asks
        self.assertFalse(self._cleared())
        self.assertFalse(self.app.resolution_items.exists())
