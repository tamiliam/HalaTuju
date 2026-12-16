"""Family list P2, owner ruling "Family ruling A": the decision stamps the earner list.

When a worked-out case moves into a decided status, the freeze writes the earner list into
``income_working_members`` AND stamps ``earners_frozen_at``. A stamped row keeps the paper rule for
ever: only papers of people on the frozen list count, an archived paper never counts again, and an
empty frozen list never falls back to tagged papers. A decided row without the stamp (decided
before the stamp existed) reads exactly as before.

1. a case with an archived paper keeps the same household income and need band at the decision;
2. a stamped row with an empty frozen list does not fall back to tagged papers;
3. an old decided row (no stamp) does not move;
4. the freeze sets the stamp once; a later save moves neither the stamp nor the list.
Invented names only."""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship.family_earners import (
    archived_earners, household_earners, kept_as_live, pension_sum_roles)
from apps.scholarship.income_engine import (
    effective_working_members, income_headroom, working_members)
from apps.scholarship.income_engine.household import (
    _income_earning_members, household_income_reconciliation)
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import create_document, make_application
from apps.scholarship.tests.test_pension import HeldPensionBase
from apps.scholarship.verdict_engine import build_verdict


def _stamp_case(stage='awaiting_qc', **kw):
    """A salary-route case with a structured roster: the father works, the mother keeps house,
    and the old ticks say only the mother earns."""
    fields = dict(income_route='salary', income_working_members=['mother'],
                  father_name='Sample Name A', father_occupation='factory',
                  mother_name='Sample Name B', mother_occupation='homemaker')
    fields.update(kw)
    if stage == 'awaiting_qc':
        fields['outcome'] = 'recommend'
    return make_application(stage, **fields)


def _slip_with_pay(app, member, gross):
    return create_document(
        application=app, doc_type='salary_slip', household_member=member,
        storage_path=f'fake/salary_slip/{member}/{app.id}',
        vision_fields={'fields': {'gross_income': gross, 'net_income': gross,
                                  'period': '08/2026'}})


def _need_picture(app):
    """The household income and the need band, as the officer and the verdict read them."""
    return {
        'household': household_income_reconciliation(app),
        'band': income_headroom(app, effective_working_members(app)),
        'income_fact': [f for f in build_verdict(app) if f.get('fact') == 'income'],
    }


def _decide(app, status='recommended'):
    app.status = status
    app.save(update_fields=['status'])
    return ScholarshipApplication.objects.get(pk=app.pk)


class TestTheNeedBandHoldsAtTheDecision(TestCase):
    def test_an_archived_paper_stays_out_after_the_decision(self):
        app = _stamp_case()
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        _slip_with_pay(app, 'mother', 'RM 1,200.00')       # the mother keeps house: archived
        self.assertEqual([a['role'] for a in archived_earners(app)], ['mother'])
        before = _need_picture(app)
        self.assertEqual(before['household']['read_total'], 1800.0)
        after_row = _decide(app)
        self.assertIsNotNone(after_row.earners_frozen_at)
        self.assertEqual(after_row.income_working_members, ['father'])
        self.assertEqual(_income_earning_members(after_row), ['father'])
        self.assertEqual(_need_picture(after_row), before)


class TestAnEmptyStampedListStaysEmpty(TestCase):
    def test_no_fall_back_across_the_decision(self):
        app = _stamp_case(father_occupation='unemployed')
        _slip_with_pay(app, 'mother', 'RM 1,200.00')
        before = _need_picture(app)
        self.assertEqual(effective_working_members(app), [])
        after_row = _decide(app)
        self.assertEqual(after_row.income_working_members, [])
        self.assertIsNotNone(after_row.earners_frozen_at)
        for any_route in (False, True):
            with self.subTest(any_route=any_route):
                self.assertEqual(effective_working_members(after_row, any_route=any_route), [])
        self.assertEqual(_income_earning_members(after_row), [])
        self.assertEqual(_need_picture(after_row), before)

    def test_the_stamp_is_what_stops_the_fall_back(self):
        stamped_row = _stamp_case(stage='recommended', income_working_members=[],
                                  earners_frozen_at=timezone.now())
        old_row = _stamp_case(stage='recommended', income_working_members=[])
        for row in (stamped_row, old_row):
            _slip_with_pay(row, 'mother', 'RM 1,200.00')
        self.assertEqual(effective_working_members(stamped_row), [])
        self.assertEqual(effective_working_members(stamped_row, any_route=True), [])
        self.assertEqual(_income_earning_members(stamped_row), [])
        self.assertEqual(effective_working_members(old_row), ['mother'])
        self.assertEqual(_income_earning_members(old_row), ['mother'])


class TestAnOldDecidedRowDoesNotMove(TestCase):
    def test_stored_ticks_and_tagged_papers_count_as_before(self):
        app = _stamp_case(stage='awarded')
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        self.assertIsNone(app.earners_frozen_at)
        self.assertEqual(working_members(app), ['mother'])
        self.assertEqual(effective_working_members(app), ['mother'])
        self.assertIsNone(household_earners(app))
        self.assertEqual(archived_earners(app), [])
        self.assertEqual(_income_earning_members(app), ['mother', 'father'])

    def test_an_empty_list_still_falls_back_to_tagged_papers(self):
        app = _stamp_case(stage='awarded', income_working_members=[])
        _slip_with_pay(app, 'father', 'RM 1,800.00')
        self.assertEqual(effective_working_members(app), ['father'])
        self.assertEqual(_income_earning_members(app), ['father'])

    def test_a_move_between_decided_statuses_adds_no_stamp(self):
        app = _stamp_case(stage='recommended')
        row = _decide(app, 'awarded')
        self.assertIsNone(row.earners_frozen_at)
        self.assertEqual(row.income_working_members, ['mother'])


class TestTheStampIsSetOnce(TestCase):
    def test_a_later_save_moves_neither_the_stamp_nor_the_list(self):
        row = _decide(_stamp_case())
        stamp = row.earners_frozen_at
        self.assertIsNotNone(stamp)
        self.assertTrue(timezone.is_aware(stamp))
        self.assertEqual(row.income_working_members, ['father'])
        row.mother_occupation = 'clerk'
        row.status = 'awarded'
        row.save(update_fields=['status', 'mother_occupation'])
        row.save()
        row = ScholarshipApplication.objects.get(pk=row.pk)
        self.assertEqual(row.earners_frozen_at, stamp)
        self.assertEqual(row.income_working_members, ['father'])

    def test_an_undecided_move_sets_no_stamp(self):
        app = _stamp_case(stage='profile_complete')
        app.status = 'interviewing'
        app.save(update_fields=['status'])
        app.refresh_from_db()
        self.assertIsNone(app.earners_frozen_at)


class TestAHeldPensionIsNotSummedOnAFrozenOrDecidedRow(HeldPensionBase):
    """TD-1174 (a), owner ruling 16 Dec 2026: an old case's held pension joins the household sum only while
    the list is not frozen and the case is not decided; a stamped or decided row reads as before."""

    def test_a_reopened_stamped_row_keeps_its_frozen_list(self):
        app = self.pension(self.case(stage='interviewing'), 'RM800')
        self.assertEqual(pension_sum_roles(app, ['mother']), ['father'])
        ScholarshipApplication.objects.filter(pk=app.pk).update(earners_frozen_at=timezone.now())
        row = ScholarshipApplication.objects.get(pk=app.pk)
        self.assertEqual(kept_as_live(row), {'father'})
        self.assertEqual(pension_sum_roles(row, ['mother']), [])
        self.assertEqual(self.within(row)[0]['counted'], [1500.0])

    def test_the_decision_stamps_the_row_and_the_sum_stays_on_the_stored_list(self):
        app = self.pension(self.case(stage='awaiting_qc'), 'RM800')
        self.assertEqual(self.within(app)[0]['counted'], [1500.0, 800.0])
        row = _decide(app)
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertEqual(row.income_working_members, ['mother'])
        self.assertEqual(pension_sum_roles(row, ['mother']), [])
        self.assertEqual(self.within(row)[0]['counted'], [1500.0])

    def test_a_decided_row_without_the_stamp_is_unchanged(self):
        for status in ('recommended', 'awarded', 'rejected'):
            with self.subTest(status=status):
                app = self.pension(self.case(stage='awaiting_qc'), 'RM800')
                ScholarshipApplication.objects.filter(pk=app.pk).update(status=status)
                row = ScholarshipApplication.objects.get(pk=app.pk)
                self.assertIsNone(row.earners_frozen_at)
                self.assertEqual(pension_sum_roles(row, ['mother']), [])
                self.assertEqual(self.within(row)[0]['counted'], [1500.0])
