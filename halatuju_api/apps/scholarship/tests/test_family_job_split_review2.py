"""Job-list split, review round 2 (owner rulings of 9 Dec 2026).

R3: for "Unemployed, job ended in the last 12 months" (``unemployed_recent``) a payslip older than
12 months counts for NOTHING: not as paper, not as an amount, not as the source of any ask, nudge
or check. These pins cover the readers review round 2 found still reading such a slip: the stale
ask (S1), the EPF ask (S2), the cluster name check (N1), the cluster advice and the "has income
papers" flag (sweep). R1 / R4: a plain retired or unable parent gets no EPF ask on a new case; an
old case reads as live (F5). S3: the dry run's "before" reading shows the #117 pension ask as live.

Invented names and numbers only. "Today" is fixed; the real clock is never read.
"""
import datetime
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase

from apps.scholarship import family_asks
from apps.scholarship.family_earners import before_job_split, derivation_off
from apps.scholarship.income_engine import advice, evidence, freshness
from apps.scholarship.income_engine.advice import income_cluster_advice
from apps.scholarship.income_engine.epf_evidence import employed_epf_members, slip_epf_evidence
from apps.scholarship.income_engine.evidence import member_cluster_complete
from apps.scholarship.income_engine.freshness import stale_income_proof
from apps.scholarship.income_engine.household import _member_has_income_doc
from apps.scholarship.income_engine.pension import pension_members
from apps.scholarship.tests.factories import create_document, make_application, make_student

TODAY = datetime.date(2026, 12, 15)
CUT = datetime.datetime(2026, 12, 8, 4, 0, 0, tzinfo=datetime.timezone.utc)   # patched cut-off
OLD = CUT - datetime.timedelta(days=3)          # submitted before it: an old case ("old b")
NEW = CUT + datetime.timedelta(hours=2)         # submitted after it: a new case

M14, M13, M10, M5 = '10/2025', '11/2025', '02/2026', '07/2026'    # pay periods, months before TODAY


def _case(father='unemployed_recent', mother='homemaker', **kw):
    fields = dict(income_route='salary', income_working_members=[], income_declared={},
                  father_name='Sample Name A', father_occupation=father,
                  mother_name='Sample Name B', mother_occupation=mother,
                  other_family_members=[], siblings_in_school=0, siblings_in_tertiary=0)
    fields.update(kw)
    return make_application('interviewing', student=make_student(name='Sample Name C'), **fields)


def _slip(app, member, period, kwsp=None):
    vf = {'fields': {'gross_income': 'RM 1,500.00', 'net_income': 'RM 1,500.00', 'period': period}}
    if kwsp is not None:
        vf['authenticity'] = {'status': 'genuine', 'markers': {'kwsp': kwsp}}
    return create_document(
        application=app, doc_type='salary_slip', household_member=member,
        storage_path=f'fake/salary_slip/{member}/{period}/{app.id}', vision_fields=vf)


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestStaleAskS1(TestCase):
    def test_a_14_month_slip_alone_raises_no_stale_ask(self, _today):
        app = _case()
        _slip(app, 'father', M14)
        self.assertFalse(stale_income_proof(app))

    def test_a_14_and_a_10_month_slip_raise_no_stale_ask(self, _today):
        app = _case()
        _slip(app, 'father', M14)
        _slip(app, 'father', M10)
        self.assertFalse(stale_income_proof(app))

    def test_a_10_month_slip_alone_raises_no_stale_ask(self, _today):
        app = _case()
        _slip(app, 'father', M10)
        self.assertFalse(stale_income_proof(app))

    def test_a_working_mothers_5_month_slip_still_raises_it(self, _today):
        app = _case(mother='clerk')
        _slip(app, 'father', M14)
        _slip(app, 'mother', M5)
        self.assertTrue(stale_income_proof(app))


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestEpfAskS2(TestCase):
    def test_slip_epf_evidence_skips_a_too_old_slip(self, _today):
        app = _case()
        _slip(app, 'father', M14, kwsp=True)
        self.assertEqual(slip_epf_evidence(app, 'father'), 'unknown')

    def test_slip_epf_evidence_reads_a_10_month_slip(self, _today):
        app = _case()
        _slip(app, 'father', M10, kwsp=True)
        self.assertEqual(slip_epf_evidence(app, 'father'), 'yes')

    def test_a_too_old_slip_raises_no_epf_ask(self, _today):
        app = _case()
        _slip(app, 'father', M14, kwsp=True)
        self.assertEqual(employed_epf_members(app), [])

    def test_a_10_month_slip_still_raises_the_epf_ask(self, _today):
        app = _case()
        _slip(app, 'father', M10, kwsp=True)
        self.assertEqual(employed_epf_members(app), ['father'])

    def test_a_working_fathers_14_month_slip_still_raises_it(self, _today):
        app = _case(father='factory')
        _slip(app, 'father', M14, kwsp=True)
        self.assertEqual(employed_epf_members(app), ['father'])


class TestPlainRetiredGetsNoEpfAskF5(TestCase):
    """R1: plain retired / unable earns nothing, so a paper in the payslip slot raises no EPF ask
    on a new case or a draft. R4: an old submitted case reads as live (the ask stays)."""

    def setUp(self):
        patcher = mock.patch.object(family_asks, 'FAMILY_TICKS_KEPT_BEFORE', CUT)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_new_case_no_epf_ask(self):
        for code in ('retired', 'unable'):
            with self.subTest(code=code):
                app = _case(father=code, profile_completed_at=NEW)
                _slip(app, 'father', M5, kwsp=True)
                self.assertEqual(employed_epf_members(app), [])

    def test_draft_no_epf_ask(self):
        app = make_application('submitted', student=make_student(name='Sample Name C'),
                               income_route='salary', father_name='Sample Name A',
                               father_occupation='retired', mother_occupation='homemaker',
                               profile_completed_at=None)
        _slip(app, 'father', M5, kwsp=True)
        self.assertEqual(employed_epf_members(app), [])

    def test_old_case_keeps_the_epf_ask_as_live(self):
        for code in ('retired', 'unable'):
            with self.subTest(code=code):
                app = _case(father=code, profile_completed_at=OLD)
                _slip(app, 'father', M5, kwsp=True)
                self.assertEqual(employed_epf_members(app), ['father'])

    def test_the_dry_runs_before_reading_keeps_it_as_live(self):
        app = _case(father='retired', profile_completed_at=NEW)
        _slip(app, 'father', M5, kwsp=True)
        with derivation_off(), before_job_split():
            self.assertEqual(employed_epf_members(app), ['father'])
        with derivation_off():                      # the replay lens's switch alone changes nothing
            self.assertEqual(employed_epf_members(app), [])

    def test_retired_with_a_pension_is_an_earner(self):
        app = _case(father='retired_pension', profile_completed_at=NEW)
        _slip(app, 'father', M5, kwsp=True)
        self.assertEqual(employed_epf_members(app), ['father'])


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestClusterNameCheckN1(TestCase):
    """The cluster is otherwise complete (IC links, income shown another way); only the slip's
    name check decides."""

    def _complete(self, app):
        mismatch = {'name_status': 'mismatch', 'nric_status': 'match'}
        with mock.patch.object(evidence, '_member_ic_doc', return_value=object()), \
                mock.patch.object(evidence, 'student_income_ic_check',
                                  return_value={'readable': True, 'name_status': 'match'}), \
                mock.patch.object(evidence, 'member_income_evidenced', return_value=True), \
                mock.patch.object(evidence, 'student_income_proof_check', return_value=mismatch):
            return member_cluster_complete(app, 'father')

    def test_a_too_old_slip_with_a_wrong_name_is_not_read(self, _today):
        app = _case()
        _slip(app, 'father', M14)
        self.assertTrue(self._complete(app))

    def test_a_10_month_slip_with_a_wrong_name_still_counts(self, _today):
        app = _case()
        _slip(app, 'father', M10)
        self.assertFalse(self._complete(app))


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestClusterAdviceSweep(TestCase):
    def test_no_ic_nudge_from_a_too_old_slip(self, _today):
        app = _case()
        _slip(app, 'father', M14)
        self.assertEqual(income_cluster_advice(app, 'father'), '')

    def test_a_10_month_slip_still_asks_for_the_ic(self, _today):
        app = _case()
        _slip(app, 'father', M10)
        self.assertEqual(income_cluster_advice(app, 'father'), 'income_ic_needed')

    def test_no_person_mismatch_from_a_too_old_slip(self, _today):
        app = _case()
        _slip(app, 'father', M14)
        mismatch = {'name_status': 'mismatch', 'nric_status': 'match'}
        with mock.patch.object(advice, '_member_ic_doc', return_value=object()), \
                mock.patch.object(advice, 'student_income_ic_check',
                                  return_value={'readable': True, 'name_status': 'match'}), \
                mock.patch.object(advice, 'student_income_proof_check', return_value=mismatch):
            self.assertEqual(income_cluster_advice(app, 'father'), 'income_proof_needed')


@mock.patch.object(freshness.timezone, 'localdate', return_value=TODAY)
class TestHasIncomePapersSweep(TestCase):
    def test_a_too_old_slip_is_no_paper(self, _today):
        app = _case()
        _slip(app, 'father', M14)
        self.assertFalse(_member_has_income_doc(app, 'father'))

    def test_a_10_month_slip_is_a_paper(self, _today):
        app = _case()
        _slip(app, 'father', M10)
        self.assertTrue(_member_has_income_doc(app, 'father'))

    def test_a_working_fathers_old_slip_is_a_paper(self, _today):
        app = _case(father='factory')
        _slip(app, 'father', M14)
        self.assertTrue(_member_has_income_doc(app, 'father'))


class TestDryRunBeforeReadingS3(TestCase):
    """The dry run's "before" is the case as on live today: the #117 pension ask is there for a
    plain retired parent with no income paper, and gone "after". The normal gate is unchanged."""

    def test_pension_members_follow_the_before_switch_only(self):
        app = _case(father='retired', mother='clerk', income_working_members=['mother'])
        self.assertEqual(pension_members(app), [])
        with before_job_split():
            self.assertEqual(pension_members(app), ['father'])
        with derivation_off():
            self.assertEqual(pension_members(app), [])
        self.assertEqual(pension_members(app), [])

    def test_the_dry_run_line_shows_the_ask_going_away(self):
        app = _case(father='retired', mother='clerk', income_working_members=['mother'])
        out = StringIO()
        call_command('family_earners_dry_run', '--ids', str(app.id), stdout=out)
        line = next(x for x in out.getvalue().splitlines() if x.startswith(f'id={app.id} '))
        asks_before = line.split('asks_before=[')[1].split(']')[0].split(',')
        asks_after = line.split('asks_after=[')[1].split(']')[0].split(',')
        self.assertIn('pension_amount_unknown', asks_before)
        self.assertNotIn('pension_amount_unknown', asks_after)
