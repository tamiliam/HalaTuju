"""Request #90 P2f2b-2: ``card_chips_income.income_card_input``, the Income card's routes for
``card_points_income.income_card_score`` (key document v1.2, halatuju_api/docs/card-points-system.html,
"Income"). Live since Sprint 3 (tests/test_req90_p2f2c_income_switch.py reads it through the verdict).

Proofs, synthetic data only: the route shapes (STR, formal, informal, missing papers, the Relationship
track per earner), real route-3 colours on the earner's IC (green or red against the support letter, never
grey 'not compared'), the better of payslip or EPF, over the B40 line = Rule not met (and the owner's q2a
ruling: a good STR still wins), and the Within limit line is the live salary verdict's line.
"""
from unittest import mock

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from apps.scholarship import card_chips, card_chips_income, card_points_income as P
from apps.scholarship.fact_bands import CERTAIN, RULE_NOT_MET, UNVERIFIABLE
from apps.scholarship.models import ApplicantDocument
from apps.scholarship.tests.factories import make_application, make_cohort, make_student

FATHER = 'RAMAN A/L SIVA'
FATHER_NRIC = '000101-14-1111'
G, A, R, N = 'verified', 'partial', 'not', 'unknown'
# household_income_line and income_headroom both read the cohort's lines lazily from criteria_read.
_CEILINGS = lambda **kw: mock.patch('apps.scholarship.criteria_read.income_ceilings', **kw)  # noqa: E731


def _doc(app, doc_type, member='father', **kw):
    kw.setdefault('vision_run_at', timezone.now())
    return ApplicantDocument.objects.create(application=app, doc_type=doc_type, household_member=member,
                                            storage_path=f'{app.id}/{doc_type}/{member}', **kw)


def _parent_ic(app, member='father', name=FATHER, nric=FATHER_NRIC):
    return _doc(app, 'parent_ic', member, vision_name=name, vision_nric=nric)


def _letter(app, member='father', name=FATHER, nric=FATHER_NRIC):
    return _doc(app, 'income_support_doc', member, vision_fields={
        'fields': {'name': name, 'nric': nric, 'amount': 'RM900', 'issuer': 'JKKK KAMPUNG CONTOH',
                   'kind': 'community_letter'}, 'warnings': [], 'student_verdict': 'ok', 'error': ''})


def _app(route='salary', occupation='hawker', members=('father',), **kw):
    s = make_student(name='ANIS A/P RAMAN', nric='030303-14-0211')
    return make_application('shortlisted', student=s, income_route=route, income_earner='father',
                            father_occupation=occupation, income_working_members=list(members), **kw)


def _tracks(route):
    return [e.get('track') if 'any_of' not in e else 'any_of' for e in route['entries']]


def _rows(entry):
    return {r[0]: (r[1], r[2]) for r in entry['rows']}


class RouteShapeTests(TestCase):
    def test_informal_earner_route_3(self):
        app = _app()
        _parent_ic(app)
        _letter(app)
        routes = card_chips_income.income_card_input(app)
        self.assertEqual([r['kind'] for r in routes], ['salary'])
        self.assertEqual(_tracks(routes[0]), ['support_doc', 'parent_ic', 'name_link', 'within_limit'])
        self.assertIn('over_limit', routes[0])

    def test_a_tagged_str_adds_the_str_route(self):
        app = _app(route='str')
        _parent_ic(app)
        _doc(app, 'str', vision_fields={'fields': {'recipient_name': FATHER, 'recipient_nric': FATHER_NRIC}})
        routes = card_chips_income.income_card_input(app)
        self.assertEqual(routes[0]['kind'], 'str')
        self.assertEqual(_tracks(routes[0]), ['str', 'parent_ic', 'name_link'])

    def test_no_str_document_no_str_route(self):
        app = _app()
        self.assertNotIn('str', [r['kind'] for r in card_chips_income.income_card_input(app)])

    def test_nothing_uploaded_is_missing_and_never_certain(self):
        app = _app(occupation='clerk')
        route = card_chips_income.income_card_input(app)[0]
        self.assertEqual([e.get('missing') for e in route['entries'][:3]], [True, True, True])
        self.assertEqual([e['track'] for e in route['entries'][:3]], ['income_proof', 'parent_ic', 'relationship'])
        self.assertEqual(P.income_card_score([route])['band'], UNVERIFIABLE)

    def test_formal_earner_hands_in_both_payslip_and_epf(self):
        app = _app(occupation='clerk')
        _doc(app, 'salary_slip')
        _doc(app, 'epf')
        proof = card_chips_income.income_card_input(app)[0]['entries'][0]
        self.assertEqual([e['track'] for e in proof['any_of']], ['income_proof', 'income_proof'])

    def test_a_brother_takes_the_sibling_link(self):
        app = _app(members=('brother',), other_family_members=[{'role': 'brother', 'occupation': 'hawker'}],
                   profile_completed_at=timezone.now())            # after submit: one household route
        _parent_ic(app, member='brother', name='KUMAR A/L RAMAN', nric='000101-14-3333')
        route = card_chips_income.income_card_input(app)[0]        # the roster adds the father: two earners
        self.assertEqual(_tracks(route), ['support_doc', 'parent_ic', 'relationship',
                                          'support_doc', 'parent_ic', 'sibling_link', 'within_limit'])
        self.assertEqual(_rows(route['entries'][5])['relationship'], (G, 'match'))

    def test_the_adapter_needs_no_card_points_income(self):
        import ast
        import inspect
        tree = ast.parse(inspect.getsource(card_chips))
        names = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertNotIn('card_points_income', names | {m for m in mods if m})


class Route3ColoursTests(TestCase):
    """The earner's IC against the support letter: real colours, never grey 'not compared'."""

    def _ic_rows(self, **letter):
        app = _app()
        _parent_ic(app)
        _letter(app, **letter)
        return _rows(card_chips_income.income_card_input(app)[0]['entries'][1])

    def test_a_matching_letter_is_green(self):
        rows = self._ic_rows()
        self.assertEqual((rows['name'][0], rows['ic_no'][0]), (G, G))

    def test_another_persons_number_is_red(self):
        rows = self._ic_rows(nric='000101-10-2222')
        self.assertEqual(rows['ic_no'][0], R)
        self.assertNotIn('not_compared', {r[1] for r in rows.values()})

    def test_no_letter_stays_not_compared(self):
        app = _app()
        _parent_ic(app)
        route = card_chips_income.income_card_input(app)[0]
        self.assertTrue(route['entries'][0]['missing'])
        self.assertEqual(_rows(route['entries'][1])['name'], (N, 'not_compared'))


class WithinLimitTests(TestCase):
    def test_over_the_line_is_rule_not_met(self):
        app = _app()
        _parent_ic(app)
        _letter(app)
        with mock.patch('apps.scholarship.income_engine.earner_monthly_income', return_value=(9000.0, 'salary')), \
                mock.patch('apps.scholarship.income_engine.amounts.household_income_line', return_value=5860):
            routes = card_chips_income.income_card_input(app)
        self.assertTrue(routes[0]['over_limit'])
        self.assertEqual(routes[0]['entries'][-1]['rows'][0][:3], ('withinLimit', R, 'over_limit'))
        self.assertEqual(P.income_card_score(routes)['band'], RULE_NOT_MET)

    def test_under_the_line_is_green(self):
        app = _app()
        with mock.patch('apps.scholarship.income_engine.earner_monthly_income', return_value=(900.0, 'salary')), \
                mock.patch('apps.scholarship.income_engine.amounts.household_income_line', return_value=5860):
            route = card_chips_income.income_card_input(app)[0]
        self.assertFalse(route['over_limit'])
        self.assertEqual(route['entries'][-1]['rows'][0][:3], ('withinLimit', G, 'ok'))

    def test_an_amount_not_read_is_red_never_green(self):
        app = _app()
        with mock.patch('apps.scholarship.income_engine.earner_monthly_income', return_value=(None, 'unknown')), \
                mock.patch('apps.scholarship.income_engine.amounts.household_income_line', return_value=5860):
            route = card_chips_income.income_card_input(app)[0]
        self.assertEqual(route['entries'][-1]['rows'][0][:3], ('withinLimit', R, 'unreadable'))

    def test_the_line_is_the_salary_verdicts_line(self):
        """``household_income_line`` is the ceiling ``income_headroom`` grades against: one ringgit over it
        is 'over', on it is not."""
        from apps.scholarship.income_engine import amounts
        app = _app()
        app.profile.household_size = size = 4
        for ceilings in ((5860, 1584, 'any'), (1000, 1584, 'any'), (5860, 1584, 'all'), (None, 1584, 'any'),
                         (5860, None, 'any')):
            with self.subTest(ceilings=ceilings), _CEILINGS(return_value=ceilings):
                line = amounts.household_income_line(app)
                self.assertIsNotNone(line)
                for gross, over in ((line + 1, True), (line, False)):
                    with mock.patch.object(amounts, 'income_per_capita', return_value=(gross / size, True)):
                        self.assertEqual(amounts.income_headroom(app, ['father'])[0] == 'over', over)

    def test_no_line_or_no_household_size_no_line(self):
        from apps.scholarship.income_engine import amounts
        app = _app()
        app.profile.household_size = 4
        with _CEILINGS(return_value=(None, None, None)):
            self.assertIsNone(amounts.household_income_line(app))
        with _CEILINGS(return_value=(5860, 1584, 'any')):
            self.assertEqual(amounts.household_income_line(app), max(5860, 1584 * app.profile.household_size))
            app.profile.household_size = None
            self.assertIsNone(amounts.household_income_line(app))


class BetterOfPayslipOrEpfTests(SimpleTestCase):
    """The card points take the cheaper of the payslip and the EPF statement (``any_of``), never a sum."""

    def _proof(self, **chips):
        return {'track': 'income_proof', 'missing': False,
                'rows': [(k, s, '', False) for k, s in dict({'type': G, 'date': G}, **chips).items()]}

    def test_the_cheaper_one_counts(self):
        old_slip, fresh_epf = self._proof(date=R), self._proof()
        entry = {'any_of': [old_slip, fresh_epf]}
        self.assertIs(P.chosen_entry(entry), fresh_epf)
        self.assertEqual(P.route_score({'kind': 'salary', 'entries': [entry]})['points'], 0)

    def test_one_alone_is_used(self):
        slip = self._proof(date=A)
        self.assertEqual(P.route_score({'kind': 'salary', 'entries': [{'any_of': [slip]}]})['points'], 1)

    def test_q2a_a_good_str_beats_payslips_over_the_line(self):
        ok = [(k, G, '', False) for k in ('type', 'status', 'current')]
        str_route = {'kind': 'str', 'entries': [{'track': 'str', 'rows': ok, 'missing': False}]}
        salary = {'kind': 'salary', 'entries': [{'any_of': [self._proof()]}], 'over_limit': True}
        score = P.income_card_score([salary, str_route])
        self.assertEqual((score['route'], score['band']), ('str', CERTAIN))
