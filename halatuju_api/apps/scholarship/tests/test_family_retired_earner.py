"""Owner ruling 8 Dec 2026: "A retired parent is NOT a separate track. Treat a retired member exactly
like any other earner. Use the exact templates that exist today."

Since the job-list split (owner 9 Dec 2026) that ruling is carried by the "not working, has
income" codes: a member on "Retired, gets a pension" (``retired_pension``) or "Unable to work, gets
an allowance" (``unable_allowance``) is on the worked-out earner list
(``family_earners.evidence_roles``) like any worker: the same card, slots and rules. The served
``kind`` ('work' | 'pension') is a display label only. Plain 'retired' and 'unable' (no pension,
no allowance) are not earners on a new case; ``test_family_job_split.py`` pins card or no card for
every code.

What this file pins:

* PARITY: a worked-out case with a retired father on a pension reads exactly like the live case
  where the student ticked the father (derivation off, stored ticks ["father"]), paper by paper;
* the live case shape: a cash amount + a read supporting letter clears income, before and after
  the decision stamps the row;
* unable with an allowance is on the list as 'work'; homemaker / unemployed / deceased /
  no_contact are not;
* no earner and no STR still cannot submit;
* the freeze: the decision stamps the retired father in and the answers stop moving;
* a NEW submitted case whose retired parent on a pension was never ticked: what newly appears; a
  plain retired parent (no pension) adds no one. An OLD one (owner ruling "old b", 8 Dec 2026)
  reads exactly as live: ``test_family_old_ticks_kept.py``.

Invented names and numbers only.
"""
from django.test import TestCase
from django.utils import timezone

from apps.scholarship import services, verdict_engine
from apps.scholarship.check2_queries import _gap_sets
from apps.scholarship.family import BENEFIT_OCC, NON_EARNING
from apps.scholarship.family_asks import FAMILY_ASK_CODES
from apps.scholarship.family_earners import (
    derivation_off, derives, evidence_roles, household_earners)
from apps.scholarship.income_engine import (
    earner_monthly_income, income_per_capita, salary_income_satisfied, working_members)
from apps.scholarship.models import ScholarshipApplication
from apps.scholarship.resolution import STUDENT_DOC_REQUEST_CODES, _ticketable_unresolved
from apps.scholarship.services.document_gate import document_codes
from apps.scholarship.services.offer_sync import revert_if_profile_incomplete
from apps.scholarship.tests.factories import (
    APPROVED_INFORMAL_FIELDS, create_document, make_application, make_student)
from apps.scholarship.tests.test_family_old_ticks_kept import complete_salary_case

STUDENT = 'Anbu A/L Devaraj'
FATHER = 'Devaraj A/L Munusamy'
MOTHER = 'Kamala A/P Suppiah'
BROTHER = 'Kumar A/L Devaraj'

_SLIP = {'gross_income': 'RM 1,500.00', 'net_income': 'RM 1,500.00', 'period': '08/2026'}
_EPF = {'employee_contribution_total': 'RM 1,188.00', 'months_counted': '6',
        'statement_date': '07/2026'}
_LETTER = {'student_verdict': 'ok',
           'fields': {'kind': 'community_letter', 'amount': 'RM900', **APPROVED_INFORMAL_FIELDS}}
_STR = {'fields': {'status': 'Lulus', 'year': '2026', 'source_type': 'semakan_status',
                   'recipient_name': '', 'recipient_nric': ''},
        'authenticity': {'status': 'genuine'}}


def _doc(app, doc_type, member='', vision_fields=None, **kw):
    return create_document(application=app, doc_type=doc_type, household_member=member,
                           storage_path=f'fake/{doc_type}/{member or "household"}/{app.id}',
                           vision_fields=vision_fields or {}, **kw)


def _case(stage='interviewing', ticks=(), declared=None, **kw):
    fields = dict(income_route='salary', income_working_members=list(ticks),
                  income_declared=dict(declared or {}),
                  father_name=FATHER, father_occupation='retired_pension',
                  mother_name=MOTHER, mother_occupation='homemaker',
                  other_family_members=[], siblings_in_school=0, siblings_in_tertiary=0)
    fields.update(kw)
    if stage == 'awaiting_qc':
        fields['outcome'] = 'recommend'
    return make_application(stage, student=make_student(name=STUDENT), **fields)


def _papers(app, scenario):
    if scenario == 'payslip_slot_statement':          # a pension statement in the payslip slot
        _doc(app, 'salary_slip', 'father', {'fields': dict(_SLIP)})
    elif scenario == 'epf':
        _doc(app, 'epf', 'father', {'fields': dict(_EPF)})
    elif scenario == 'amount_and_letter':
        _doc(app, 'income_support_doc', 'father', dict(_LETTER))
    elif scenario == 'household_str':
        _doc(app, 'str', '', dict(_STR), vision_run_at=timezone.now())


def _gate_codes(app):
    """What the cards hold her on before she submits, whatever stage the fixture row sits at: the gate is
    silent on a row that has submitted, so the stamp is cleared on this in-memory copy only."""
    row = ScholarshipApplication.objects.get(pk=app.pk)
    row.profile_completed_at = None
    return document_codes(row)


def _income_blockers(app):
    return [c for c in _gate_codes(app) if c.startswith('income_')]


def _reading(app):
    """Every answer the brief names, read the same way on both paths."""
    members = working_members(app)
    fact = verdict_engine._verdict_income(app)
    gaps, proof = _gap_sets(app)
    return {
        'working_members': members,
        'document_codes': _gate_codes(app),
        'salary_income_satisfied': salary_income_satisfied(app),
        'earner_monthly_income': earner_monthly_income(app, 'father'),
        'income_per_capita': income_per_capita(app, members),
        'verdict': (fact['status'], sorted(i['code'] for i in fact['unresolved'])),
        'check2': (sorted(gaps), sorted(proof)),
    }


class TestParityWithTheTickedLivePath(TestCase):
    """A worked-out case (ticks ignored) against a live case where the student ticked the
    father (derivation off, stored ticks read). Same papers, same answers."""

    SCENARIOS = (
        ('no_paper', None),
        ('payslip_slot_statement', None),
        ('epf', None),
        ('amount_and_letter', {'father': 900}),
        ('household_str', None),
    )

    def test_every_answer_matches(self):
        for scenario, declared in self.SCENARIOS:
            with self.subTest(scenario=scenario):
                worked = _case(ticks=[], declared=declared)
                live = _case(ticks=['father'], declared=declared)
                _papers(worked, scenario)
                _papers(live, scenario)
                self.assertTrue(derives(worked))
                self.assertEqual(working_members(worked), ['father'])
                got = _reading(worked)
                with derivation_off():
                    want = _reading(live)
                self.assertEqual(want['working_members'], ['father'])
                self.assertEqual(got, want)


class TestTheLiveCaseShape(TestCase):
    """Father retired, mother keeps house, a cash amount for the father and a read supporting
    letter tagged to him; no STR, no payslip, no EPF. Income is shown the third way."""

    def _check(self, app):
        self.assertEqual(working_members(app), ['father'])
        self.assertEqual(earner_monthly_income(app, 'father')[1], 'declared_evidenced')
        # The question is answered (no income_incomplete). The father's IC is not on file, so the card is red
        # for that paper alone (key doc: a missing must-have counts red); the old test left that gap out.
        self.assertEqual(_income_blockers(app), ['income_unverifiable'])

    def test_worked_out_and_after_the_stamp(self):
        app = _case('awaiting_qc', ticks=[], declared={'father': 900})
        _papers(app, 'amount_and_letter')
        self.assertTrue(derives(app))
        self._check(app)
        app.status = 'recommended'
        app.save(update_fields=['status'])
        row = ScholarshipApplication.objects.get(pk=app.pk)
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertFalse(derives(row))
        self.assertEqual(row.income_working_members, ['father'])
        self._check(row)


class TestWhoIsOnTheList(TestCase):
    def test_unable_with_an_allowance_is_an_earner_with_the_work_label(self):
        app = _case(father_occupation='unable_allowance')
        self.assertEqual(evidence_roles(app), ['father'])
        self.assertEqual(household_earners(app), [{'role': 'father', 'name': FATHER, 'kind': 'work'}])

    def test_retired_with_a_pension_carries_the_pension_label_only(self):
        app = _case()
        self.assertEqual(evidence_roles(app), ['father'])
        self.assertEqual(household_earners(app),
                         [{'role': 'father', 'name': FATHER, 'kind': 'pension'}])

    def test_the_other_non_earning_codes_stay_off(self):
        self.assertEqual(BENEFIT_OCC, {'retired', 'unable'})
        for code in sorted(NON_EARNING - BENEFIT_OCC):
            with self.subTest(code=code):
                app = _case(father_occupation=code)
                self.assertEqual(evidence_roles(app), [])

    def test_a_retired_sibling_with_a_pension_is_kept_when_a_sibling_studies(self):
        app = _case(father_occupation='homemaker', siblings_in_school=1,
                    other_family_members=[{'role': 'brother', 'occupation': 'retired_pension',
                                           'name': BROTHER}])
        self.assertEqual(evidence_roles(app), ['brother'])


class TestNoEarnerAndNoStr(TestCase):
    def test_both_parents_keep_house_and_cannot_submit(self):
        app = _case(father_occupation='homemaker')
        self.assertEqual(working_members(app), [])
        self.assertIn('income_incomplete', _gate_codes(app))


class TestTheFreeze(TestCase):
    def test_the_decision_stamps_the_retired_father_and_nothing_moves(self):
        app = _case('awaiting_qc', ticks=[])
        _papers(app, 'payslip_slot_statement')
        before = _reading(app)
        app.status = 'recommended'
        app.save(update_fields=['status'])
        row = ScholarshipApplication.objects.get(pk=app.pk)
        self.assertIsNotNone(row.earners_frozen_at)
        self.assertEqual(row.income_working_members, ['father'])
        self.assertEqual(_reading(row), before)
        row.father_occupation = 'homemaker'                  # a later roster edit moves nothing
        row.mother_occupation = 'clerk'
        row.save(update_fields=['father_occupation', 'mother_occupation'])
        row = ScholarshipApplication.objects.get(pk=app.pk)
        self.assertEqual(row.income_working_members, ['father'])
        self.assertEqual(working_members(row), ['father'])


class TestANewCaseWithAnUntickedRetiredParent(TestCase):
    """A NEW submitted case (owner ruling "old b", 8 Dec 2026: submitted on or after
    ``family_asks.FAMILY_TICKS_KEPT_BEFORE``, which the suite pins far in the past): the brother
    works and was ticked, the retired father on a pension was not and has no papers. Reading the
    ticks (``derivation_off``) gives the brother alone; the worked-out list adds the father. A plain
    retired father (no pension, job-list split of 9 Dec 2026) adds no one. An OLD case of this shape
    keeps the brother alone (``test_family_old_ticks_kept.py``)."""

    def _old(self, stage='profile_complete', brother_ic=True, declared=None,
             father='retired_pension'):
        app = _case(stage, ticks=['brother'], declared=declared, father_occupation=father,
                    other_family_members=[{'role': 'brother', 'occupation': 'factory',
                                           'name': BROTHER}])
        if brother_ic:
            _doc(app, 'parent_ic', 'brother', vision_name=BROTHER, vision_run_at=timezone.now())
        _doc(app, 'salary_slip', 'brother', {'fields': dict(_SLIP)})
        return app

    def _both(self, app, read):
        with derivation_off():
            before = read(app)
        return before, read(app)

    def test_the_list_grows_by_the_father(self):
        app = self._old()
        before, after = self._both(app, working_members)
        self.assertEqual((before, after), (['brother'], ['father', 'brother']))

    def test_a_plain_retired_father_without_a_pension_adds_no_one(self):
        app = self._old(father='retired')
        before, after = self._both(app, working_members)
        self.assertEqual((before, after), (['brother'], ['brother']))
        before, after = self._both(app, lambda a: set(_ticketable_unresolved(a)))
        self.assertNotIn('earner_ic_missing', after - before)

    def test_check2_raises_nothing_new_without_a_declared_amount(self):
        before, after = self._both(self._old(), lambda a: set().union(*_gap_sets(a)))
        self.assertEqual(after - before, set())

    def test_check2_with_a_declared_amount_raises_only_a_family_ask(self):
        before, after = self._both(self._old(declared={'father': 700}),
                                   lambda a: set().union(*_gap_sets(a)))
        self.assertEqual(after - before, {'declared_income_evidence_missing'})
        self.assertLessEqual(after - before, FAMILY_ASK_CODES)

    def test_the_verdict_newly_raises_the_fathers_ic_ticket(self):
        before, after = self._both(self._old(), lambda a: set(_ticketable_unresolved(a)))
        new = after - before
        self.assertEqual(new, {'earner_ic_missing'})
        self.assertTrue(new <= STUDENT_DOC_REQUEST_CODES)     # student-visible
        self.assertFalse(new & FAMILY_ASK_CODES)              # and not in the quiet set

    def test_the_income_verdict_and_the_household_figure_move(self):
        app = self._old()
        before, after = self._both(app, lambda a: (verdict_engine._verdict_income(a)['status'],
                                                   income_per_capita(a, working_members(a))[1]))
        self.assertEqual(after, ('gap', False))
        self.assertNotEqual(before[0], 'gap')
        self.assertTrue(before[1])

    def test_a_submitted_case_reads_as_complete_as_before_and_is_not_sent_back(self):
        app = complete_salary_case(timezone.now(), father='retired_pension')   # S4: no restore
        self.assertEqual(evidence_roles(app), ['father', 'brother'])
        before, after = self._both(app, services.application_completeness)
        self.assertEqual(after, before)
        self.assertTrue(after['complete'], after)
        self.assertFalse(revert_if_profile_incomplete(app))
        self.assertEqual(ScholarshipApplication.objects.get(pk=app.pk).status, 'profile_complete')

    def test_an_unsubmitted_case_gains_no_blocker_while_the_brother_is_complete(self):
        before, after = self._both(self._old('shortlisted'), lambda a: set(_gate_codes(a)))
        self.assertEqual(after, before)

    def test_an_unsubmitted_case_with_no_complete_earner_is_asked_for_the_father(self):
        before, after = self._both(self._old('shortlisted', brother_ic=False),
                                   lambda a: set(_gate_codes(a)))
        # Changed by Sprint 3 (key doc: before submit the Income card takes the BEST single earner, either/or):
        # the father is no longer asked for beside a brother, so the card is red for both lists, with no new code.
        self.assertEqual(after - before, set())
        self.assertIn('income_unverifiable', after)
