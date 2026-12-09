"""Job-list split, review round 1 (P6): the five fixes, pinned.

* F1: the 12-month payslip rule for a recently unemployed member (``unemployed_recent``) now holds
  for the MONEY too: a slip too old to count (``freshness.slip_too_old_for_member``) gives no
  'salary' figure (``amounts.earner_monthly_income``), is left out of the slip-EPF cross-check
  (``amounts.slip_epf_divergence``), does not stop the "send a payslip" nudge
  (``advice.income_cluster_advice``) and does not mark the earner unverified
  (``household._member_income_genuine``). A slip exactly 12 months old, or with a date we cannot
  read, still counts. A working member's old slip is unchanged.
* F2: ``household_earners`` marks a plain retired / unable member kept by owner ruling "old b"
  with ``kept_label: True``; nobody else carries the key.
* F3: a too-old slip is listed as unusable with ``too_old``, one reason per slip.
* F4: the rule reads the EARNER, not only the slip's tag, so a blank-tagged slip on the STR route
  is judged for the earner it is read for.
* F5: the accepted limit: two brothers, one recently unemployed and one at work, share the role
  'brother'; slips are tagged by role, not by person, so the 12-month rule does not apply to them.

Invented names and numbers only. "Today" is fixed; the real clock is never read.
"""
import datetime
from datetime import timedelta, timezone as _tz
from unittest import mock

from django.test import TestCase

from apps.scholarship import family_asks
from apps.scholarship.family_earners import household_earners
from apps.scholarship.income_engine import advice, freshness
from apps.scholarship.income_engine.amounts import (
    earner_monthly_income, income_per_capita, slip_epf_divergence)
from apps.scholarship.income_engine.evidence import usable_salary_slip
from apps.scholarship.income_engine.freshness import (
    recent_slip_age, slip_too_old_for_member, stale_income_proof)
from apps.scholarship.income_engine.household import _member_income_genuine
from apps.scholarship.income_shown import REASON_TOO_OLD, REASONS, income_shown
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import create_document, make_application, make_student

TODAY = datetime.date(2026, 12, 15)
SIZE = 4
TWELVE = '12/2025'          # exactly 12 months before TODAY: still counts
THIRTEEN = '11/2025'        # 13 months: missing
TWENTY = '04/2025'          # 20 months
SIX = '06/2026'             # 6 months

_EPF = {'employee_contribution_total': 'RM 1,188.00', 'months_counted': '6',
        'statement_date': '07/2026'}          # 1,188 / (6 x 0.11) = RM 1,800 a month


def _case(father='unemployed_recent', mother='homemaker', route='salary', **kw):
    fields = dict(income_route=route, income_working_members=[], income_declared={},
                  father_name='Sample Name A', father_occupation=father,
                  mother_name='Sample Name B', mother_occupation=mother,
                  other_family_members=[], siblings_in_school=0, siblings_in_tertiary=0)
    fields.update(kw)
    return make_application('interviewing',
                            student=make_student(name='Sample Name S', household_size=SIZE), **fields)


def _slip(app, member, period, gross='RM 1,500.00', authenticity=None):
    vf = {'fields': {'gross_income': gross, 'net_income': gross, 'period': period}}
    if authenticity:
        vf['authenticity'] = dict(authenticity)
    return create_document(
        application=app, doc_type='salary_slip', household_member=member,
        storage_path=f'fake/salary_slip/{member or "blank"}/{period}/{gross}/{app.id}', vision_fields=vf)


def _epf(app, member):
    return create_document(application=app, doc_type='epf', household_member=member,
                           storage_path=f'fake/epf/{member}/{app.id}', vision_fields={'fields': dict(_EPF)})


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestF1TheMoney(TestCase):
    def test_a_a_slip_exactly_12_months_old_is_his_salary_figure_and_enters_per_capita(self, _today):
        app = _case()
        _slip(app, 'father', TWELVE)
        self.assertEqual(earner_monthly_income(app, 'father'), (1500.0, 'salary'))
        self.assertEqual(income_per_capita(app, ['father']), (1500.0 / SIZE, True))

    def test_b_a_13_month_slip_with_a_readable_epf_gives_the_epf_figure(self, _today):
        app = _case()
        _slip(app, 'father', THIRTEEN)
        _epf(app, 'father')
        amount, source = earner_monthly_income(app, 'father')
        self.assertEqual(source, 'epf_estimate')
        self.assertAlmostEqual(amount, 1800.0, places=2)

    def test_b_a_13_month_slip_alone_is_unknown_and_per_capita_is_not_all_known(self, _today):
        app = _case()
        _slip(app, 'father', THIRTEEN)
        self.assertEqual(earner_monthly_income(app, 'father'), (None, 'unknown'))
        self.assertEqual(income_per_capita(app, ['father']), (None, False))

    def test_c_a_slip_whose_date_cannot_be_read_still_gives_its_pay(self, _today):
        app = _case()
        _slip(app, 'father', 'not a date')
        self.assertEqual(earner_monthly_income(app, 'father'), (1500.0, 'salary'))
        self.assertEqual(income_per_capita(app, ['father']), (1500.0 / SIZE, True))

    def test_d_a_working_members_13_month_slip_is_unchanged(self, _today):
        app = _case(father='factory')
        _slip(app, 'father', THIRTEEN)
        self.assertEqual(earner_monthly_income(app, 'father'), (1500.0, 'salary'))

    def test_e_the_slip_epf_cross_check_ignores_the_too_old_slip(self, _today):
        app = _case()
        _slip(app, 'father', THIRTEEN, gross='RM 5,000.00')       # far above the EPF's RM 1,800
        _epf(app, 'father')
        self.assertIsNone(slip_epf_divergence(app, 'father'))
        # Teeth: the same pair for a working member does diverge.
        worker = _case(father='factory')
        _slip(worker, 'father', THIRTEEN, gross='RM 5,000.00')
        _epf(worker, 'father')
        got = slip_epf_divergence(worker, 'father')
        self.assertEqual(got['slip'], 5000.0)

    def test_e_a_fresh_slip_beside_a_too_old_one_is_the_one_compared(self, _today):
        app = _case()
        _slip(app, 'father', THIRTEEN, gross='RM 5,000.00')
        _slip(app, 'father', SIX, gross='RM 1,700.00')            # in the band with RM 1,800
        _epf(app, 'father')
        self.assertIsNone(slip_epf_divergence(app, 'father'))
        self.assertEqual(earner_monthly_income(app, 'father'), (1700.0, 'salary'))

    def test_a_too_old_wrong_type_slip_does_not_mark_him_unverified(self, _today):
        app = _case()
        _slip(app, 'father', THIRTEEN, authenticity={'status': 'not_salary'})
        self.assertTrue(_member_income_genuine(app, 'father'))
        worker = _case(father='factory')
        _slip(worker, 'father', THIRTEEN, authenticity={'status': 'not_salary'})
        self.assertFalse(_member_income_genuine(worker, 'father'))


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestF1TheNudge(TestCase):
    """The "send a payslip" nudge on the salary route: a too-old slip reads as missing. The IC
    checks are stood in for (an IC on file, read, the same person), so only the slip decides."""

    def _advice(self, app):
        with mock.patch.object(advice, '_member_ic_doc', return_value=object()), \
                mock.patch.object(advice, 'student_income_ic_check',
                                  return_value={'name_status': 'match', 'readable': True}), \
                mock.patch.object(advice, 'student_income_proof_check', return_value=None):
            return advice.income_cluster_advice(app, 'father')

    def test_a_too_old_slip_still_gets_the_nudge(self, _today):
        app = _case()
        _slip(app, 'father', THIRTEEN)
        self.assertEqual(self._advice(app), 'income_proof_needed')

    def test_a_12_month_slip_clears_it(self, _today):
        app = _case()
        _slip(app, 'father', TWELVE)
        self.assertEqual(self._advice(app), '')

    def test_a_working_members_old_slip_clears_it_as_before(self, _today):
        app = _case(father='factory')
        _slip(app, 'father', THIRTEEN)
        self.assertEqual(self._advice(app), '')

    def test_no_slip_at_all_gets_the_nudge_as_before(self, _today):
        self.assertEqual(self._advice(_case()), 'income_proof_needed')


CUT = datetime.datetime(2026, 12, 8, 4, 0, 0, tzinfo=_tz.utc)
OLD = CUT - timedelta(days=3)
NEW = CUT + timedelta(hours=2)


class TestF2KeptLabel(TestCase):
    def setUp(self):
        patcher = mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', CUT)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _case(self, when, father, ticks=('father',), stage='profile_complete'):
        app = make_application(
            stage, student=make_student(name='Sample Name S'), income_route='salary',
            income_working_members=list(ticks), income_declared={},
            father_name='Sample Name A', father_occupation=father,
            mother_name='Sample Name B', mother_occupation='homemaker',
            other_family_members=[], siblings_in_school=0, siblings_in_tertiary=0)
        ScholarshipApplication.objects.filter(pk=app.pk).update(profile_completed_at=when)
        return ScholarshipApplication.objects.get(pk=app.pk)

    def test_an_old_ticked_plain_retired_father_carries_the_flag_and_keeps_his_kind(self):
        got = household_earners(self._case(OLD, 'retired'))
        self.assertEqual(got, [{'role': 'father', 'name': 'Sample Name A', 'kind': 'pension',
                                'kept_label': True}])

    def test_an_old_ticked_plain_unable_father_carries_it_too(self):
        got = household_earners(self._case(OLD, 'unable'))
        self.assertEqual(got, [{'role': 'father', 'name': 'Sample Name A', 'kind': 'work',
                                'kept_label': True}])

    def test_a_father_on_retired_pension_does_not_old_or_new(self):
        for label, when in (('old', OLD), ('new', NEW)):
            with self.subTest(case=label):
                got = household_earners(self._case(when, 'retired_pension'))
                self.assertEqual(got, [{'role': 'father', 'name': 'Sample Name A', 'kind': 'pension'}])

    def test_a_new_case_and_a_draft_never_carry_it(self):
        new = self._case(NEW, 'retired')
        draft = self._case(None, 'retired', stage='submitted')
        for app in (new, draft):
            with self.subTest(status=app.status):
                got = household_earners(app) or []
                self.assertFalse(any('kept_label' in person for person in got), got)
                self.assertNotIn('father', [person['role'] for person in got])

    def test_a_worker_on_an_old_case_never_carries_it(self):
        got = household_earners(self._case(OLD, 'factory'))
        self.assertEqual(got, [{'role': 'father', 'name': 'Sample Name A', 'kind': 'work'}])


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestF3TooOldReason(TestCase):
    def test_the_code_is_a_known_reason(self, _today):
        self.assertEqual(REASON_TOO_OLD, 'too_old')
        self.assertIn(REASON_TOO_OLD, REASONS)

    def test_a_too_old_slip_is_listed_unusable_with_its_reason(self, _today):
        app = _case()
        slip = _slip(app, 'father', THIRTEEN)
        got = income_shown(app, 'father').as_dict()
        self.assertEqual(got, {'shown': False, 'way': None, 'documents': [],
                               'unusable': [{'doc_id': slip.id, 'doc_type': 'salary_slip',
                                             'reason': 'too_old'}]})

    def test_a_12_month_slip_is_not_listed(self, _today):
        app = _case()
        slip = _slip(app, 'father', TWELVE)
        got = income_shown(app, 'father').as_dict()
        self.assertEqual((got['shown'], got['documents'], got['unusable']), (True, [slip.id], []))

    def test_a_too_old_wrong_type_slip_carries_not_salary_only(self, _today):
        app = _case()
        slip = _slip(app, 'father', THIRTEEN, authenticity={'status': 'not_salary'})
        self.assertEqual(income_shown(app, 'father').as_dict()['unusable'],
                         [{'doc_id': slip.id, 'doc_type': 'salary_slip', 'reason': 'not_salary'}])

    def test_a_too_old_flagged_slip_carries_too_old_only(self, _today):
        app = _case()
        slip = _slip(app, 'father', THIRTEEN, authenticity={'status': 'suspect', 'doc_seen': 'private'})
        self.assertEqual(income_shown(app, 'father').as_dict()['unusable'],
                         [{'doc_id': slip.id, 'doc_type': 'salary_slip', 'reason': 'too_old'}])
        # Teeth: the same flagged slip when fresh still reads 'suspect'.
        fresh = _case()
        slip = _slip(fresh, 'father', SIX, authenticity={'status': 'suspect', 'doc_seen': 'private'})
        self.assertEqual(income_shown(fresh, 'father').as_dict()['unusable'],
                         [{'doc_id': slip.id, 'doc_type': 'salary_slip', 'reason': 'suspect'}])

    def test_a_working_members_old_slip_is_not_listed(self, _today):
        app = _case(father='factory')
        _slip(app, 'father', THIRTEEN)
        self.assertEqual(income_shown(app, 'father').as_dict()['unusable'], [])


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestF4ReadForTheEarner(TestCase):
    """STR route, whose earner is the father: an untagged slip is read for him."""

    def _str_case(self, father):
        return _case(father=father, route='str', income_earner='father')

    def test_a_blank_tagged_20_month_slip_is_not_usable_for_a_recently_unemployed_earner(self, _today):
        app = self._str_case('unemployed_recent')
        slip = _slip(app, '', TWENTY)
        self.assertEqual(recent_slip_age(app, slip, member='father'), 20)
        self.assertTrue(slip_too_old_for_member(app, slip, member='father'))
        self.assertFalse(usable_salary_slip(app, 'father'))
        self.assertEqual(earner_monthly_income(app, 'father'), (None, 'unknown'))
        self.assertEqual(income_shown(app, 'father').as_dict()['unusable'],
                         [{'doc_id': slip.id, 'doc_type': 'salary_slip', 'reason': 'too_old'}])

    def test_with_no_member_given_the_tag_is_read_as_before(self, _today):
        app = self._str_case('unemployed_recent')
        slip = _slip(app, '', TWENTY)
        self.assertIsNone(recent_slip_age(app, slip))
        self.assertFalse(slip_too_old_for_member(app, slip))

    def test_the_same_slip_is_still_usable_for_a_working_earner(self, _today):
        app = self._str_case('factory')
        slip = _slip(app, '', TWENTY)
        self.assertFalse(slip_too_old_for_member(app, slip, member='father'))
        self.assertTrue(usable_salary_slip(app, 'father'))
        self.assertEqual(earner_monthly_income(app, 'father'), (1500.0, 'salary'))

    def test_a_blank_tagged_6_month_slip_is_usable_for_him_and_its_pay_counts(self, _today):
        app = self._str_case('unemployed_recent')
        slip = _slip(app, '', SIX)
        self.assertFalse(slip_too_old_for_member(app, slip, member='father'))
        self.assertTrue(usable_salary_slip(app, 'father'))
        self.assertEqual(earner_monthly_income(app, 'father'), (1500.0, 'salary'))
        self.assertEqual(income_shown(app, 'father').as_dict()['documents'], [slip.id])


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestF5TwoBrothersAcceptedLimit(TestCase):
    """ACCEPTED LIMIT (review round 1, F5): slips are tagged by ROLE, not by person. With two
    brothers on the role 'brother', one recently unemployed and one at work, the role is not
    "recently unemployed" (``freshness.recently_unemployed`` needs EVERY entry of the role on
    ``unemployed_recent``), so the 12-month rule does not apply to either: an old slip counts, its
    pay counts, and the ordinary 3-month stale ask is raised. This pins today's behaviour; it is
    not a target."""

    def _brothers(self):
        return _case(father='factory', other_family_members=[
            {'role': 'brother', 'name': 'Sample Name C', 'occupation': 'unemployed_recent'},
            {'role': 'brother', 'name': 'Sample Name D', 'occupation': 'factory'}])

    def test_a_13_month_brother_slip(self, _today):
        app = self._brothers()
        slip = _slip(app, 'brother', THIRTEEN)
        self.assertFalse(slip_too_old_for_member(app, slip, member='brother'))
        self.assertTrue(usable_salary_slip(app, 'brother'))
        self.assertTrue(stale_income_proof(app))
        self.assertEqual(earner_monthly_income(app, 'brother'), (1500.0, 'salary'))

    def test_a_6_month_brother_slip_still_raises_the_stale_ask(self, _today):
        app = self._brothers()
        _slip(app, 'brother', SIX)
        self.assertTrue(usable_salary_slip(app, 'brother'))
        self.assertTrue(stale_income_proof(app))          # one 6-month slip, no current one
        self.assertEqual(earner_monthly_income(app, 'brother'), (1500.0, 'salary'))
        # Teeth: were the role only the recently unemployed brother, the same slip raises no ask.
        alone = _case(father='factory', other_family_members=[
            {'role': 'brother', 'name': 'Sample Name C', 'occupation': 'unemployed_recent'}])
        _slip(alone, 'brother', SIX)
        self.assertFalse(stale_income_proof(alone))
