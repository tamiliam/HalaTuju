"""TD-1174 (b), the old TD-959, owner ruling "pc1" (16 Dec 2026): a pension counts as income, like a payslip.

A retired or unable parent can hold an EPF statement with no employer ("No. Majikan 000000000"): old
savings, no contributions now. It says nothing of his pension or allowance, so it must not make his income
known as RM0. ``family_earners.pension_epf_skipped`` decides it once; three readers follow it, so the sum,
the card and the evidence gate agree:

* the sum and the card (``amounts.earner_monthly_income``, read by ``income_informal_cap.card_income``):
  no figure, so he falls to a declared amount or unknown;
* the per-earner answer (``income_shown``) and the gate arm it re-expresses
  (``evidence._member_has_epf_value``): no income shown, so his pension statement is asked for.

Nothing moves on a case not yet submitted, a row decided before ``family_earners.PENSION_RULE_FROM`` (even
once reopened), a decided status with no dated mark, or inside ``derivation_off``. A row decided from that
time on keeps it through the decision and the stamp, so the band does not move at the decision (round 2).
A no-employer EPF still reads RM0 for every other job (``unemployed_recent`` included).
"""
from datetime import timedelta

from django.utils import timezone

from apps.scholarship import income_shown as isx
from apps.scholarship.fact_bands import CERTAIN, UNVERIFIABLE
from apps.scholarship.family_earners import (
    derivation_off, kept_as_live, pension_epf_skipped, pension_sum_roles)
from apps.scholarship.income_engine import (
    _member_has_epf_value, _member_income_documented, earner_monthly_income, effective_working_members,
    income_headroom, income_per_capita, member_income_evidenced, member_income_status, pension_members,
    usable_salary_slip)
from apps.scholarship.income_engine.household import household_income_reconciliation
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.tests.factories import make_application, make_student
from apps.scholarship.tests.test_family_earners_stamp import _decide
from apps.scholarship.tests.test_pension import NEW, HeldPensionBase, pension_rule_from
from apps.scholarship.tests.test_req90_p2f2c_income_switch import (
    FATHER, FATHER_NRIC, MOTHER, MOTHER_NRIC, IncomeSwitchBase)

NO_EMPLOYER = {'name': FATHER, 'nric': FATHER_NRIC, 'employer_number': '000000000'}
WITH_EMPLOYER = {'name': FATHER, 'nric': FATHER_NRIC, 'employer_number': '123456789',
                 'employee_contribution_total': 'RM1,320.00', 'months_counted': '6'}   # RM2,000 a month


class PensionEpfBase(IncomeSwitchBase):
    """A submitted new case on the salary route: the father's job is ``father``, the mother is a clerk with
    her IC and a RM1,500 payslip; the father has his IC and one EPF statement. Household of 4."""

    def setUp(self):
        super().setUp()
        pension_rule_from(self)

    def before_the_cut_off(self):
        pension_rule_from(self, timezone.now() + timedelta(days=1))

    def case(self, father='retired_pension', epf=NO_EMPLOYER, stage='profile_complete', submitted=True,
             mother='clerk', **kw):
        student = make_student(name='ANIS A/P RAMAN', household_size=4)
        kw = dict(dict(income_declared={}, other_family_members=[]), **kw)
        app = make_application(stage, student=student, income_route='salary', income_earner='father',
                               income_working_members=['father', 'mother'],
                               father_name=FATHER, father_occupation=father,
                               mother_name=MOTHER, mother_occupation=mother,
                               siblings_in_school=0, siblings_in_tertiary=0, **kw)
        ScholarshipApplication.objects.filter(pk=app.pk).update(
            profile_completed_at=NEW if submitted else None, first_submitted_at=NEW if submitted else None)
        self.ic(app, 'mother', MOTHER, MOTHER_NRIC)
        self.slip(app, 'mother', MOTHER, MOTHER_NRIC, gross='RM1,500')
        self.ic(app, 'father', FATHER, FATHER_NRIC)
        if epf is not None:
            self.doc(app, 'epf', 'father', dict(epf))
        return ScholarshipApplication.objects.get(pk=app.pk)

    def within(self, app):
        from apps.scholarship.card_chips_income import income_card_input
        route = next(r for r in income_card_input(app) if r['kind'] == 'salary')
        return next(e for e in route['entries'] if e['track'] == 'within_limit')

    def assertSkipped(self, app, member='father'):
        self.assertEqual(earner_monthly_income(app, member), (None, 'unknown'))
        shown = isx.income_shown(app, member)
        self.assertFalse(shown.shown)
        self.assertEqual([u.reason for u in shown.unusable], [isx.REASON_NO_VALUE])
        self.assertFalse(_member_has_epf_value(app, member))

    def assertAsBefore(self, app, member='father'):
        self.assertEqual(earner_monthly_income(app, member), (0.0, 'epf_estimate'))
        self.assertEqual(isx.income_shown(app, member).way, isx.WAY_EPF)
        self.assertTrue(_member_has_epf_value(app, member))


class TestANoEmployerEpfIsNoPension(PensionEpfBase):
    def test_the_sum_has_no_figure_for_him(self):
        app = self.case()
        self.assertTrue(pension_epf_skipped(app, 'father', NO_EMPLOYER))
        self.assertSkipped(app)
        self.assertEqual(income_per_capita(app, ['father', 'mother']), (None, False))

    def test_a_typed_amount_with_no_paper_stays_unproven(self):
        app = self.case(income_declared={'father': 700})
        self.assertEqual(earner_monthly_income(app, 'father'), (None, 'declared_unproven'))

    def test_the_card_does_not_pass_on_it(self):
        app = self.case()
        entry = self.within(app)
        self.assertEqual(entry['counted'], [1500.0])
        self.assertEqual(entry['unread'], [{'doc': 'epf', 'member': 'father'}])
        self.assertEqual(entry['rows'][0][1:3], ('not', 'unreadable'))
        fact = self.fact(app)
        self.assertNotEqual(fact['band'], CERTAIN)
        self.assertNotEqual(fact['status'], 'verified')

    def test_the_gate_and_the_per_earner_answer_agree(self):
        """``income_shown`` re-expresses the gate's three arms (``test_income_shown``); the EPF arm moves with it."""
        app = self.case()
        inline = (usable_salary_slip(app, 'father') or _member_has_epf_value(app, 'father'))
        self.assertIs(isx.income_shown(app, 'father').shown, inline)
        self.assertFalse(member_income_evidenced(app, 'father'))

    def test_his_pension_statement_is_asked_for(self):
        app = self.case()
        self.assertFalse(_member_income_documented(app, 'father'))
        self.assertEqual(member_income_status(app, 'father'), 'need_proof')

    def test_the_note_asks_for_a_paper_with_the_amount(self):
        """Round 2: the officer's note asks for a paper that shows his monthly income, never a clearer copy of
        an EPF that was read well (``income_paper_words.amount_read_on``). The band stays as it was."""
        from apps.scholarship.card_notes import CLEARER, SHOW_AMOUNT, card_notes
        app = self.case()
        note = next(n for n in card_notes(app, with_income=True) if n['card'] == 'income')
        self.assertEqual(note['band'], UNVERIFIABLE)
        line = next(n for n in note['needed'] if n['doc'] == 'epf' and n.get('member') == 'father')
        self.assertEqual(line['action'], SHOW_AMOUNT)
        self.assertNotEqual(line['action'], CLEARER)

    def test_unable_with_an_allowance(self):
        app = self.case(father='clerk', mother='unable_allowance')
        self.doc(app, 'epf', 'mother', dict(NO_EMPLOYER, name=MOTHER, nric=MOTHER_NRIC))
        app = ScholarshipApplication.objects.get(pk=app.pk)
        self.assertEqual(earner_monthly_income(app, 'mother'), (1500.0, 'salary'))     # the payslip first
        self.assertFalse(_member_has_epf_value(app, 'mother'))
        self.assertTrue(isx.income_shown(app, 'mother').shown)                            # by her payslip

    def test_unable_with_an_allowance_and_only_the_epf(self):
        app = self.case(father='unable_allowance')
        self.assertSkipped(app)


class TestOtherNoEmployerEpfsReadAsBefore(PensionEpfBase):
    def test_an_epf_with_an_employer_still_counts(self):
        app = self.case(epf=WITH_EMPLOYER)
        self.assertFalse(pension_epf_skipped(app, 'father', WITH_EMPLOYER))
        self.assertEqual(earner_monthly_income(app, 'father'), (2000.0, 'epf_estimate'))
        self.assertTrue(_member_has_epf_value(app, 'father'))

    def test_recently_unemployed_reads_rm0(self):
        self.assertAsBefore(self.case(father='unemployed_recent'))

    def test_a_worker_reads_rm0(self):
        self.assertAsBefore(self.case(father='clerk'))

    def test_plain_retired_on_a_new_case_reads_rm0(self):
        """"Retired, no pension" on a case first sent from the cut-off on: his own answer says no pension."""
        app = self.case(father='retired')
        self.assertFalse(pension_epf_skipped(app, 'father', NO_EMPLOYER))
        self.assertEqual(earner_monthly_income(app, 'father'), (0.0, 'epf_estimate'))

    def test_a_role_shared_with_a_worker_reads_rm0(self):
        brothers = [{'role': 'brother', 'name': 'Sample Name D', 'occupation': 'retired_pension'},
                    {'role': 'brother', 'name': 'Sample Name E', 'occupation': 'clerk'}]
        app = self.case(other_family_members=brothers)
        self.assertFalse(pension_epf_skipped(app, 'brother', NO_EMPLOYER))
        self.assertTrue(pension_epf_skipped(app, 'father', NO_EMPLOYER))


#: The dated mark each decided status leaves (``family_earners._DECISION_STAMPS``).
MARKS = {'recommended': 'recommended_at', 'awarded': 'awarded_at', 'rejected': 'rejected_at'}


class TestTheGuards(PensionEpfBase):
    """Nothing moves where part (a) moves nothing: not yet submitted, decided before the cut-off, a decided
    status with no dated mark, derivation off. A row decided from the cut-off on keeps the EPF unknown."""

    def test_not_yet_submitted(self):
        app = self.case(stage='shortlisted', submitted=False)
        self.assertFalse(pension_epf_skipped(app, 'father', NO_EMPLOYER))
        self.assertAsBefore(app)
        self.assertEqual(self.within(app)['counted'], [0.0])      # the father's own Check 1 route, as before

    def decided(self, status):
        app = self.case()
        ScholarshipApplication.objects.filter(pk=app.pk).update(status=status, **{MARKS[status]: timezone.now()})
        return ScholarshipApplication.objects.get(pk=app.pk)

    def test_decided_after_the_cut_off(self):
        for status in MARKS:
            with self.subTest(status=status):
                self.assertSkipped(self.decided(status))

    def test_decided_before_the_cut_off(self):
        self.before_the_cut_off()
        for status in MARKS:
            with self.subTest(status=status):
                self.assertAsBefore(self.decided(status))

    def test_a_decided_status_with_no_dated_mark(self):
        for status in MARKS:
            with self.subTest(status=status):
                app = self.case()
                ScholarshipApplication.objects.filter(pk=app.pk).update(status=status)
                self.assertAsBefore(ScholarshipApplication.objects.get(pk=app.pk))

    def stamped(self):
        app = self.case(stage='interviewing')
        self.assertSkipped(app)
        ScholarshipApplication.objects.filter(pk=app.pk).update(earners_frozen_at=timezone.now())
        return ScholarshipApplication.objects.get(pk=app.pk)

    def test_frozen_after_the_cut_off(self):
        self.assertSkipped(self.stamped())

    def test_frozen_before_the_cut_off(self):
        self.before_the_cut_off()
        self.assertAsBefore(self.stamped())

    def test_derivation_off(self):
        app = self.case()
        with derivation_off():
            self.assertAsBefore(app)
            self.assertEqual(sorted(self.within(app)['counted']), [0.0, 1500.0])


class TestAnOldCasePlainRetiredParent(HeldPensionBase):
    """An old case (first sent before the cut-off): a plain retired father read "Retired / pensioner" there,
    so his no-employer EPF says nothing of his pension, and the #117 pension question is asked again."""

    def with_epf(self, app):
        self.doc(app, 'epf', 'father', dict(NO_EMPLOYER))
        return ScholarshipApplication.objects.get(pk=app.pk)

    def test_kept_as_on_live_and_the_question_comes_back(self):
        app = self.with_epf(self.case())
        self.assertEqual(kept_as_live(app), {'father'})
        self.assertTrue(pension_epf_skipped(app, 'father', NO_EMPLOYER))
        self.assertEqual(earner_monthly_income(app, 'father'), (None, 'unknown'))
        self.assertFalse(_member_income_documented(app, 'father'))
        self.assertEqual(pension_members(app), ['father'])

    def test_ticked_as_an_earner(self):
        app = self.with_epf(self.case(ticks=('father', 'mother')))
        self.ic(app, 'father', FATHER, FATHER_NRIC)
        app = ScholarshipApplication.objects.get(pk=app.pk)
        self.assertEqual(earner_monthly_income(app, 'father'), (None, 'unknown'))
        self.assertEqual(self.within(app)[0]['counted'], [1500.0])
        self.assertEqual(pension_members(app), ['father'])

    def rejected(self):
        app = self.with_epf(self.case(stage='awaiting_qc'))
        ScholarshipApplication.objects.filter(pk=app.pk).update(status='rejected', rejected_at=timezone.now())
        return ScholarshipApplication.objects.get(pk=app.pk)

    def test_decided_after_the_cut_off_keeps_the_question(self):
        row = self.rejected()
        self.assertEqual(earner_monthly_income(row, 'father'), (None, 'unknown'))
        self.assertEqual(pension_members(row), ['father'])

    def test_decided_before_the_cut_off_reads_as_before(self):
        pension_rule_from(self, timezone.now() + timedelta(days=1))
        row = self.rejected()
        self.assertEqual(earner_monthly_income(row, 'father'), (0.0, 'epf_estimate'))
        self.assertEqual(pension_members(row), [])

    def test_a_decided_status_with_no_dated_mark_reads_as_before(self):
        app = self.with_epf(self.case(stage='awaiting_qc'))
        ScholarshipApplication.objects.filter(pk=app.pk).update(status='rejected')
        row = ScholarshipApplication.objects.get(pk=app.pk)
        self.assertEqual(earner_monthly_income(row, 'father'), (0.0, 'epf_estimate'))
        self.assertEqual(pension_members(row), [])

    def test_a_new_case_reads_as_before(self):
        app = self.with_epf(self.case(when=NEW))
        self.assertFalse(pension_epf_skipped(app, 'father', NO_EMPLOYER))
        self.assertEqual(pension_members(app), [])


def _epf_picture(test, app, within):
    """The household sum and the need band as the card, the verdict and the officer read them."""
    entry = within(app)
    members = effective_working_members(app)
    return {'household': household_income_reconciliation(app),
            'band': income_headroom(app, list(members) + pension_sum_roles(app, members)),
            'father': earner_monthly_income(app, 'father'),
            'sum': (sorted(entry['counted']), entry['unread'], entry['rows']),
            'fact': {k: test.fact(app)[k] for k in ('band', 'status', 'points')}}


class TestTheBandDoesNotMoveAtTheDecision(PensionEpfBase):
    """Family ruling A: from awaiting QC to the stamped decision, the no-employer EPF stays no figure, so
    neither the household sum nor the need band moves."""

    def test_a_new_case_retired_with_a_pension(self):
        app = self.case(stage='awaiting_qc', outcome='recommend')
        before = _epf_picture(self, app, self.within)
        self.assertEqual(before['father'], (None, 'unknown'))
        row = _decide(app)
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertEqual(_epf_picture(self, row, self.within), before)


class TestAnOldCaseEpfDoesNotMoveAtTheDecision(HeldPensionBase):
    def test_a_kept_father_with_only_the_epf(self):
        app = self.case(stage='awaiting_qc')
        self.doc(app, 'epf', 'father', dict(NO_EMPLOYER))
        app = ScholarshipApplication.objects.get(pk=app.pk)
        before = _epf_picture(self, app, lambda a: self.within(a)[0])
        self.assertEqual(before['father'], (None, 'unknown'))
        row = _decide(app)
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertEqual(_epf_picture(self, row, lambda a: self.within(a)[0]), before)
