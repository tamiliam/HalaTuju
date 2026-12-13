"""Request #90 P2f2c: the Income band is the card points' band (key document v1.2,
halatuju_api/docs/card-points-system.html, "Income"), read off the served verdict (``build_verdict``).

Synthetic people only. Proofs: a full clean STR set and a full clean salary set reach Certain; the route
rules (STR fine beats payslips over the line, STR red + over the line = Rule not met, no route = Can't
verify); Waiting; the four adapter faults found at the switch; the genuineness reason line.
"""
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from apps.scholarship.fact_bands import CERTAIN, PROBABLE, RULE_NOT_MET, UNVERIFIABLE
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import APPROVED_INFORMAL_FIELDS, make_application, make_student
from apps.scholarship.verdict_engine import build_verdict

FATHER, FATHER_NRIC = 'RAMAN A/L SIVA', '000101-14-1111'
STRANGER, STRANGER_NRIC = 'GOPAL A/L MUTHU', '000101-08-5555'
BROTHER, BROTHER_NRIC = 'KUMAR A/L RAMAN', '000101-14-3333'
MOTHER, MOTHER_NRIC = 'KAMALA A/P GOPAL', '000101-14-4444'
LINE = 6336                                            # max(5860, 1584 x 4 people)


class IncomeSwitchBase(TestCase):
    def setUp(self):
        patcher = mock.patch('apps.scholarship.criteria_read.income_ceilings', return_value=(5860, 1584, 'any'))
        patcher.start()
        self.addCleanup(patcher.stop)

    def app(self, route='salary', earner='father', members=('father',), occupation='factory_worker'):
        student = make_student(name='ANIS A/P RAMAN', nric='030303-14-0211', household_size=4)
        return make_application('shortlisted', student=student, income_route=route, income_earner=earner,
                                father_occupation=occupation, income_working_members=list(members))

    def submitted(self, app):
        app.profile_completed_at = timezone.now()
        app.save()
        return app

    def doc(self, app, doc_type, member='father', fields=None, **kw):
        kw.setdefault('vision_run_at', timezone.now())
        if fields is not None:
            kw['vision_fields'] = dict({'fields': fields, 'warnings': [], 'student_verdict': 'ok', 'error': ''},
                                       **kw.pop('more', {}))
        return ApplicantDocument.objects.create(application=app, doc_type=doc_type, household_member=member,
                                                storage_path=f'{app.id}/{doc_type}/{member}', **kw)

    def ic(self, app, member='father', name=FATHER, nric=FATHER_NRIC):
        return self.doc(app, 'parent_ic', member, vision_name=name, vision_nric=nric)

    def str_(self, app, member='father', name=FATHER, nric=FATHER_NRIC, status='Lulus', **kw):
        return self.doc(app, 'str', member, {'recipient_name': name, 'recipient_nric': nric, 'status': status,
                                             'year': str(timezone.localdate().year)}, **kw)

    def slip(self, app, member='father', name=FATHER, nric=FATHER_NRIC, gross='RM2,000', years_ago=0, **kw):
        today = timezone.localdate()
        return self.doc(app, 'salary_slip', member, {
            'name': name, 'nric': nric, 'gross_income': gross,
            'period': today.replace(day=1, year=today.year - years_ago).strftime('%B %Y')}, **kw)

    def letter(self, app, name=FATHER, nric=FATHER_NRIC):
        return self.doc(app, 'income_support_doc', 'father', {
            'name': name, 'nric': nric, 'amount': 'RM900', **APPROVED_INFORMAL_FIELDS})

    def fact(self, app):
        return next(f for f in build_verdict(app) if f['fact'] == 'income')

    def codes(self, fact):
        return [i['code'] for i in fact['unresolved']]

    def assertCard(self, app, band, points=None):
        fact = self.fact(app)
        self.assertEqual(fact['band'], band, fact)
        if points is not None:
            self.assertEqual(fact['points'], points, fact)
        return fact


class CleanSetTests(IncomeSwitchBase):
    def test_a_full_clean_str_set_is_certain(self):
        app = self.app(route='str')
        self.ic(app)
        self.str_(app)
        self.assertEqual(self.assertCard(app, CERTAIN, 0)['status'], 'verified')

    def test_a_full_clean_salary_set_is_certain(self):
        app = self.app()
        self.ic(app)
        self.slip(app)
        self.assertEqual(self.assertCard(app, CERTAIN, 0)['status'], 'verified')


class RouteRuleTests(IncomeSwitchBase):
    def test_a_good_str_beats_payslips_over_the_line(self):
        """Principle 7 and the owner's ruling q2a: the stronger route wins, and the disqualifier is gone."""
        app = self.app()
        self.ic(app)
        self.str_(app)
        self.slip(app, gross='RM9,000')
        self.assertNotIn('income_above_b40_line', self.codes(self.assertCard(app, CERTAIN, 0)))

    def test_a_red_str_and_payslips_over_the_line_is_rule_not_met(self):
        """Key document line 93."""
        app = self.app(route='str')
        self.ic(app)
        self.str_(app, status='Ditolak')
        self.slip(app, gross='RM9,000')
        fact = self.assertCard(app, RULE_NOT_MET)
        self.assertEqual(self.codes(fact)[0], 'income_above_b40_line')
        self.assertEqual(fact['unresolved'][0]['params'], {'amount': 2250.0, 'ceiling': LINE / 4})

    def test_over_the_line_with_one_amount_unread_is_rule_not_met(self):
        """What was read is over the line already; the unread amount can only add to it. After submit: before it, the
        card follows one earner (test_req90_check1_one_earner)."""
        app = self.submitted(self.app(members=('father', 'brother'), occupation=''))
        self.ic(app)
        self.slip(app, gross='RM9,000')
        self.ic(app, 'brother', BROTHER, BROTHER_NRIC)
        self.slip(app, 'brother', BROTHER, BROTHER_NRIC, gross='')
        self.assertEqual(self.codes(self.assertCard(app, RULE_NOT_MET))[0], 'income_above_b40_line')

    def test_under_the_line_with_one_amount_unread_is_not_rule_not_met(self):
        app = self.submitted(self.app(members=('father', 'brother'), occupation=''))
        self.ic(app)
        self.slip(app)
        self.ic(app, 'brother', BROTHER, BROTHER_NRIC)
        self.slip(app, 'brother', BROTHER, BROTHER_NRIC, gross='')
        self.assertNotIn('income_above_b40_line', self.codes(self.assertCard(app, UNVERIFIABLE)))

    def test_a_document_still_being_read_is_waiting_never_verified(self):
        app = self.app(route='str')
        self.ic(app)
        self.str_(app, more={'student_verdict': '', 'error': 'service_unavailable', 'fields': {}})
        fact = self.fact(app)
        self.assertTrue(fact['waiting'], fact)
        self.assertNotEqual(fact['status'], 'verified')


class NoRouteTests(IncomeSwitchBase):
    """Lead ruling 2026-12-12 (approved mock v2, Case 1): not answered yet = Can't verify, with its reason."""

    def test_no_route_is_cant_verify_and_says_why(self):
        for route in ('', 'salary'):
            with self.subTest(route=route):
                fact = self.assertCard(self.app(route=route, earner='', members=(), occupation=''), UNVERIFIABLE, 6)
                self.assertEqual((fact['status'], fact['waiting']), ('gap', False))
                self.assertEqual(self.codes(fact), ['income_earner_undeclared'])

    def test_str_chosen_and_nothing_uploaded_is_cant_verify(self):
        fact = self.assertCard(self.app(route='str', members=(), occupation=''), UNVERIFIABLE, 6)
        self.assertEqual(fact['status'], 'gap')
        self.assertTrue(self.codes(fact))


    def test_no_route_chosen_and_the_papers_on_file_decide(self):
        """Owner ruling: the documents decide the route. The card says nothing about a step not walked."""
        slip, letter = self.app(route='', earner='', members=()), self.app(route='', earner='', members=())
        for app, paper in ((slip, self.slip), (letter, self.str_)):
            with self.subTest(paper=paper.__name__):
                self.ic(app)
                paper(app)
                fact = self.assertCard(app, CERTAIN, 0)
                self.assertEqual((fact['status'], self.codes(fact)), ('verified', []))

    def test_no_route_chosen_and_a_bad_paper_is_banded_by_that_paper(self):
        app = self.app(route='', earner='', members=())
        self.ic(app)
        self.slip(app, years_ago=2)
        self.assertNotIn('income_earner_undeclared', self.codes(self.assertCard(app, PROBABLE, 3)))

    def test_no_route_chosen_and_no_income_paper_is_cant_verify(self):
        """The earner's IC alone proves no income: nothing to score."""
        app = self.app(route='', earner='', members=(), occupation='')
        self.ic(app)
        self.assertEqual(self.codes(self.assertCard(app, UNVERIFIABLE)), ['income_earner_undeclared'])

    def test_no_route_chosen_and_an_str_of_nobody_on_file_still_asks_whose(self):
        app = self.app(route='', earner='', members=(), occupation='')
        self.str_(app, member='')
        self.assertIn('income_earner_undeclared', self.codes(self.assertCard(app, UNVERIFIABLE)))


class InformalIncomeCapTests(IncomeSwitchBase):
    """Owner ruling #374 (``income_declaration``): a declared amount is never Certain. Confirmed
    for the card points on 2026-12-12 (key document v1.3, Route 3)."""

    def on_a_letter(self, **kw):
        app = self.app(occupation='hawker', **kw)
        app.income_declared = {'father': 900}
        app.save()
        self.ic(app)
        self.letter(app)
        return app

    def test_a_clean_support_letter_is_probable_and_says_why(self):
        from apps.scholarship.card_notes import card_notes
        app = self.on_a_letter()
        fact = self.assertCard(app, PROBABLE, 0)
        reason = {'code': 'income_declared_probable', 'params': {'members': ['father']}}
        self.assertEqual((fact['status'], fact['unresolved']), ('review', [reason]))
        note = next(n for n in card_notes(app, with_income=True) if n['card'] == 'income')
        self.assertEqual((note['held'], note['found'], note['needed']), ([reason], [], []))

    def test_a_clean_str_does_not_need_the_informal_amount(self):
        """Key document line 604."""
        app = self.on_a_letter()
        self.str_(app)
        fact = self.assertCard(app, CERTAIN, 0)
        self.assertNotIn('income_declared_probable', self.codes(fact))

    def test_a_certain_str_with_one_point_beats_the_held_letter(self):
        app = self.on_a_letter()
        self.str_(app)
        with mock.patch('apps.scholarship.doc_chips_income.v11_str_rows',
                        return_value=[('type', 'verified', '', False), ('current', 'partial', 'last_year', False)]):
            self.assertCard(app, CERTAIN, 1)

    def test_a_formal_payslip_does_not_need_the_informal_letter(self):
        app = self.on_a_letter()
        self.slip(app)
        self.assertCard(app, CERTAIN, 0)

    def test_an_old_payslip_and_a_letter_rest_on_the_letter(self):
        app = self.on_a_letter()
        self.slip(app, years_ago=2)
        self.assertCard(app, PROBABLE, 0)

    def test_the_cap_never_lifts_a_worse_card(self):
        app = self.app(occupation='hawker')
        self.ic(app)
        self.doc(app, 'income_support_doc', 'father', {'name': FATHER, 'nric': FATHER_NRIC, 'amount': 'RM900',
                                                       'has_signature': 'no', 'has_stamp': 'no'})
        fact = self.assertCard(app, UNVERIFIABLE)
        self.assertNotIn('income_declared_probable', self.codes(fact))


class StrNumberOfAnotherParentTests(IncomeSwitchBase):
    def test_an_str_naming_one_parent_with_the_others_number_is_probable(self):
        """The #45 household, with no special rule (key document, "What changes from today": the points replace it): the name
        matches, the number does not (IC No red, 3 x 1); or the number does and the name does not."""
        for printed in ({'nric': '000101-14-2222'}, {'name': 'DEVI A/P MUTHU'}):
            with self.subTest(printed=printed):
                app = self.app(route='str')
                self.ic(app)
                self.ic(app, 'mother', 'DEVI A/P MUTHU', '000101-14-2222')
                self.str_(app, **printed)
                self.assertCard(app, PROBABLE, 3)


class AdapterFaultTests(IncomeSwitchBase):
    """Regressions: what the switch would have put live."""

    def test_a_strangers_str_never_counts(self):
        """Salary tapped: the IC is read against the STR, not left 'nothing to compare' (0 points)."""
        app = self.app()
        self.ic(app)
        self.str_(app, name=STRANGER, nric=STRANGER_NRIC)
        self.assertCard(app, UNVERIFIABLE, 6)

    def test_str_tapped_and_a_clean_payslip_is_certain(self):
        app = self.app(route='str')
        self.ic(app)
        self.slip(app)
        self.assertCard(app, CERTAIN, 0)

    def test_an_epf_in_another_name_cannot_borrow_the_payslips_match(self):
        """An old payslip that matches the IC (3) and a fresh EPF that does not (6): never Certain."""
        app = self.app()
        self.ic(app)
        self.slip(app, years_ago=2)
        today = timezone.localdate()
        self.doc(app, 'epf', 'father', {'name': STRANGER, 'nric': STRANGER_NRIC,
                                        'monthly_contribution': 'RM480', 'statement_date': today.isoformat()})
        self.assertCard(app, PROBABLE, 3)

    def test_the_papers_decide_formal_or_informal_not_the_occupation(self):
        hawker = self.app(occupation='hawker')
        self.ic(hawker)
        self.slip(hawker)
        self.assertCard(hawker, CERTAIN, 0)
        unsaid = self.app(occupation='')
        self.ic(unsaid)
        unsaid.income_declared = {'father': 900}
        unsaid.save()
        self.letter(unsaid)
        self.assertCard(unsaid, PROBABLE, 0)                # 0 points; held by the informal-income cap

    def test_an_untagged_str_finds_its_holder(self):
        app = self.app(earner='', members=())
        self.ic(app)
        self.str_(app, member='')
        self.assertCard(app, CERTAIN, 0)


class FalseCertainTests(IncomeSwitchBase):
    """Sets that scored 0 although a proof in them proves nothing."""

    def one_name_student(self):
        app = self.app()
        app.profile.name = 'AH HOCK'
        app.profile.save()
        self.slip(app, name='TAN AH KOW')
        self.ic(app, name='TAN AH KOW')
        return app

    def test_a_father_whose_name_link_cannot_be_judged_needs_a_paper(self):
        """Key document, Relationship: with no birth certificate the father's name must sit inside the
        student's. A name that carries no father's name proves nothing: after submit no link, red, 3 x 2.
        Before submit it costs nothing (owner ruling W1, 2026-12-13)."""
        app = self.one_name_student()
        self.assertCard(app, CERTAIN, 0)
        self.assertCard(self.submitted(app), UNVERIFIABLE, 6)

    def test_a_brothers_unjudged_link_still_costs_nothing(self):
        app = self.app(earner='brother', members=('brother',), occupation='')
        self.ic(app, 'brother', 'AH SENG', BROTHER_NRIC)
        self.slip(app, 'brother', 'AH SENG', BROTHER_NRIC)
        self.assertCard(app, CERTAIN, 0)

    def informal(self, app, seen, **fields):
        self.ic(app)
        slip = self.slip(app, more={'authenticity': {'status': 'suspect', 'probability': 0.5, 'doc_seen': seen}})
        slip.vision_fields['fields'].update(fields)
        slip.save()
        return app

    def test_an_informal_payslip_with_no_approver_is_red(self):
        """Key document, Route 3 Type: no stamp or signature = red, 3 x 2."""
        for seen in ('informal', 'declaration'):
            app = self.informal(self.app(), seen, issuer_header='', approver_name='', approver_title='',
                                has_stamp_or_signature='no')
            self.assertCard(app, UNVERIFIABLE, 6)

    def test_an_informal_payslip_not_checked_for_an_approver_is_never_certain(self):
        self.assertCard(self.informal(self.app(), 'declaration'), PROBABLE)

    def test_an_approved_informal_payslip_costs_nothing_and_is_never_certain(self):
        app = self.informal(self.app(), 'informal', **APPROVED_INFORMAL_FIELDS)
        self.assertEqual(self.codes(self.assertCard(app, PROBABLE, 0)), ['income_declared_probable'])

    def test_a_payslip_flagged_as_possibly_fake_costs_its_type(self):
        self.assertCard(self.informal(self.app(), 'private'), PROBABLE, 2)


class GenuinenessLineTests(IncomeSwitchBase):
    """The ``document_not_genuine`` reason line stays on the Income fact (lead ruling 2026-12-12)."""
    SUSPECT = {'authenticity': {'status': 'suspect'}}

    def test_a_suspect_str_keeps_its_line_and_costs_its_points(self):
        for route in ('str', 'salary'):
            with self.subTest(route=route):
                app = self.app(route=route)
                self.ic(app)
                self.str_(app, more=self.SUSPECT)
                fact = self.assertCard(app, PROBABLE, 2)
                self.assertEqual(self.codes(fact).count('document_not_genuine'), 1)

    def test_a_suspect_birth_certificate_costs_its_type(self):
        app = self.app(route='str', earner='mother', members=('mother',))
        self.ic(app, 'mother', MOTHER, MOTHER_NRIC)
        self.str_(app, 'mother', MOTHER, MOTHER_NRIC)
        fields = {'bc_child_name': 'ANIS A/P RAMAN', 'bc_child_nric': '030303-14-0211',
                  'bc_mother_name': MOTHER, 'bc_mother_nric': MOTHER_NRIC}
        paper = self.doc(app, 'birth_certificate', '', fields, more={'authenticity': {'status': 'genuine'}})
        self.assertCard(app, CERTAIN, 0)
        paper.delete()
        self.doc(app, 'birth_certificate', '', fields, more=self.SUSPECT)
        self.assertCard(app, PROBABLE, 2)

    def test_no_line_when_the_card_stands_on_the_payslip(self):
        app = self.app()
        self.ic(app)
        self.slip(app)
        self.str_(app, status='Ditolak', more=self.SUSPECT)
        self.assertNotIn('document_not_genuine', self.codes(self.assertCard(app, CERTAIN, 0)))
