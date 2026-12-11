"""TD-EPF-DISPLAY: EPF statements read BEFORE parser 1.3.0 keep a leading colon on the statement date and
a bare 'RM' as the balance in their stored fields. They are cleaned on the way OUT (display only); the
stored data, the parser verdicts and the engine's freshness read are unchanged. All values are invented."""
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase

from apps.scholarship import doc_chips as O
from apps.scholarship.doc_parse_epf import epf_shown_balance, epf_shown_date
from apps.scholarship.income_engine import identity_checks as ic
from apps.scholarship.income_engine.freshness import _income_doc_recency


def _epf_doc(**fields):
    return SimpleNamespace(doc_type='epf', application=object(), vision_fields={'fields': fields})


def _check(doc=None, **fields):
    doc = doc or _epf_doc(**fields)
    with mock.patch.object(ic, '_proof_member', return_value='father'), \
            mock.patch.object(ic, '_member_ic_doc', return_value=None), \
            mock.patch.object(ic, 'chain_verified_earner', return_value=False), \
            mock.patch('apps.scholarship.income_declaration.approval_missing', return_value=[]):
        return ic.student_income_proof_check(doc)


def _points(check):
    return {p['key']: p['value'] for p in check['points']}


class HelperTests(SimpleTestCase):
    def test_date(self):
        self.assertEqual(epf_shown_date(': 12/03/2025'), '12/03/2025')
        self.assertEqual(epf_shown_date(':'), '')
        self.assertEqual(epf_shown_date('12/03/2025'), '12/03/2025')
        self.assertEqual(epf_shown_date(None), '')

    def test_balance(self):
        for bare in ('RM', 'RM ', '-', '', None):
            self.assertEqual(epf_shown_balance(bare), '')
        self.assertEqual(epf_shown_balance('RM 12,345.67'), 'RM 12,345.67')
        self.assertEqual(epf_shown_balance('RM0.00'), 'RM0.00')


class ServedPointsTests(SimpleTestCase):
    """The one serving path: the income-proof check the officer chips, student chips and cockpit all read."""

    def test_old_colon_date_and_bare_rm_are_cleaned(self):
        pts = _points(_check(statement_date=': 12/03/2025', latest_balance='RM',
                             avg_monthly_contribution='RM100.00'))
        self.assertEqual(pts['statementDate'], '12/03/2025')
        self.assertNotIn('totalAccumulated', pts)

    def test_real_values_unchanged(self):
        pts = _points(_check(statement_date='12/03/2025', latest_balance='RM 12,345.67',
                             avg_monthly_contribution='RM100.00'))
        self.assertEqual(pts['statementDate'], '12/03/2025')
        self.assertEqual(pts['totalAccumulated'], 'RM 12,345.67')

    def test_colon_only_date_falls_back_to_the_year(self):
        pts = _points(_check(statement_date=':', year='2025', avg_monthly_contribution='RM100.00'))
        self.assertEqual(pts['statementDate'], '2025')

    def test_the_officer_chip_shows_the_clean_date(self):
        chk = _check(statement_date=': 12/03/2025', avg_monthly_contribution='RM100.00')
        chk['name_status'] = 'match'
        chips = O.chips_for({'id': 1, 'doc_type': 'epf', 'income_proof_check': chk})
        self.assertEqual([c['value'] for c in chips if c['key'] == 'statementDate'], ['12/03/2025'])


class EngineUnchangedTests(SimpleTestCase):
    def test_freshness_reads_an_old_colon_date_the_same_as_a_clean_one(self):
        self.assertEqual(_income_doc_recency(_epf_doc(statement_date=': 12/03/2025')),
                         _income_doc_recency(_epf_doc(statement_date='12/03/2025')))
        self.assertIsNotNone(_income_doc_recency(_epf_doc(statement_date=': 12/03/2025')))

    def test_stored_fields_are_not_rewritten(self):
        doc = _epf_doc(statement_date=': 12/03/2025', latest_balance='RM')
        _check(doc)
        self.assertEqual(doc.vision_fields['fields']['statement_date'], ': 12/03/2025')
