"""First submit date decides "old" (owner ruling "old b", 9 Dec 2026).

A case is OLD when it was FIRST submitted before the cut-off (``family_asks.FAMILY_TICKS_KEPT_BEFORE``).
``first_submitted_at`` holds that date for ever:

* ``confirm_profile`` stamps it on the first submit only; a re-submit leaves it alone;
* a past send-back to the wizard kept it (the move itself is gone since 13 Dec 2026, and no live row
  shows one since the column went live: ``factories.historic_send_back``);
* ``family_earners.submitted_before_cut_off`` reads ``first_submitted_at or profile_completed_at``,
  so a legacy row (no column value) reads as before.

So an old case sent back and re-submitted after the cut-off still reads OLD: its stored ticks are
kept, the #117 pension ask stays, and the household income the means test sees does not move.

Also here: the stale-payslip ask (``freshness.stale_income_proof``) no longer fires for a member on
a no-income line on a NEW case; an old case, and the dry run's "before", ask as on live.

Sample data only; the cut-off is patched as in ``test_family_old_ticks_kept``.
"""
import datetime
from unittest import mock

from django.test import TestCase

from apps.scholarship.family_earners import (
    before_job_split, evidence_roles, keep_first_submit, kept_as_live, submitted_before_cut_off)
from apps.scholarship.income_engine import pension_members
from apps.scholarship.income_engine.freshness import stale_income_proof
from apps.scholarship.income_engine.household import household_income_reconciliation
from apps.scholarship.services import confirmation
from apps.scholarship.tests.factories import create_document, historic_send_back
from apps.scholarship.tests.test_family_old_ticks_kept import (
    CUT, NEW, OLD, _CutOff, _case, _fresh, _paper, _worker)

LATER = NEW + datetime.timedelta(days=5)          # a second re-submit, later still
TODAY = datetime.date(2026, 12, 15)
STALE = '07/2026'                                 # a pay period five months before TODAY


def _send_back(app):
    """A row a past send-back left behind (the product no longer makes one)."""
    return _fresh(historic_send_back(app))


def _submit(app, when):
    """The real submit, at ``when``, with the completeness gate passed."""
    with mock.patch.object(confirmation, 'application_completeness',
                           return_value={'complete': True}), \
            mock.patch.object(confirmation.timezone, 'now', return_value=when):
        assert confirmation.confirm_profile(app)
    return _fresh(app)


class TestTheSubmitStampsTheFirstDate(_CutOff):
    def test_the_first_submit_sets_it(self):
        app = _case(None, stage='shortlisted')
        self.assertIsNone(app.first_submitted_at)
        row = _submit(app, NEW)
        self.assertEqual((row.status, row.profile_completed_at, row.first_submitted_at),
                         ('profile_complete', NEW, NEW))

    def test_a_second_submit_does_not_change_it(self):
        row = _submit(_case(None, stage='shortlisted'), OLD)
        self.assertFalse(confirmation.confirm_profile(row))      # already submitted: a no-op
        self.assertEqual(_fresh(row).first_submitted_at, OLD)
        row = _submit(_send_back(row), NEW)                       # sent back, submitted again
        self.assertEqual((row.profile_completed_at, row.first_submitted_at), (NEW, OLD))

    def test_nothing_clears_it(self):
        row = _submit(_case(None, stage='shortlisted'), OLD)
        for when in (NEW, LATER):                                 # two rounds of send-back
            row = _send_back(row)
            self.assertEqual((row.profile_completed_at, row.first_submitted_at), (None, OLD))
            row = _submit(row, when)
            self.assertEqual((row.profile_completed_at, row.first_submitted_at), (when, OLD))


class TestARowFromAPastSendBack(_CutOff):
    def test_it_reads_old_or_new_by_its_first_submit_date(self):
        for label, when, old in (('old', OLD, True), ('new', NEW, False)):
            with self.subTest(case=label):
                row = _send_back(_case(when))
                self.assertEqual((row.status, row.profile_completed_at, row.first_submitted_at),
                                 ('shortlisted', None, when))
                self.assertEqual(submitted_before_cut_off(row), old)

    def test_the_first_of_two_dates_decides(self):
        app = _case(NEW)
        type(app).objects.filter(pk=app.pk).update(first_submitted_at=OLD)
        row = _send_back(_fresh(app))
        self.assertEqual((row.profile_completed_at, row.first_submitted_at), (None, OLD))
        self.assertTrue(submitted_before_cut_off(row))

    def test_the_helper_alone(self):
        app = _case(None, stage='shortlisted')
        self.assertFalse(keep_first_submit(app))                  # nothing to keep
        self.assertIsNone(app.first_submitted_at)
        app.profile_completed_at = OLD
        self.assertTrue(keep_first_submit(app))
        app.profile_completed_at = NEW
        self.assertFalse(keep_first_submit(app))                  # the first date stays
        self.assertEqual(app.first_submitted_at, OLD)


class TestLegacyRows(_CutOff):
    def test_no_stamps_past_the_drafts_is_old(self):
        for stage in ('profile_complete', 'interviewing'):
            with self.subTest(stage=stage):
                app = _case(None, stage=stage)
                self.assertIsNone(app.first_submitted_at)
                self.assertTrue(submitted_before_cut_off(app))

    def test_a_never_sent_draft_is_new(self):
        for stage in ('shortlisted', 'submitted'):
            with self.subTest(stage=stage):
                self.assertFalse(submitted_before_cut_off(_case(None, stage=stage)))

    def test_the_column_wins_over_the_latest_stamp(self):
        app = _case(NEW)
        self.assertFalse(submitted_before_cut_off(app))
        type(app).objects.filter(pk=app.pk).update(first_submitted_at=OLD)
        self.assertTrue(submitted_before_cut_off(_fresh(app)))


class TestEdge4AnOldCaseSentBackAndResubmittedAfterTheCutOff(_CutOff):
    """First submitted before the cut-off, sent back, submitted again after it: it reads OLD."""

    def test_it_reads_old_and_keeps_its_ticks_and_the_pension_ask(self):
        app = _worker(_case(OLD, ticks=['father', 'brother'], others=[('brother', 'factory')]),
                      'brother')
        self.assertEqual(evidence_roles(app), ['father', 'brother'])     # as on live
        self.assertEqual(pension_members(app), ['father'])
        row = _submit(_send_back(app), NEW)
        self.assertEqual((row.status, row.profile_completed_at, row.first_submitted_at),
                         ('profile_complete', NEW, OLD))
        self.assertTrue(submitted_before_cut_off(row))
        self.assertEqual(pension_members(row), ['father'])              # the #117 ask stays
        self.assertEqual(row.income_working_members, ['father', 'brother'])
        self.assertEqual(evidence_roles(row), ['father', 'brother'])     # stored ticks are kept

    def test_the_un_ticked_plain_retired_father_is_still_kept_as_live(self):
        app = _case(OLD, ticks=['brother'], others=[('brother', 'factory')])
        row = _submit(_send_back(app), NEW)
        self.assertEqual(kept_as_live(row), {'father'})

    def test_money_path_household_income_does_not_move(self):
        """A plain retired father with a pension statement in the payslip slot (counting, as on
        live, on an old case) and a working brother. The send-back and the re-submit leave the
        household income the means test reads exactly where it was."""
        app = _worker(_case(OLD, ticks=['brother'], others=[('brother', 'factory')]), 'brother')
        _paper(app, 'salary_slip', 'father')
        before = household_income_reconciliation(_fresh(app))
        sent_back = _send_back(app)
        self.assertEqual(household_income_reconciliation(sent_back), before)
        row = _submit(sent_back, NEW)
        self.assertEqual(household_income_reconciliation(row), before)
        # The same shape FIRST submitted after the cut-off leaves his statement out: so the old
        # figure above does carry his pension, and keeping "old" is what keeps it.
        new = _worker(_case(NEW, ticks=['brother'], others=[('brother', 'factory')]), 'brother')
        _paper(new, 'salary_slip', 'father')
        self.assertGreater(before['read_total'],
                           household_income_reconciliation(_fresh(new))['read_total'])

    def test_a_case_first_submitted_after_the_cut_off_stays_new(self):
        app = _case(NEW, ticks=['father', 'brother'], others=[('brother', 'factory')])
        row = _submit(_send_back(app), LATER)
        self.assertEqual((row.profile_completed_at, row.first_submitted_at), (LATER, NEW))
        self.assertFalse(submitted_before_cut_off(row))
        self.assertEqual(pension_members(row), [])
        self.assertEqual(kept_as_live(row), set())
        self.assertEqual(evidence_roles(row), ['brother'])               # a tick does not list him


def _stale_slip(app, member):
    create_document(application=app, doc_type='salary_slip', household_member=member,
                    storage_path=f'fake/stale/{member}/{app.id}',
                    vision_fields={'fields': {'gross_income': 'RM 1,500.00',
                                              'net_income': 'RM 1,500.00', 'period': STALE}})
    return _fresh(app)


class TestTheStaleSlipAsk(_CutOff):
    """A five-month-old slip is the only slip on file."""

    def test_a_new_case_with_a_no_income_member_has_no_ask(self):
        for label, roster, member in (('plain retired father', dict(father='retired'), 'father'),
                                      ('homemaker mother', dict(father='driver'), 'mother')):
            with self.subTest(member=label):
                app = _stale_slip(_case(NEW, **roster), member)
                self.assertFalse(stale_income_proof(app, today=TODAY))

    def test_an_old_case_asks_as_on_live(self):
        app = _stale_slip(_case(OLD, father='retired'), 'father')
        self.assertTrue(stale_income_proof(app, today=TODAY))

    def test_the_dry_runs_before_asks(self):
        app = _stale_slip(_case(NEW, father='retired'), 'father')
        with before_job_split():
            self.assertTrue(stale_income_proof(app, today=TODAY))

    def test_a_working_member_with_a_stale_slip_still_asks(self):
        app = _stale_slip(_case(NEW, father='driver', ticks=['father']), 'father')
        self.assertFalse(submitted_before_cut_off(app))
        self.assertTrue(stale_income_proof(app, today=TODAY))

    def test_the_boundary_case_is_new(self):
        app = _stale_slip(_case(CUT, father='retired'), 'father')
        self.assertFalse(stale_income_proof(app, today=TODAY))
