"""TD-1083: a figure stored as a number (not text) must not crash the check the case page serves. A
number and the matching numeric string give the same check and the same chips. All values are invented."""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import academic_engine
from apps.scholarship import doc_chips as O
from apps.scholarship.income_engine import doc_checks, identity_checks as ic, utilities
from apps.scholarship.stored_figure import figure_text


def _doc(doc_type, application=None, verdict='ok', **fields):
    return SimpleNamespace(doc_type=doc_type, application=application or object(),
                           vision_fields={'student_verdict': verdict, 'fields': fields})


def _proof_check(doc_type, **fields):
    with mock.patch.object(ic, '_proof_member', return_value='father'), \
            mock.patch.object(ic, '_member_ic_doc', return_value=None), \
            mock.patch.object(ic, 'chain_verified_earner', return_value=False), \
            mock.patch('apps.scholarship.income_declaration.approval_missing', return_value=[]):
        return ic.student_income_proof_check(_doc(doc_type, **fields))


def _utility_check(**fields):
    with mock.patch.object(utilities, '_reconciled_holder_name', side_effect=lambda app, n: n), \
            mock.patch.object(utilities, 'utility_reasonable',
                              return_value={'status': 'unknown', 'detail': ''}), \
            mock.patch.object(utilities, '_utility_name_unrelated', return_value=False):
        return utilities.utility_check(_doc('water_bill', **fields))


def _semester_check(**fields):
    app = SimpleNamespace(profile=SimpleNamespace(name='ANIS A/P RAMU', nric='050101-10-1234'))
    return academic_engine.semester_check(_doc('semester_result', application=app, **fields))


class FigureTextTests(SimpleTestCase):
    def test_text_is_trimmed(self):
        self.assertEqual(figure_text('  RM1,800.00 '), 'RM1,800.00')

    def test_a_number_becomes_text(self):
        self.assertEqual(figure_text(1800), '1800')
        self.assertEqual(figure_text(3.45), '3.45')

    def test_nothing_worth_showing_is_blank(self):
        for v in (None, '', '   ', 0, 0.0, True, False, float('nan'), float('inf'), [], ['1'], {}):
            self.assertEqual(figure_text(v), '', repr(v))


class NumberMatchesTextTests(SimpleTestCase):
    """Each builder the case serializer calls: a number gives what the same figure as text gives."""

    def _same_proof(self, doc_type, number, text):
        n, t = _proof_check(doc_type, **number), _proof_check(doc_type, **text)
        self.assertEqual(n, t)
        for chk in (n, t):
            chk['name_status'] = 'match'
        payload = {'id': 1, 'doc_type': doc_type}
        self.assertEqual(O.chips_for(dict(payload, income_proof_check=n)),
                         O.chips_for(dict(payload, income_proof_check=t)))
        return {p['key']: p['value'] for p in n['points']}

    def test_salary_amount_and_period(self):
        pts = self._same_proof('salary_slip', {'gross_income': 1800, 'period': 202503},
                               {'gross_income': '1800', 'period': '202503'})
        self.assertEqual(pts, {'amount': '1800', 'period': '202503'})

    def test_epf_contribution_months_and_year(self):
        pts = self._same_proof('epf', {'avg_monthly_contribution': 198.5, 'months_counted': 6, 'year': 2025},
                               {'avg_monthly_contribution': '198.5', 'months_counted': '6', 'year': '2025'})
        self.assertEqual(pts, {'avgContribution': '198.5', 'monthsAveraged': '6', 'statementDate': '2025'})

    def test_utility_bill_and_arrears(self):
        n, t = _utility_check(amount=85.4, unpaid_balance=120), _utility_check(amount='85.4', unpaid_balance='120')
        self.assertEqual(n, t)
        self.assertEqual((n['monthly_bill'], n['unpaid_balance']), ('85.4', '120'))
        payload = {'id': 1, 'doc_type': 'water_bill'}
        self.assertEqual(O.chips_for(dict(payload, utility_check=n)), O.chips_for(dict(payload, utility_check=t)))

    def test_support_amount(self):
        n = doc_checks.student_income_support_check(_doc('income_support_doc', amount=1500))
        t = doc_checks.student_income_support_check(_doc('income_support_doc', amount='1500'))
        self.assertEqual(n, t)
        self.assertEqual(n['amount'], '1500')
        payload = {'id': 1, 'doc_type': 'income_support_doc'}
        self.assertEqual(O.chips_for(dict(payload, support_doc_check=n)),
                         O.chips_for(dict(payload, support_doc_check=t)))

    def test_semester_cgpa(self):
        n, t = _semester_check(cgpa=3.45), _semester_check(cgpa='3.45')
        self.assertEqual(n, t)
        self.assertEqual(n['cgpa'], '3.45')
        payload = {'id': 1, 'doc_type': 'semester_result',
                   'vision_fields': {'student_verdict': 'ok', 'fields': {'cgpa': '3.45'}}}
        self.assertEqual(O.chips_for(dict(payload, semester_check=n)), O.chips_for(dict(payload, semester_check=t)))

    def test_zero_stays_blank_as_before(self):
        self.assertEqual(_utility_check(amount=0)['monthly_bill'], '')
        self.assertEqual(_semester_check(cgpa=0)['cgpa'], '')
